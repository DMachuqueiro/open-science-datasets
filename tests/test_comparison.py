"""RF05: comparação 2–4, informação ausente e falhas parciais da fonte."""

import unittest
from unittest.mock import patch

from app import app
from models import Author, DataFile, Dataset, License
from zenodo import ZenodoTimeout


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()
        self.records = {
            "123": Dataset(source="Zenodo", identifier="123", title="Clima", authors=[Author(name="Ana")],
                           description="Dados de clima", publication_date="2025-01-01", keywords=["climate"],
                           license=License(identifier="cc-by-4.0"), access_right="open",
                           files=[DataFile(name="data.csv", format="text/csv", size=0)]),
            "456": Dataset(source="Zenodo", identifier="456", title="Oceanos", keywords=[], files=None),
        }
        patcher = patch("comparison.get_dataset", side_effect=lambda identifier: self.records[identifier])
        self.get = patcher.start()
        self.addCleanup(patcher.stop)

    def test_comparison_uses_same_fields_and_keeps_request_order(self):
        response = self.client.get("/compare?id=456&id=123")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertLess(html.index(">Oceanos</a>"), html.index(">Clima</a>"))
        for value in ("Licença", "Publicação", "Formatos indicados", "text/csv", "cc-by-4.0", "0 bytes", "Ana"):
            self.assertIn(value, html)
        self.assertCountEqual([call.args[0] for call in self.get.call_args_list], ["123", "456"])

    def test_missing_and_empty_values_are_distinct(self):
        html = self.client.get("/compare?id=123&id=456").get_data(as_text=True)
        self.assertIn("Não disponibilizado pela fonte.", html)
        self.assertIn("Campo vazio na fonte.", html)

    def test_four_records_are_supported(self):
        self.records.update({"789": Dataset(identifier="789"), "999": Dataset(identifier="999")})
        response = self.client.get("/compare?id=123&id=456&id=789&id=999")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.get.call_count, 4)

    def test_invalid_selection_never_calls_api(self):
        for query in ("id=123", "id=123&id=123", "id=123&id=0123", "id=abc&id=456", "id=0&id=456", "id=123&id=456&id=789&id=999&id=888", "id=" + "9" * 5000 + "&id=456"):
            with self.subTest(query=query[:60]):
                self.assertEqual(self.client.get("/compare?" + query).status_code, 400)
        self.get.assert_not_called()

    def test_initial_page_does_not_call_api_or_require_server_side_selection(self):
        response = self.client.get("/compare")
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="comparison-picker"', response.get_data(as_text=True))
        self.get.assert_not_called()

    def test_source_failure_is_scoped_to_the_affected_column(self):
        def fetch(identifier):
            if identifier == "456":
                raise ZenodoTimeout("A fonte demorou demasiado tempo")
            return self.records[identifier]
        self.get.side_effect = fetch
        response = self.client.get("/compare?id=123&id=456")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Clima", html)
        self.assertIn("cc-by-4.0", html)
        self.assertIn("A fonte demorou demasiado tempo", html)

    def test_file_sizes_are_not_added_when_any_size_is_unknown(self):
        self.records["123"].files.append(DataFile(name="unknown.csv", size=None))
        html = self.client.get("/compare?id=123&id=456").get_data(as_text=True)
        self.assertNotIn("<td>0 bytes</td>", html)

    def test_untrusted_metadata_is_escaped(self):
        self.records["123"].title = '<script>bad()</script><img src=x onerror="bad()">'
        html = self.client.get("/compare?id=123&id=456").get_data(as_text=True)
        self.assertNotIn("<script>bad()", html)
        self.assertNotIn("<img", html)
        self.assertIn("&lt;script&gt;", html)

    def test_comparison_get_has_no_file_downloads(self):
        with patch("inspection.download_file") as download:
            self.client.get("/compare?id=123&id=456")
        download.assert_not_called()


if __name__ == "__main__":
    unittest.main()
