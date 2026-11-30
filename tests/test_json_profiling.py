"""JSON nativo, registos heterogéneos e inventário aninhado sem perda silenciosa."""
import json
import unittest
from unittest.mock import patch

from json_profiling import profile_json
from profiling import InspectionError, MAX_FILE_BYTES


class JsonProfilingTests(unittest.TestCase):
    def profile(self, value):
        return profile_json(json.dumps(value, ensure_ascii=False).encode(), "data.json")

    def test_records_use_union_of_keys_and_distinguish_null_and_absent(self):
        p = self.profile([{"id": "001", "value": 1}, {"id": "002", "value": None}, {"id": "003", "extra": True}])
        self.assertEqual(p["summary"], {"row_count": 3, "column_count": 3, "duplicate_rows": 0, "missing_cells": 4, "missing_percent": 44.44})
        self.assertEqual([c["name"] for c in p["columns"]], ["id", "value", "extra"])
        c = p["columns"][1]
        self.assertEqual((c["null_count"], c["absent_count"], c["missing_count"]), (1, 1, 2))
        self.assertEqual(p["preview"][1][1], "null")
        self.assertEqual(p["preview"][2][1], "(ausente)")

    def test_strings_are_not_coerced_and_empty_string_false_and_zero_are_present(self):
        p = self.profile([{"code": "001", "number": "2", "date": "2026-01-01", "s": "", "b": False, "n": 0}])
        self.assertEqual(p["summary"]["missing_cells"], 0)
        self.assertEqual([c["inferred_type"] for c in p["columns"]], ["string", "string", "string", "string", "boolean", "integer"])

    def test_nested_arrays_and_objects_are_inventoried_without_dot_key_collisions(self):
        p = self.profile([{"a.b": 1, "a": {"b": [None, 2]}, "[*]": True}, {"a": {"b": []}}])
        paths = {f["path"]: f for f in p["structure"]}
        self.assertIn('$[*]["a.b"]', paths)
        self.assertIn('$[*]["a"]["b"][*]', paths)
        self.assertIn('$[*]["[*]"]', paths)
        self.assertEqual(paths['$[*]["a"]["b"]']["minimum_length"], 0)
        self.assertEqual(paths['$[*]["a"]["b"]']["maximum_length"], 2)
        self.assertEqual(paths['$[*]["a"]["b"][*]']["null_count"], 1)

    def test_root_object_is_one_record_with_its_nested_values_preserved(self):
        p = self.profile({"meta": {"version": 1}, "data": [{"n": 1}, {"n": 2}]})
        self.assertEqual(p["summary"]["row_count"], 1)
        self.assertEqual([c["inferred_type"] for c in p["columns"]], ["object", "array"])
        self.assertIn('$["data"][*]["n"]', [f["path"] for f in p["structure"]])

    def test_scalar_array_and_mixed_array_have_explicit_synthetic_value_column(self):
        for value, count in ((42, 1), (None, 1), ([1, True, "1", {"a": 2}], 4), ([], 0), ({}, 1), ([{}, {}], 2)):
            with self.subTest(value=value):
                p = self.profile(value)
                self.assertEqual(p["summary"]["row_count"], count)
                self.assertTrue(p["columns"][0]["synthetic"])
                self.assertTrue(p["warnings"])
                if value is None:
                    self.assertEqual(p["columns"][0]["inferred_type"], "null")

    def test_duplicates_ignore_key_order_and_equivalent_numbers_but_not_booleans(self):
        p = profile_json(b'[{"a":1,"b":2},{"b":2.0,"a":1.0},{"a":true,"b":2}]', "data.json")
        self.assertEqual(p["summary"]["duplicate_rows"], 1)
        self.assertEqual(p["columns"][0]["unique_count"], 2)
        self.assertEqual(p["columns"][0]["inferred_type"], "mixed")

    def test_decimal_precision_is_kept_and_report_is_json_serializable(self):
        p = profile_json(b'[{"v":0.12345678901234567890123456789},{"v":2}]', "data.json")
        self.assertEqual(p["columns"][0]["minimum"], "0.12345678901234567890123456789")
        self.assertEqual(p["columns"][0]["maximum"], "2")
        json.dumps(p)

    def test_preview_limit_is_not_an_analysis_limit(self):
        p = self.profile([{"v": i} for i in range(30)])
        self.assertEqual(len(p["preview"]), 10)
        self.assertEqual(p["columns"][0]["unique_count"], 30)
        self.assertEqual(p["columns"][0]["maximum"], "29")
        self.assertEqual(p["coverage"], "complete")

    def test_duplicate_properties_invalid_unicode_nonfinite_and_json_lines_rejected(self):
        for data in (b'{"a":1,"a":2}', b'{"v":NaN}', b'{"v":Infinity}', b'{"v":-Infinity}', b'{"v":"\\ud800"}', b'{"\\ud800":1}', b'{"a":', b'{"a":1}\n{"a":2}', b'<!DOCTYPE html>', b''):
            with self.subTest(data=data), self.assertRaises(InspectionError):
                profile_json(data, "data.json")

    def test_unicode_encodings(self):
        for encoding in ("utf-8-sig", "utf-16", "utf-32"):
            p = profile_json('{"nome":"Ação"}'.encode(encoding), "data.json")
            self.assertEqual(p["preview"][0][0], '"Ação"')

    def test_limits_never_return_partial_statistics(self):
        cases = [("MAX_JSON_DEPTH", 2, {"a": {"b": {"c": 1}}}), ("MAX_JSON_NODES", 3, [1, 2, 3]),
                 ("MAX_JSON_PATHS", 2, {"a": 1, "b": 2}), ("MAX_COLUMNS", 1, {"a": 1, "b": 2}),
                 ("MAX_ROWS", 1, [1, 2]), ("MAX_CELL_CHARS", 2, {"a": "long"})]
        for constant, limit, value in cases:
            with self.subTest(constant=constant), patch("json_profiling." + constant, limit):
                with self.assertRaises(InspectionError) as error:
                    self.profile(value)
                self.assertEqual(error.exception.status_code, 413)
        with self.assertRaises(InspectionError):
            profile_json(b"x" * (MAX_FILE_BYTES + 1), "data.json")

    def test_extreme_numbers_are_rejected_without_float_overflow(self):
        for literal in (b"1e99999999999", b"1e-99999999999", b"1" * 1001):
            with self.subTest(literal=literal[:30]), self.assertRaises(InspectionError):
                profile_json(literal, "data.json")


if __name__ == "__main__":
    unittest.main()
