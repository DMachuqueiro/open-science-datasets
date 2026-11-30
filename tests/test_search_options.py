"""Coleção, navegação e filtros de formato e língua nas duas fontes."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from filters import LANGUAGES, SearchFilters, dataset_formats, read_discovery_filters
from metadata import normalize_zenodo_record
from models import DataFile, Dataset
from sources import normalize_openaire, search_openaire
from storage import save_dataset, search_catalog


class SearchOptionsTests(unittest.TestCase):
    def test_filters_validate_and_normalize_language_and_extension(self):
        filters, errors = read_discovery_filters({"file_format": ".CSV", "language": "PT"})
        self.assertEqual(errors, {})
        self.assertEqual(filters.as_params(), {"file_format": "csv", "language": "por"})
        self.assertEqual(filters.apply("clima"), '(clima) AND filetype:"csv" AND language:"por"')
        for values, field in (({"language": 'eng" OR *'}, "language"), ({"language": "unknown"}, "language"), ({"file_format": "csv OR json"}, "file_format")):
            self.assertIn(field, read_discovery_filters(values)[1])

    def test_invalid_filters_are_reported_without_api_requests(self):
        with patch("app.search_all") as search:
            for query in ("language=unknown", "file_format=csv+OR+json"):
                response = app.test_client().get("/?q=clima&" + query)
                self.assertEqual(response.status_code, 400)
                self.assertIn('aria-invalid="true"', response.text)
            search.assert_not_called()

    def test_language_comes_from_declared_metadata_in_both_sources(self):
        zenodo = normalize_zenodo_record({"id": 1, "metadata": {"language": "pt"}})
        self.assertEqual(zenodo.languages, ["por"])
        multiple = normalize_zenodo_record({"id": 1, "metadata": {"languages": [{"id": "en"}, {"id": "por"}]}})
        self.assertEqual(multiple.languages, ["eng", "por"])
        record = normalize_openaire({"id": "a", "type": "dataset", "language": {"code": "en", "label": "English"}})
        self.assertEqual(record.languages, ["eng"])
        self.assertIsNone(normalize_openaire({"id": "a", "type": "dataset"}).languages)

    def test_openaire_format_filter_uses_declared_formats_and_preserves_next_page(self):
        payload = {"header": {"numFound": 65}, "results": [
            {"id": "csv", "type": "dataset", "formats": ["text/csv"]},
            {"id": "json", "type": "dataset", "formats": ["application/json"]},
            {"id": "unknown", "type": "dataset", "mainTitle": "CSV in title does not prove file type"}]}
        with patch("sources._request", return_value=payload) as fetch:
            result = search_openaire("climate", filters=SearchFilters(file_format="csv", language="por"))
            self.assertEqual([r.identifier for r in result.results], ["csv"])
            self.assertEqual(result.next_page, 2)
            self.assertEqual(result.total, 65)
            self.assertEqual(fetch.call_args.kwargs["params"]["language"], "Portuguese")
            self.assertNotIn("formats", fetch.call_args.kwargs["params"])

    def test_openaire_language_values_match_supported_labels(self):
        for code, labels in LANGUAGES.items():
            with patch("sources._request", return_value={"header": {"numFound": 0}, "results": []}) as fetch:
                search_openaire("x", filters=SearchFilters(language=code))
                self.assertEqual(fetch.call_args.kwargs["params"]["language"], labels[1])

    def test_file_formats_recognize_extensions_and_mime_types(self):
        record = Dataset(formats=["application/json; charset=utf-8", "application/vnd.apache.parquet"], files=[DataFile(name="DATA.CSV"), DataFile(format="text/tab-separated-values")])
        self.assertTrue({"csv", "json", "parquet", "tsv"} <= dataset_formats(record))
        self.assertEqual(dataset_formats(Dataset()), set())

    def test_sql_combines_language_format_dates_and_unknown_languages(self):
        previous = app.config["DATABASE"]
        with tempfile.TemporaryDirectory() as directory:
            app.config.update(TESTING=True, DATABASE=str(Path(directory) / "test.sqlite3"))
            try:
                with app.app_context():
                    for identifier, languages in (("1", ["por"]), ("2", ["eng"]), ("3", None)):
                        save_dataset(Dataset(source="Zenodo", identifier=identifier, title="Clima", languages=languages, publication_date="2025-01-01", files=[DataFile(name="x.csv")]))
                    result = search_catalog("clima", 1, SearchFilters(language="por", file_format="csv", date_from="2024-01-01"))
                    self.assertEqual(result.total, 1)
                    self.assertEqual(result.results[0].identifier, "1")
                    self.assertEqual(search_catalog("clima", 1, SearchFilters(language="eng", file_format="json")).total, 0)
            finally:
                app.config["DATABASE"] = previous

    def test_six_navigation_links_and_collection_page(self):
        client = app.test_client()
        for path in ("/", "/collection", "/compare", "/relations", "/workspaces"):
            response = client.get(path)
            self.assertEqual(response.status_code, 200)
            for target, label in (("/collection", "A minha coleção"), ("/compare", "Comparação"), ("/relations", "Relações")):
                self.assertIn('href="' + target + '"', response.text)
                self.assertIn(label, response.text)
        response = client.get("/collection")
        self.assertIn('id="selection-controls"', response.text)
        self.assertIn('aria-current="page"', response.text)
        self.assertIn('id="selection-compare"', response.text)

    def test_filters_are_retained_in_pagination_redirects_and_detail(self):
        with patch("app.search_all") as search:
            from discovery import DiscoveryPage
            search.return_value = DiscoveryPage(next_page=2)
            response = app.test_client().get("/?q=clima&file_format=csv&language=por")
            self.assertIn("file_format=csv&amp;language=por", response.text)
        for path in ("/openaire", "/catalog"):
            response = app.test_client().get(path + "?q=clima&file_format=csv&language=por")
            self.assertIn("file_format=csv", response.location)
            self.assertIn("language=por", response.location)
