"""Testes de integração: catálogo SQL, relações, preparação, normas e APIs."""

import copy
import csv
import io
import json
import re
import tempfile
import unittest
import zipfile
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

from app import app
from filters import SearchFilters
from models import DataFile, Dataset, License, SearchPage
from preparation import build, change, export_package, cast, validate_descriptor
from profiling import CsvOptions, InspectionError
from sources import get_openaire, normalize_openaire, search_openaire, valid_reference, zenodo_instance
from storage import db, save_dataset, search_catalog
from werkzeug.datastructures import MultiDict
from zenodo import ZenodoError


def dataset(identifier="123", title="Clima"):
    return Dataset(source="Zenodo", identifier=identifier, title=title, description="Observações meteorológicas",
                   url=f"https://zenodo.org/records/{identifier}", doi=f"10.5281/zenodo.{identifier}",
                   publication_date="2025-05-06", keywords=["climate", "Ciências da Terra"],
                   license=License(identifier="cc-by-4.0"), access_right="open",
                   files=[DataFile(name="data.csv", url=f"https://zenodo.org/records/{identifier}/files/data.csv")])


def state(kind="csv"):
    return {"filename": "data." + kind, "format": kind, "options": asdict(CsvOptions()),
            "operations": [], "history": [], "annotations": {}, "purpose": "Estudar clima", "task": "exploration",
            "source": {"title": "Clima", "record_url": "https://zenodo.org/records/123", "record_id": "123",
                       "doi": "10.5281/zenodo.123", "license": {"identifier": "cc-by-4.0"}}}


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_path = app.config["DATABASE"]
        app.config.update(TESTING=True, DATABASE=str(Path(self.temp.name) / "test.sqlite3"))
        self.client = app.test_client()
        for path in ("discovery.search_datasets", "discovery.search_openaire"):
            patcher = patch(path, return_value=SearchPage())
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        app.config["DATABASE"] = self.old_path
        self.temp.cleanup()

    def seed(self):
        with app.app_context():
            save_dataset(dataset())
            save_dataset(dataset("456", "Oceanos"))

    def token(self, client=None):
        client = client or self.client
        client.get("/relations")
        with client.session_transaction() as session:
            return session["csrf"]

    def test_catalog_persists_across_requests_and_without_source(self):
        with patch("discovery.search_datasets", return_value=SearchPage(results=[dataset()])):
            self.assertEqual(self.client.get("/?q=clima").status_code, 200)
        with patch("discovery.search_datasets", side_effect=ZenodoError("Sem API")):
            response = app.test_client().get("/?q=Clima")
        self.assertIn("Clima", response.text)
        self.assertIn("Metadados já guardados · 1 datasets", response.text)

    def test_catalog_filters_unicode_keywords_source_license_date_and_format(self):
        self.seed()
        with app.app_context():
            self.assertEqual(search_catalog("meteorológicas", 1, SearchFilters()).total, 2)
            self.assertEqual(search_catalog("", 1, SearchFilters(date_from="2025-01-01", date_to="2025-12-31", license="cc-by-4.0", file_format="csv"), "Zenodo", "ciências").total, 2)
            for filters in (SearchFilters(license="mit"), SearchFilters(file_format="json"), SearchFilters(date_to="2020-01-01")):
                self.assertEqual(search_catalog("", 1, filters).total, 0)

    def test_catalog_parameterized_query_does_not_execute_sql(self):
        self.seed()
        with app.app_context():
            self.assertEqual(search_catalog("' OR 1=1; DROP TABLE datasets;--", 1, SearchFilters()).total, 0)
            self.assertEqual(search_catalog("", 1, SearchFilters()).total, 2)

    def test_metadata_upsert_and_nested_fields_roundtrip(self):
        self.seed()
        with app.app_context():
            record = dataset(title="Novo título")
            save_dataset(record)
            page = search_catalog("Novo", 1, SearchFilters())
            self.assertEqual(page.total, 1)
            self.assertEqual(page.results[0].files[0].name, "data.csv")
            self.assertEqual(db().execute("SELECT count(*) FROM datasets").fetchone()[0], 2)

    def test_catalog_pagination_and_invalid_filter(self):
        with app.app_context():
            for i in range(1, 23):
                save_dataset(dataset(str(i), "Dataset " + str(i)))
            page = search_catalog("", 2, SearchFilters())
            self.assertEqual(len(page.results), 2)
            self.assertEqual(page.total, 22)
            self.assertEqual(page.previous_page, 1)
            self.assertIsNone(page.next_page)
        self.assertEqual(self.client.get("/?q=clima&date_from=2025-02-30").status_code, 400)
        self.assertEqual(self.client.get("/catalog?page=" + "9" * 100).status_code, 302)

    def test_cached_detail_is_available_offline_and_escapes_metadata(self):
        with app.app_context():
            save_dataset(dataset(title="<script>alert(1)</script>"))
        response = self.client.get("/catalog/123")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("<script>alert", response.text)
        self.assertEqual(self.client.get("/catalog/999").status_code, 404)

    def test_relations_create_update_delete_and_duplicate(self):
        self.seed()
        token = self.token()
        form = {"csrf_token": token, "origin": "123", "target": "456", "kind": "complements", "description": "Mesma região"}
        self.assertEqual(self.client.post("/relations", data=form).status_code, 302)
        self.assertIn("Mesma região", self.client.get("/relations").text)
        self.assertEqual(self.client.post("/relations", data=form).status_code, 400)
        with app.app_context():
            row_id = db().execute("SELECT id FROM relations").fetchone()[0]
        self.client.post("/relations", data={**form, "id": row_id, "description": "Revisto"})
        self.assertIn("Revisto", self.client.get("/relations").text)
        self.client.post("/relations", data={"csrf_token": token, "action": "delete", "id": row_id})
        self.assertNotIn("Revisto", self.client.get("/relations").text)

    def test_relations_validate_endpoints_and_csrf(self):
        self.seed()
        self.assertEqual(self.client.post("/relations", data={}).status_code, 400)
        token = self.token()
        for origin, target, kind in (("123", "123", "complements"), ("999", "456", "complements"), ("123", "456", "bad")):
            self.assertEqual(self.client.post("/relations", data={"csrf_token": token, "origin": origin, "target": target, "kind": kind}).status_code, 400)

    def test_relations_are_isolated_between_browser_sessions(self):
        self.seed()
        token = self.token()
        self.client.post("/relations", data={"csrf_token": token, "origin": "123", "target": "456", "kind": "complements", "description": "Privada"})
        other = app.test_client()
        self.assertNotIn("Privada", other.get("/relations").text)
        other.post("/relations", data={"csrf_token": self.token(other), "action": "delete", "id": "1"})
        self.assertIn("Privada", self.client.get("/relations").text)

    def create_workspace(self):
        token = self.token()
        with patch("workspaces.get_dataset", return_value=dataset()), patch("workspaces.download_file", return_value=b"a,b\n1,\n1,\n2,3\n"):
            response = self.client.post("/datasets/zenodo/123/prepare", data={"csrf_token": token, "file": "data.csv"})
        self.assertEqual(response.status_code, 302)
        return response.location, token

    def test_full_preparation_route_persistence_annotations_export_and_delete(self):
        location, token = self.create_workspace()
        self.assertIn("Pré-visualização atual", self.client.get(location).text)
        self.assertEqual(self.client.post(location, data={"csrf_token": token, "action": "deduplicate"}).status_code, 302)
        annotations = {"csrf_token": token, "action": "annotate", "purpose": "Estudar clima", "task": "regression"}
        for index, role in ((0, "input"), (1, "target")):
            annotations.update({f"c{index}_name": f"campo{index}", f"c{index}_type": "integer", f"c{index}_role": role, f"c{index}_description": "Medição"})
        self.assertEqual(self.client.post(location, data=annotations).status_code, 302)
        response = self.client.get(location + "/export")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        with zipfile.ZipFile(io.BytesIO(response.data)) as archive:
            self.assertEqual(len(json.loads(archive.read("data.json"))), 2)
            self.assertEqual(archive.read("original.csv"), b"a,b\n1,\n1,\n2,3\n")
            self.assertEqual(json.loads(archive.read("provenance.json"))["history"][0]["rowsAfter"], 2)
        self.assertEqual(self.client.post(location, data={"csrf_token": token, "action": "delete"}).status_code, 302)
        self.assertEqual(self.client.get(location).status_code, 404)

    def test_workspace_owner_isolation_and_csrf(self):
        location, token = self.create_workspace()
        other = app.test_client()
        for path in (location, location + "/export"):
            self.assertEqual(other.get(path).status_code, 404)
        self.assertEqual(self.client.post(location, data={"action": "reset"}).status_code, 400)
        self.assertEqual(self.client.post("/datasets/zenodo/123/prepare", data={"file": "data.csv"}).status_code, 400)

    def test_invalid_annotations_do_not_change_saved_state(self):
        location, token = self.create_workspace()
        response = self.client.post(location, data={"csrf_token": token, "action": "annotate", "purpose": "X", "task": "regression"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("Ainda sem alterações.", self.client.get(location).text)
        self.assertEqual(self.client.get(location + "/export").status_code, 400)

    def test_concurrent_browser_forms_cannot_overwrite_preparation(self):
        location, token = self.create_workspace()
        data = {"csrf_token": token, "action": "deduplicate", "revision": "0"}
        self.assertEqual(self.client.post(location, data=data).status_code, 302)
        self.assertEqual(self.client.post(location, data=data).status_code, 409)
        with app.app_context():
            saved = json.loads(db().execute("SELECT state FROM workspaces").fetchone()[0])
            self.assertEqual(len(saved["history"]), 1)

    def test_database_connection_failure_is_reported_without_exposing_paths(self):
        import sqlite3
        with patch("storage.sqlite3.connect", side_effect=sqlite3.OperationalError("private database path")), self.assertLogs(app.logger, level="ERROR"):
            response = self.client.get("/?q=clima")
        self.assertEqual(response.status_code, 503)
        self.assertIn("base de dados está indisponível", response.text)
        self.assertNotIn("private database path", response.text)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.data = b"id,value,extra\n001,1,a\n002,,b\n002,,b\n"
        self.state = state()

    def apply(self, form):
        fields, _, _ = build(self.data, self.state)
        self.state = change(self.state, MultiDict(form), fields)
        return build(self.data, self.state)

    def test_selection_missing_fill_deduplication_history_and_reset(self):
        self.apply([("action", "select"), ("columns", "c0"), ("columns", "c1")])
        _, rows, _ = self.apply({"action": "fill", "column": "c1", "value": "0"})
        self.assertEqual(rows[1]["c1"], "0")
        fields, rows, _ = self.apply({"action": "deduplicate"})
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(fields), 2)
        self.assertEqual(len(self.state["history"]), 3)
        _, rows, _ = self.apply({"action": "undo"})
        self.assertEqual(len(rows), 3)
        fields, rows, _ = self.apply({"action": "reset"})
        self.assertEqual(len(fields), 3)
        self.assertIsNone(rows[1]["c1"])
        self.assertEqual(self.data, b"id,value,extra\n001,1,a\n002,,b\n002,,b\n")

    def test_remove_missing_rows_and_trim(self):
        self.assertEqual(len(self.apply({"action": "drop_missing"})[1]), 1)
        self.data = b"code\n  abc  \n"
        self.state = state()
        self.assertEqual(self.apply({"action": "trim"})[1][0]["c0"], "abc")

    def test_duplicate_headers_have_unique_export_names_and_position_ids(self):
        fields, rows, _ = build(b"a,a\n1,2\n", self.state)
        self.assertEqual([field["name"] for field in fields], ["a", "a_2"])
        self.assertEqual(rows[0], {"c0": "1", "c1": "2"})

    def test_json_nested_values_decimal_and_null_are_preserved(self):
        data = b'[{"id":"001","score":0.1234567890123456789,"nested":{"x":[true,2]}},{"id":"002"}]'
        fields, rows, _ = build(data, state("json"))
        self.assertEqual(rows[0]["c1"], Decimal("0.1234567890123456789"))
        self.assertIsNone(rows[1]["c1"])
        self.assertEqual(rows[0]["c2"], {"x": [True, 2]})
        with zipfile.ZipFile(io.BytesIO(export_package(data, state("json")))) as archive:
            exported = json.loads(archive.read("data.json"), parse_float=Decimal)
            self.assertEqual(exported[0]["score"], Decimal("0.1234567890123456789"))

    def test_json_scalar_and_empty_roots(self):
        for data, count in ((b"[]", 0), (b"true", 1), (b"{}", 1), (b"[1,true,null]", 3)):
            self.assertEqual(len(build(data, state("json"))[1]), count)

    def test_type_validation_and_casting(self):
        self.assertEqual(cast("001", "integer"), 1)
        self.assertEqual(cast("1.1", "number"), Decimal("1.1"))
        self.assertFalse(cast("false", "boolean"))
        self.assertEqual(cast("2025-01-01T01:00:00+01:00", "datetime"), "2025-01-01T00:00:00Z")
        for value, kind in (("x", "integer"), ("NaN", "number"), (True, "integer"), (1, "boolean"), ("2025-02-30", "date"), (1, "datetime"), ("2025-01-01T00:00:00", "datetime"), ('{"x":NaN}', "object"), ('{"x":1,"x":2}', "object")):
            with self.subTest(value=value, kind=kind), self.assertRaises(InspectionError):
                cast(value, kind)

    def test_deduplication_uses_annotated_types(self):
        self.data = b"a\n01\n1\n"
        self.state["annotations"] = {"c0": {"type": "integer"}}
        self.assertEqual(len(self.apply({"action": "deduplicate"})[1]), 1)
        self.state["annotations"]["c0"]["type"] = "string"
        self.assertEqual(len(build(self.data, self.state)[1]), 1, "Alterar anotações não ressuscita linhas já eliminadas")

    def test_invalid_operations_column_ids_and_limits(self):
        for form in ({"action": "bad"}, {"action": "select", "columns": "missing"}, {"action": "select"}, {"action": "fill", "column": "bad", "value": "0"}):
            with self.subTest(form=form), self.assertRaises(InspectionError):
                self.apply(form)
        self.state["operations"] = [{"kind": "trim"}] * 20
        with self.assertRaises(InspectionError):
            self.apply({"action": "trim"})

    def test_descriptor_schemas_enforce_required_fields_and_types(self):
        for descriptor, schema in (({}, "table-schema"), ({"fields": [{"name": "a", "type": "invalid"}]}, "table-schema"), ({}, "data-package")):
            with self.subTest(schema=schema), self.assertRaises(InspectionError):
                validate_descriptor(descriptor, schema)

    def test_package_contains_sources_annotations_history_license_and_hashes(self):
        self.apply({"action": "deduplicate"})
        with zipfile.ZipFile(io.BytesIO(export_package(self.data, self.state))) as archive:
            self.assertEqual(set(archive.namelist()), {"data.csv", "data.json", "datapackage.json", "table-schema.json", "provenance.json", "original.csv", "README.txt"})
            package = json.loads(archive.read("datapackage.json"))
            schema = json.loads(archive.read("table-schema.json"))
            provenance = json.loads(archive.read("provenance.json"))
            validate_descriptor(package, "data-package")
            validate_descriptor(schema, "table-schema")
            self.assertEqual(package["licenses"][0]["name"], "cc-by-4.0")
            self.assertEqual(package["ml"]["purpose"], "Estudar clima")
            self.assertEqual(schema["fields"][0]["mlRole"], "input")
            self.assertEqual(len(provenance["originalSha256"]), 64)
            self.assertEqual(provenance["operations"][0]["kind"], "deduplicate")
            self.assertEqual(archive.read("original.csv"), self.data)

    def test_missing_license_is_explicit_and_not_fabricated(self):
        self.state["source"]["license"] = None
        with zipfile.ZipFile(io.BytesIO(export_package(self.data, self.state))) as archive:
            package = json.loads(archive.read("datapackage.json"))
            self.assertEqual(package["licenseStatus"], "unknown")
            self.assertNotIn("licenses", package)

    def test_empty_json_text_and_null_remain_distinct_in_csv(self):
        data = b'[{"a":""},{"a":null},{"a":"__MISSING__"}]'
        with zipfile.ZipFile(io.BytesIO(export_package(data, state("json")))) as archive:
            schema = json.loads(archive.read("table-schema.json"))
            rows = list(csv.reader(io.StringIO(archive.read("data.csv").decode())))
            self.assertEqual(rows[1], [""])
            self.assertEqual(rows[2], schema["missingValues"])
            self.assertNotEqual(rows[3], schema["missingValues"])

    def test_training_purpose_input_and_target_requirements(self):
        self.state["purpose"] = ""
        with self.assertRaises(InspectionError):
            export_package(self.data, self.state)
        self.state["purpose"], self.state["task"] = "Treino", "regression"
        with self.assertRaises(InspectionError):
            export_package(self.data, self.state)


class NewSourcesTests(unittest.TestCase):
    def record(self):
        return {"id": "doi_________::abc123", "type": "dataset", "mainTitle": "<b>Clima</b>",
                "descriptions": ["<p>Observações</p>"], "authors": [{"fullName": "Ana"}],
                "pids": [{"scheme": "doi", "value": "10.5281/zenodo.123"}],
                "subjects": [{"subject": {"scheme": "keyword", "value": "climate"}}],
                "instances": [{"license": "cc-by-4.0", "urls": ["https://zenodo.org/records/123", "javascript:bad()"]}]}

    def test_openaire_common_metadata_and_zenodo_link_without_fabricated_files(self):
        source = self.record()
        source["formats"] = ["text/csv"]
        record = normalize_openaire(source)
        self.assertEqual(record.source, "OpenAIRE")
        self.assertEqual(record.title, "Clima")
        self.assertEqual(record.authors[0].name, "Ana")
        self.assertEqual(record.keywords, ["climate"])
        self.assertEqual(zenodo_instance(record), "123")
        self.assertIsNone(record.files)
        self.assertEqual(len(record.related_resources), 1)
        self.assertEqual(record.formats, ["text/csv"])
        self.assertEqual(normalize_openaire({**source, "descriptions": []}).description, "")

    def test_openaire_conflicting_licenses_are_not_merged(self):
        record = self.record()
        record["instances"].append({"license": "cc0"})
        result = normalize_openaire(record)
        self.assertIsNone(result.license)
        self.assertIn("Licenças diferentes", result.access_conditions)

    def test_non_datasets_and_invalid_references(self):
        self.assertIsNone(normalize_openaire({"id": "valid", "type": "publication"}))
        partial = normalize_openaire({"id": "valid", "type": "dataset", "instances": 3, "pids": {}, "subjects": False})
        self.assertIsNone(partial.doi)
        self.assertEqual(partial.related_resources, [])
        for value in ("0", "../etc", "openaire:../x", "openaire:", "openaire:" + "a" * 201):
            self.assertFalse(valid_reference(value))
        self.assertTrue(valid_reference("openaire:doi_________::abc123"))

    @patch("sources.requests.get")
    def test_openaire_request_contract_and_pagination(self, get):
        response = get.return_value
        response.status_code = 200
        response.json.return_value = {"header": {"numFound": 21}, "results": [self.record()]}
        result = search_openaire("climate", 1, "Earth")
        params = get.call_args.kwargs["params"]
        self.assertEqual(params, {"search": "climate", "type": "dataset", "page": 1, "pageSize": 20, "subjects": "Earth"})
        self.assertEqual(result.next_page, 2)
        self.assertEqual(result.total, 21)

    @patch("sources.requests.get")
    def test_openaire_auth_rate_limit_invalid_responses(self, get):
        for status in (401, 403, 429):
            get.return_value.status_code = status
            with self.subTest(status=status), self.assertRaises(ZenodoError):
                search_openaire("climate")
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"bad": True}
        with self.assertRaises(ZenodoError):
            search_openaire("climate")

    def test_openaire_routes_save_search_and_link_analysis_to_real_repository(self):
        app.config["TESTING"] = True
        client = app.test_client()
        record = normalize_openaire(self.record())
        with patch("integrations.get_openaire", return_value=record):
            self.assertEqual(client.get("/openaire?q=clima").status_code, 302)
            self.assertIn("OpenAIRE", client.get("/datasets/openaire/doi_________::abc123").text)
            response = client.get("/datasets/openaire/doi_________::abc123/inspect")
            self.assertEqual(response.status_code, 302)
            self.assertTrue(response.location.endswith("/datasets/zenodo/123/inspect"))

    def test_openaire_without_file_inventory_explains_source_coverage(self):
        record = normalize_openaire({**self.record(), "instances": []})
        with patch("integrations.get_openaire", return_value=record):
            response = app.test_client().get("/datasets/openaire/doi_________::abc123/inspect")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Ficheiros não disponibilizados", response.text)

    def test_mixed_source_metadata_comparison(self):
        with patch("comparison.get_dataset", return_value=dataset()), patch("comparison.get_reference", return_value=normalize_openaire(self.record())):
            response = app.test_client().get("/compare?id=123&id=openaire:doi_________::abc123")
        self.assertEqual(response.status_code, 200)
        self.assertIn("OpenAIRE", response.text)
        self.assertIn("Consultar análise interna e instâncias", response.text)

    def test_repository_index_fallback_and_search(self):
        import repositories
        import xml.etree.ElementTree as ET
        repositories._cache = None
        xml = ET.fromstring('<list><repository><id>r3d100010468</id><name>Zenodo</name><doi>https://doi.org/10.1/x</doi></repository></list>')
        with patch("repositories._xml", side_effect=[ZenodoError("Indisponível"), xml]) as fetch:
            entries, version = repositories.repository_index()
            self.assertEqual(entries[0]["name"], "Zenodo")
            self.assertEqual(version, "v1")
            repositories.repository_index()
            self.assertEqual(fetch.call_count, 2)
        with patch("integrations.repository_index", return_value=(entries, version)):
            response = app.test_client().get("/repositories?q=zenodo")
            self.assertIn("índice público v1", response.text)
        repositories._cache = None

    def test_repository_detail_normalizes_v40_and_validates_id(self):
        import repositories
        import xml.etree.ElementTree as ET
        xml = ET.fromstring('<r:re3data xmlns:r="http://www.re3data.org/schema/4-0"><r:repository><r:repositoryName>Zenodo</r:repositoryName><r:repositoryUrl>https://zenodo.org/</r:repositoryUrl><r:subject><r:subjectName>Natural Sciences</r:subjectName></r:subject></r:repository></r:re3data>')
        with patch("repositories._xml", return_value=xml):
            self.assertEqual(repositories.repository_detail("r3d100010468")["subjects"], ["Natural Sciences"])
            with self.assertRaises(ZenodoError):
                repositories.repository_detail("../private")


if __name__ == "__main__":
    unittest.main()
