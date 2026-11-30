"""Downloads públicos: destino controlado, tamanho real limitado e erros distintos."""

import unittest
from unittest.mock import Mock, patch

import requests

from file_access import download_file, public_file
from models import DataFile, Dataset
from profiling import InspectionError, MAX_FILE_BYTES


class FileAccessTests(unittest.TestCase):
    def setUp(self):
        self.file = DataFile(name="data.csv", size=None, url="https://zenodo.org/api/records/123/files/data.csv/content")
        self.dataset = Dataset(identifier="123", files=[self.file], access_right="open")
        patcher = patch("file_access.requests.get")
        self.get = patcher.start()
        self.addCleanup(patcher.stop)
        self.response = self.response_for(200, chunks=[b"a,b\n", b"1,2\n"])
        self.get.return_value = self.response

    def response_for(self, status, headers=None, chunks=()):
        response = Mock(status_code=status, headers=headers or {})
        response.iter_content.return_value = iter(chunks)
        if status >= 400:
            response.raise_for_status.side_effect = requests.HTTPError()
        return response

    def test_known_source_file_is_streamed_and_closed(self):
        self.assertIs(public_file(self.dataset, "data.csv"), self.file)
        self.assertEqual(download_file(self.file), b"a,b\n1,2\n")
        self.assertTrue(self.get.call_args.kwargs["stream"])
        self.assertFalse(self.get.call_args.kwargs["allow_redirects"])
        self.assertEqual(self.get.call_args.kwargs["headers"]["Accept"], "*/*")
        self.response.close.assert_called_once()

    def test_json_content_type_is_accepted_for_json_file(self):
        self.file.name = "data.json"
        self.response.headers = {"Content-Type": "application/json; charset=utf-8"}
        self.response.iter_content.return_value = iter([b'{"n":1}'])
        self.assertIs(public_file(self.dataset, "data.json"), self.file)
        self.assertEqual(download_file(self.file), b'{"n":1}')

    def test_unknown_file_and_non_csv_and_missing_link_are_rejected(self):
        for filename in ("other.csv", "https://example.org/file.csv", ""):
            with self.subTest(filename=filename), self.assertRaises(InspectionError):
                public_file(self.dataset, filename)
        self.file.name = "data.zip"
        with self.assertRaises(InspectionError):
            public_file(self.dataset, "data.zip")
        self.file.name, self.file.url = "data.csv", None
        with self.assertRaises(InspectionError):
            public_file(self.dataset, "data.csv")
        self.get.assert_not_called()

    def test_explicit_access_restrictions_prevent_download(self):
        for access in ("closed", "restricted", "embargoed"):
            with self.subTest(access=access), self.assertRaises(InspectionError) as error:
                self.dataset.access_right = access
                public_file(self.dataset, "data.csv")
            self.assertEqual(error.exception.status_code, 403)
        self.get.assert_not_called()

    def test_metadata_size_limit_prevents_download(self):
        self.file.size = MAX_FILE_BYTES + 1
        with self.assertRaises(InspectionError) as error:
            public_file(self.dataset, "data.csv")
        self.assertEqual(error.exception.status_code, 413)
        self.get.assert_not_called()

    def test_untrusted_destinations_and_non_file_paths_never_receive_a_request(self):
        for url in ("http://zenodo.org/records/123/files/data.csv", "https://127.0.0.1/data.csv", "https://zenodo.org.evil/records/123/files/data.csv", "https://user:pass@zenodo.org/records/123/files/data.csv", "https://zenodo.org:8080/records/123/files/data.csv", "file:///etc/passwd", "https://zenodo.org/api/records/123", "https://zenodo.org/records/123/files/data.csv#frag"):
            with self.subTest(url=url), self.assertRaises(InspectionError):
                self.file.url = url
                download_file(self.file)
        self.get.assert_not_called()

    def test_relative_redirect_on_zenodo_is_allowed_and_all_responses_closed(self):
        redirect = self.response_for(302, {"Location": "/records/123/files/data.csv?download=1"})
        self.get.side_effect = [redirect, self.response]
        self.assertEqual(download_file(self.file), b"a,b\n1,2\n")
        self.assertEqual(self.get.call_args.args[0], "https://zenodo.org/records/123/files/data.csv?download=1")
        redirect.close.assert_called_once()
        self.response.close.assert_called_once()

    def test_redirect_to_another_host_is_blocked_before_second_request(self):
        redirect = self.response_for(302, {"Location": "https://example.org/private.csv"})
        self.get.return_value = redirect
        with self.assertRaises(InspectionError):
            download_file(self.file)
        self.get.assert_called_once()
        redirect.close.assert_called_once()

    def test_redirect_loops_are_bounded(self):
        self.get.return_value = self.response_for(302, {"Location": self.file.url})
        with self.assertRaises(InspectionError):
            download_file(self.file)
        self.assertEqual(self.get.call_count, 4)

    def test_content_length_limit_rejects_before_streaming(self):
        self.response.headers = {"Content-Length": str(MAX_FILE_BYTES + 1)}
        with self.assertRaises(InspectionError) as error:
            download_file(self.file)
        self.assertEqual(error.exception.status_code, 413)
        self.response.iter_content.assert_not_called()
        self.response.close.assert_called_once()

    def test_real_stream_limit_is_enforced_without_relying_on_headers(self):
        for headers in ({}, {"Content-Length": "1"}, {"Content-Length": "invalid"}, {"Content-Encoding": "gzip"}):
            with self.subTest(headers=headers), patch("file_access.MAX_FILE_BYTES", 5):
                response = self.response_for(200, headers, [b"1234", b"5678"])
                self.get.return_value = response
                with self.assertRaises(InspectionError) as error:
                    download_file(self.file)
                self.assertEqual(error.exception.status_code, 413)
                response.close.assert_called_once()

    def test_http_errors_and_non_csv_responses_have_clear_failures(self):
        for status, expected in ((403, 403), (404, 404), (429, 429), (503, 502)):
            with self.subTest(status=status):
                response = self.response_for(status)
                self.get.return_value = response
                with self.assertRaises(InspectionError) as error:
                    download_file(self.file)
                self.assertEqual(error.exception.status_code, expected)
                response.close.assert_called_once()
        self.get.return_value = self.response_for(200, {"Content-Type": "text/html; charset=utf-8"})
        with self.assertRaises(InspectionError):
            download_file(self.file)

    def test_timeout_and_connection_errors(self):
        for exception, status in ((requests.Timeout(), 504), (requests.ConnectionError(), 502)):
            with self.subTest(exception=exception):
                self.get.side_effect = exception
                with self.assertRaises(InspectionError) as error:
                    download_file(self.file)
                self.assertEqual(error.exception.status_code, status)

    def test_elapsed_download_budget_is_checked_between_chunks(self):
        with patch("file_access.monotonic", side_effect=[0, 0, 0, 21]):
            with self.assertRaises(InspectionError) as error:
                download_file(self.file)
        self.assertEqual(error.exception.status_code, 504)
        self.response.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
