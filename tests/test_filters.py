"""RF03: filtros remotos, validação e conservação do contexto de pesquisa."""

import unittest
from html import unescape
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit
from unittest.mock import Mock, patch

from app import app
from filters import read_filters
from models import SearchPage
from zenodo import search_datasets


class Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs))


class FilterTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()
        other = patch("discovery.search_openaire", return_value=SearchPage())
        other.start()
        self.addCleanup(other.stop)
        patcher = patch("zenodo.requests.get")
        self.get = patcher.start()
        self.addCleanup(patcher.stop)
        self.record = {"id": 123, "metadata": {"title": "Dataset", "resource_type": {"type": "dataset"}}}
        self.get.return_value = Mock()
        self.get.return_value.json.return_value = {
            "hits": {"hits": [self.record], "total": 65},
            "links": {"prev": "https://zenodo.org/api/records/?page=1", "next": "https://zenodo.org/api/records/?page=3"},
        }
        self.params = {
            "q": "climate OR ocean", "page": 2,
            "date_from": "2020-01-01", "date_to": "2025-12-31",
        }

    def test_filters_are_combined_in_one_remote_request_before_pagination(self):
        response = self.client.get("/", query_string=self.params)
        self.assertEqual(response.status_code, 200)
        self.get.assert_called_once()
        self.assertEqual(self.get.call_args.kwargs["params"], {
            "q": '(climate OR ocean) AND publication_date:[2020-01-01 TO 2025-12-31]',
            "type": "dataset", "page": 2, "size": 20,
        })
        self.assertIn("65 resultados indicados", response.get_data(as_text=True))

    def test_each_filter_can_be_used_independently(self):
        for params, clause in (
            ({"date_from": "2024-02-29"}, "publication_date:[2024-02-29 TO *]"),
            ({"date_to": "2024-02-29"}, "publication_date:[* TO 2024-02-29]"),
            ({"license": "MIT"}, 'license.identifier:"mit"'),
            ({"file_format": ".CSV"}, 'filetype:"csv"'),
        ):
            with self.subTest(params=params):
                filters, errors = read_filters(params)
                self.assertEqual(errors, {})
                search_datasets("climate", filters=filters)
                self.assertEqual(self.get.call_args.kwargs["params"]["q"], f"(climate) AND {clause}")

    def test_equal_dates_and_whitespace_are_accepted(self):
        filters, errors = read_filters({"date_from": " 2024-02-29 ", "date_to": "2024-02-29", "license": " CC-BY-4.0 "})
        self.assertEqual(errors, {})
        self.assertEqual(filters.date_from, filters.date_to)
        self.assertEqual(filters.license, "cc-by-4.0")

    def test_invalid_filters_do_not_call_api_and_keep_values_for_correction(self):
        for params, key in (
            ({"date_from": "2025-02-29"}, "date_from"),
            ({"date_to": "2024-13-01"}, "date_to"),
            ({"date_from": "20240101"}, "date_from"),
            ({"date_from": "2025-01-01", "date_to": "2024-01-01"}, "date_to"),
            ({"license": 'mit" OR *'}, "license"),
            ({"file_format": "csv OR json"}, "file_format"),
            ({"file_format": "."}, "file_format"),
            ({"file_format": "..csv"}, "file_format"),
            ({"license": "a" * 101}, "license"),
            ({"file_format": "a" * 41}, "file_format"),
        ):
            with self.subTest(params=params):
                if key in {"license", "file_format"}:
                    self.assertIn(key, read_filters(params)[1])
                    continue
                response = self.client.get("/", query_string={"q": "climate", **params})
                html = response.get_data(as_text=True)
                self.assertEqual(response.status_code, 400)
                self.assertIn(f'id="{key}-error"', html)
                self.assertIn("Corrige os filtros", html)
                self.assertIn('aria-invalid="true"', html)
                self.assertNotIn("Não foram encontrados", html)
                self.assertIn(params[key].lower(), unescape(html))
        self.get.assert_not_called()

    def test_pagination_and_detail_links_preserve_all_filters(self):
        html = self.client.get("/", query_string=self.params).get_data(as_text=True)
        links = Links(html).links
        for attrs in [a for a in links if a.get("rel") in {"prev", "next"} or "data-dataset-detail" in a]:
            params = parse_qs(urlsplit(attrs["href"]).query)
            for key in ("q", "date_from", "date_to"):
                self.assertEqual(params[key], [self.params[key]])
        self.assertEqual(len([a for a in links if a.get("rel") in {"prev", "next"}]), 2)

    def test_remove_filters_keeps_query_and_resets_page(self):
        html = self.client.get("/", query_string=self.params).get_data(as_text=True)
        self.assertIn('href="/?q=climate+OR+ocean">Remover filtros</a>', html)
        self.get.reset_mock()
        self.client.get("/?q=climate+OR+ocean")
        self.assertEqual(self.get.call_args.kwargs["params"]["q"], "climate OR ocean")
        self.assertEqual(self.get.call_args.kwargs["params"]["page"], 1)

    def test_empty_page_restart_keeps_filters(self):
        self.get.return_value.json.return_value["hits"]["hits"] = []
        html = self.client.get("/", query_string=self.params).get_data(as_text=True)
        restart = [a for a in Links(html).links if "page=1" in a["href"]][0]
        params = parse_qs(urlsplit(restart["href"]).query)
        self.assertEqual(params["date_from"], ["2020-01-01"])
        self.assertEqual(params["date_to"], ["2025-12-31"])

    def test_direct_detail_return_preserves_filters(self):
        self.get.return_value.json.return_value = self.record
        html = self.client.get("/datasets/zenodo/123", query_string=self.params).get_data(as_text=True)
        back = next(link for link in Links(html).links if "data-back-to-search" in link)
        params = parse_qs(urlsplit(back["href"]).query)
        self.assertEqual(params, {k: [str(v)] for k, v in self.params.items()})

    def test_invalid_origin_filters_do_not_block_direct_detail(self):
        self.get.return_value.json.return_value = self.record
        response = self.client.get("/datasets/zenodo/123?q=climate&date_from=invalid")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("date_from=invalid", response.get_data(as_text=True))

    def test_no_query_does_not_contact_api_even_with_filters(self):
        response = self.client.get("/?q=%20&license=mit")
        self.assertEqual(response.status_code, 200)
        self.get.assert_not_called()

    def test_selection_controls_escape_untrusted_metadata(self):
        title = '\"><img src=x onerror=alert(1)>'
        self.record["metadata"]["title"] = title
        response = self.client.get("/?q=climate")
        html = response.get_data(as_text=True)
        self.assertNotIn("<img", html)
        self.assertIn('data-selection-toggle data-source="Zenodo"', html)
        self.assertIn('data-identifier="123"', html)
        self.assertIn('data-title="&#34;&gt;&lt;img', html)


if __name__ == "__main__":
    unittest.main()
