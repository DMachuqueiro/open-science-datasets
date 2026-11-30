"""Análise interna apenas de ficheiros do dataset; CSV, JSON e formatos recusados."""
import io
import json
import re
import unittest
from unittest.mock import patch

from app import app
from models import DataFile, Dataset, License
from profiling import InspectionError, MAX_FILE_BYTES
from zenodo import ZenodoNotFound, ZenodoTimeout


class InspectionRouteTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()
        self.dataset = Dataset(source="Zenodo", identifier="123", title="Dataset",
            doi="10.5281/zenodo.123", url="https://zenodo.org/records/123", access_right="open",
            license=License(identifier="cc-by-4.0"),
            files=[DataFile(name=name, size=40, url=f"https://zenodo.org/api/records/123/files/{name}/content")
                   for name in ("data.csv", "data.json", "archive.zip")])
        get_patch = patch("inspection.get_dataset", return_value=self.dataset)
        download_patch = patch("inspection.download_file", return_value=b"id,value\n001,1\n002,\n002,\n")
        self.get = get_patch.start()
        self.download = download_patch.start()
        self.addCleanup(get_patch.stop)
        self.addCleanup(download_patch.stop)

    def analyze(self, filename="data.csv", **options):
        return self.client.post("/datasets/zenodo/123/inspect", data={"file": filename, **options})

    def report(self, response):
        match = re.search(r'<script id="inspection-report" type="application/json">(.*?)</script>', response.get_data(as_text=True), re.S)
        self.assertIsNotNone(match)
        return json.loads(match.group(1))

    def test_local_upload_route_is_removed(self):
        self.assertEqual(self.client.get("/inspect").status_code, 404)
        self.assertEqual(self.client.post("/inspect", data={"file": (io.BytesIO(b"a\n1"), "x.csv")}).status_code, 404)
        self.download.assert_not_called()
        self.get.assert_not_called()

    def test_file_dropdown_lists_csv_json_and_unsupported_files_without_download(self):
        response = self.client.get("/datasets/zenodo/123/inspect?file=data.csv&q=climate&page=2&license=mit")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for value in ("data.csv", "data.json", "archive.zip", "Formato não suportado", "Análise interna"):
            self.assertIn(value, html)
        self.assertNotIn('type="file"', html)
        self.assertNotIn('multipart/form-data', html)
        self.assertIn("page=2&amp;license=mit", html)
        self.download.assert_not_called()

    def test_remote_csv_preserves_statistics_source_and_no_store(self):
        response = self.analyze()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        profile = self.report(response)
        self.assertEqual(profile["format"], "csv")
        self.assertEqual(profile["summary"]["row_count"], 3)
        self.assertEqual(profile["summary"]["duplicate_rows"], 1)
        self.assertEqual(profile["source"]["record_id"], "123")
        self.assertEqual(profile["source"]["license"]["identifier"], "cc-by-4.0")
        self.download.assert_called_once_with(self.dataset.files[0])

    def test_csv_options_and_markers_still_apply(self):
        self.download.return_value = b"1;NA\n2;3\n"
        profile = self.report(self.analyze(delimiter="semicolon", has_header="off", missing_values="NA"))
        self.assertEqual(profile["summary"]["row_count"], 2)
        self.assertEqual(profile["summary"]["missing_cells"], 1)

    def test_json_uses_native_types_and_includes_nested_structure(self):
        self.download.return_value = b'[{"id":"001","items":[1,true]},{"id":"002","items":null}]'
        response = self.analyze("data.json", encoding="invalid", has_header="invalid")
        self.assertEqual(response.status_code, 200)
        profile = self.report(response)
        self.assertEqual(profile["format"], "json")
        self.assertEqual(profile["summary"]["row_count"], 2)
        self.assertTrue(any(field["path"] == '$[*]["items"][*]' for field in profile["structure"]))
        self.assertIn("Estrutura JSON completa", response.get_data(as_text=True))

    def test_json_api_serializes_decimal_statistics_without_changing_precision(self):
        self.download.return_value = b'[{"n":0.12345678901234567890123456789}]'
        response = self.client.post("/api/datasets/zenodo/123/inspect", data={"file": "data.json"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["columns"][0]["minimum"], "0.12345678901234567890123456789")

    def test_unsupported_file_is_clearly_indicated_and_not_downloaded(self):
        response = self.client.get("/datasets/zenodo/123/inspect?file=archive.zip")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Formato não suportado", response.get_data(as_text=True))
        for path in ("/datasets/zenodo/123/inspect", "/api/datasets/zenodo/123/inspect"):
            response = self.client.post(path, data={"file":"archive.zip"})
            self.assertEqual(response.status_code, 415)
        self.download.assert_not_called()

    def test_missing_and_arbitrary_file_names_cannot_replace_source_files(self):
        for filename in ("", "unknown.csv", "https://example.org/secret.json"):
            response = self.client.post("/api/datasets/zenodo/123/inspect", data={"file":filename})
            self.assertEqual(response.status_code, 404)
        self.download.assert_not_called()
        response = self.client.post("/api/datasets/zenodo/123/inspect", data={"file":"data.csv", "url":"https://example.org/secret"})
        self.assertEqual(response.status_code, 200)
        self.download.assert_called_once_with(self.dataset.files[0])

    def test_post_file_takes_precedence_over_initial_query(self):
        response = self.client.post("/datasets/zenodo/123/inspect?file=archive.zip", data={"file":"data.csv"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.report(response)["file"]["name"], "data.csv")

    def test_csv_options_are_recovered_from_comparison_link(self):
        html = self.client.get("/datasets/zenodo/123/inspect?file=data.csv&delimiter=semicolon&has_header=off&missing_values=NA").get_data(as_text=True)
        self.assertIn('value="semicolon" selected', html)
        self.assertIn('value="off" selected', html)
        self.download.assert_not_called()

    def test_json_ignores_csv_only_options(self):
        response = self.client.get("/datasets/zenodo/123/inspect?file=data.json&delimiter=bad&has_header=bad")
        self.assertEqual(response.status_code, 200)
        self.download.assert_not_called()

    def test_html_in_json_keys_and_values_is_escaped(self):
        self.download.return_value = json.dumps([{'</script><img src=x>': '<script>bad()</script>'}]).encode()
        response = self.analyze("data.json")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("<img", html)
        self.assertNotIn("<script>bad()", html)
        self.assertIn("\\u003c", html)
        self.assertIn("&lt;script&gt;", html)

    def test_invalid_csv_or_json_never_produces_partial_report(self):
        for filename, data in (("data.csv",b"a,b\n1\n"),("data.json",b'{"bad":'),("data.json",b'{"n":NaN}')):
            self.download.return_value = data
            response = self.analyze(filename)
            self.assertEqual(response.status_code, 422)
            self.assertNotIn("inspection-report", response.get_data(as_text=True))

    def test_size_limits_and_access_restrictions_prevent_download(self):
        for access, size, status in (("restricted", 10, 403),("open",MAX_FILE_BYTES+1,413)):
            self.dataset.access_right = access
            self.dataset.files[0].size = size
            self.assertEqual(self.analyze().status_code, status)
        self.download.assert_not_called()

    def test_api_download_errors_preserve_status(self):
        self.download.side_effect = InspectionError("Falha da fonte", 504)
        response = self.client.post("/api/datasets/zenodo/123/inspect", data={"file":"data.csv"})
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json, {"error":"Falha da fonte"})

    def test_metadata_errors_and_empty_file_lists_are_clear(self):
        for error in (ZenodoNotFound("Registo inexistente"), ZenodoTimeout("Timeout da fonte")):
            self.get.side_effect = error
            response = self.client.get("/datasets/zenodo/123/inspect")
            self.assertEqual(response.status_code, error.status_code)
        self.get.side_effect = None
        self.dataset.files = None
        response = self.client.get("/datasets/zenodo/123/inspect")
        self.assertEqual(response.status_code, 200)
        self.assertIn("A fonte não lista ficheiros", response.get_data(as_text=True))
        self.download.assert_not_called()

    def test_invalid_csv_options_prevent_download(self):
        response = self.analyze(encoding="pickle")
        self.assertEqual(response.status_code, 400)
        self.download.assert_not_called()

    def test_detail_has_general_analysis_button_in_page_and_modal(self):
        with patch("app.get_dataset", return_value=self.dataset):
            for headers in ({}, {"X-Requested-With":"fetch"}):
                html = self.client.get("/datasets/zenodo/123?q=climate&page=2",headers=headers).get_data(as_text=True)
                self.assertIn('class="internal-analysis-button"', html)
                self.assertIn(">Análise interna</a>", html)
                self.assertIn("/datasets/zenodo/123/inspect?", html)
                self.assertNotIn('href="/inspect"', html)
        self.download.assert_not_called()


if __name__ == "__main__":
    unittest.main()
