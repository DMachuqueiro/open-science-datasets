"""Pesquisa unificada: concorrência, identidade, paginação e navegação."""

from threading import Barrier
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from app import app
from discovery import search_all
from filters import SearchFilters
from models import Dataset, RelatedResource, SearchPage
from sources import search_openaire
from zenodo import ZenodoError


def record(source, identifier, doi=None):
    return Dataset(source=source, identifier=identifier, title=source + identifier, doi=doi)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.zenodo = patch("discovery.search_datasets", return_value=SearchPage()).start()
        self.openaire = patch("discovery.search_openaire", return_value=SearchPage()).start()
        self.addCleanup(patch.stopall)

    def test_both_sources_run_concurrently_with_the_same_query_and_dates(self):
        barrier = Barrier(2)
        def fetch(*args):
            barrier.wait(timeout=3)
            return SearchPage()
        self.zenodo.side_effect = self.openaire.side_effect = fetch
        filters = SearchFilters(date_from="2025-01-01", date_to="2025-12-31")
        search_all("climate", 3, filters)
        self.zenodo.assert_called_once_with("climate", 3, filters)
        self.openaire.assert_called_once_with("climate", 3, "", filters)

    def test_results_are_interleaved_and_missing_dois_are_not_title_deduplicated(self):
        self.zenodo.return_value = SearchPage(results=[record("Zenodo", "1"), record("Zenodo", "2")])
        self.openaire.return_value = SearchPage(results=[record("OpenAIRE", "a"), record("OpenAIRE", "b")])
        result = search_all("x", 1, SearchFilters())
        self.assertEqual([r.identifier for r in result.results], ["1", "a", "2", "b"])
        self.assertIsNone(result.total)

    def test_duplicate_doi_is_collapsed_preferring_zenodo_and_preserving_raw_records(self):
        self.zenodo.return_value = SearchPage(results=[record("Zenodo", "1", "10.1234/AbC")])
        self.openaire.return_value = SearchPage(results=[record("OpenAIRE", "a", "https://doi.org/10.1234/abc")])
        result = search_all("x", 1, SearchFilters())
        self.assertEqual(len(result.results), 1)
        self.assertEqual(len(result.records), 2)
        self.assertEqual(result.also_found["1"], ["OpenAIRE"])

    def test_explicit_zenodo_instance_is_deduplicated_without_doi(self):
        other = record("OpenAIRE", "a")
        other.related_resources = [RelatedResource(url="https://zenodo.org/records/1")]
        self.zenodo.return_value = SearchPage(results=[record("Zenodo", "1")])
        self.openaire.return_value = SearchPage(results=[other])
        self.assertEqual(len(search_all("x", 1, SearchFilters()).results), 1)

    def test_partial_failure_preserves_other_source_and_next_page(self):
        self.zenodo.side_effect = ZenodoError("Zenodo indisponível")
        self.openaire.return_value = SearchPage(results=[record("OpenAIRE", "a")], total=100, next_page=3)
        result = search_all("x", 2, SearchFilters())
        self.assertEqual([r.identifier for r in result.results], ["a"])
        self.assertEqual((result.previous_page, result.next_page), (1, 3))
        self.assertTrue(result.has_failures)
        response = self.client.get("/?q=x&page=2")
        self.assertIn("Zenodo indisponível", response.text)
        self.assertIn("OpenAIREa", response.text)
        self.assertNotIn("Não foram encontrados datasets", response.text)

    def test_both_failures_are_explained_without_claiming_no_matches(self):
        self.zenodo.side_effect = ZenodoError("Sem Zenodo")
        self.openaire.side_effect = ZenodoError("Sem OpenAIRE")
        response = self.client.get("/?q=x")
        for text in ("Sem Zenodo", "Sem OpenAIRE", "A pesquisa não ficou concluída"):
            self.assertIn(text, response.text)
        self.assertNotIn("Não foram encontrados datasets", response.text)

    def test_legacy_search_routes_redirect_preserving_common_context(self):
        for path in ("/openaire", "/catalog"):
            response = self.client.get(path + "?q=climate&date_from=2025-01-01&source=Zenodo")
            self.assertEqual(response.status_code, 302)
            url = urlsplit(response.location)
            self.assertEqual(url.path, "/")
            args = parse_qs(url.query)
            self.assertEqual(args["q"], ["climate"])
            self.assertEqual(args["date_from"], ["2025-01-01"])
            self.assertNotIn("source", args)
        self.zenodo.assert_not_called()
        self.openaire.assert_not_called()

    def test_main_navigation_is_consistent_and_old_source_controls_are_removed(self):
        for path in ("/", "/compare", "/relations", "/workspaces"):
            response = self.client.get(path)
            for text in ("Pesquisa em todas as fontes", "Pesquisa de repositórios", "As minhas preparações para IA"):
                self.assertIn(text, response.text)
            self.assertNotIn("Ferramentas", response.text)
        html = self.client.get("/").text
        for field in ('name="source"', 'name="license"'):
            self.assertNotIn(field, html)
        for field in ('name="file_format"', 'name="language"'):
            self.assertIn(field, html)
        self.assertIn('href="/relations"', html)
        self.assertIn('id="selection-compare"', html)

    def test_openaire_detail_supports_modal_and_return_to_unified_search(self):
        with patch("integrations.get_openaire", return_value=record("OpenAIRE", "a")):
            response = self.client.get("/datasets/openaire/a?q=climate&page=3&date_to=2025-12-31")
            self.assertIn('href="/?q=climate&amp;page=3&amp;date_to=2025-12-31"', response.text)
            partial = self.client.get("/datasets/openaire/a", headers={"X-Requested-With": "fetch"})
            self.assertNotIn("<html", partial.text)
            self.assertIn("OpenAIREa", partial.text)

    def test_openaire_dates_are_sent_to_the_api(self):
        with patch("sources._request", return_value={"results": [], "header": {"numFound": 0}}) as fetch:
            search_openaire("x", 2, filters=SearchFilters(date_from="2025-01-01", date_to="2025-12-31"))
            self.assertEqual(fetch.call_args.kwargs["params"]["fromPublicationDate"], "2025-01-01")
            self.assertEqual(fetch.call_args.kwargs["params"]["toPublicationDate"], "2025-12-31")
