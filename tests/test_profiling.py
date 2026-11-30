"""Conteúdo real de CSV, inferência conservadora e limites de análise integral."""

import hashlib
import unittest
from unittest.mock import patch

from profiling import CsvOptions, InspectionError, MAX_FILE_BYTES, profile_csv


class ProfilingTests(unittest.TestCase):
    def profile(self, text, **options):
        return profile_csv(text.encode("utf-8"), "dados.csv", CsvOptions(**options))

    def test_full_file_statistics_and_column_positions(self):
        result = self.profile("id,value,note\n001,1.5,alpha\n002,,beta\n002,,beta\n003,2.5,\n")
        self.assertEqual(result["summary"], {"row_count": 4, "column_count": 3, "duplicate_rows": 1,
                                             "missing_cells": 3, "missing_percent": 25.0})
        identifier, value, note = result["columns"]
        self.assertEqual(identifier["inferred_type"], "string")
        self.assertEqual(value["inferred_type"], "number")
        self.assertEqual((value["minimum"], value["maximum"]), ("1.5", "2.5"))
        self.assertEqual(value["missing_percent"], 50)
        self.assertEqual(note["unique_count"], 2)
        self.assertEqual([column["index"] for column in result["columns"]], [1, 2, 3])
        self.assertEqual(result["coverage"], "complete")

    def test_preview_limit_does_not_limit_statistics_or_hash(self):
        data = ("n\n" + "\n".join(str(i) for i in range(30)) + "\n").encode()
        result = profile_csv(data, "sample.csv")
        self.assertEqual(len(result["preview"]), 10)
        self.assertEqual(result["summary"]["row_count"], 30)
        self.assertEqual(result["columns"][0]["unique_count"], 30)
        self.assertEqual(result["columns"][0]["maximum"], "29")
        self.assertEqual(result["file"]["sha256"], hashlib.sha256(data).hexdigest())

    def test_semicolon_and_quoted_delimiters_and_newlines(self):
        result = self.profile('id;note\r\n1;"alpha,beta"\r\n2;"duas\nlinhas"\r\n')
        self.assertEqual(result["delimiter"], ";")
        self.assertEqual(result["summary"]["row_count"], 2)
        self.assertEqual(result["preview"][1], ["2", "duas\nlinhas"])

    def test_tab_and_pipe_can_be_selected(self):
        for delimiter, separator in (("tab", "\t"), ("pipe", "|")):
            with self.subTest(delimiter=delimiter):
                result = self.profile(f"a{separator}b\n1{separator}2\n", delimiter=delimiter)
                self.assertEqual(result["summary"]["column_count"], 2)
                self.assertEqual(result["delimiter"], separator)

    def test_unicode_bom_utf16_and_windows_1252(self):
        text = "local,valor\nAção,2\n"
        for encoding in ("utf-8-sig", "utf-16", "cp1252"):
            with self.subTest(encoding=encoding):
                result = profile_csv(text.encode(encoding), "sample.csv")
                self.assertEqual(result["columns"][0]["name"], "local")
                self.assertEqual(result["preview"][0][0], "Ação")
        self.assertTrue(profile_csv(text.encode("cp1252"), "sample.csv")["warnings"])

    def test_explicit_wrong_encoding_fails_instead_of_replacing_text(self):
        with self.assertRaisesRegex(InspectionError, "codificação"):
            profile_csv("a\nação\n".encode("cp1252"), "sample.csv", CsvOptions(encoding="utf-8-sig"))

    def test_markers_are_opt_in_and_do_not_treat_zero_as_missing(self):
        text = "value\nNA\nnull\n0\n\" \"\n"
        result = self.profile(text)
        self.assertEqual(result["summary"]["missing_cells"], 1)
        result = self.profile(text, missing_values=("na", "NULL"))
        self.assertEqual(result["summary"]["missing_cells"], 3)
        self.assertEqual(result["columns"][0]["inferred_type"], "integer")
        self.assertEqual(result["columns"][0]["minimum"], "0")

    def test_duplicate_rows_compare_original_values(self):
        result = self.profile('a,b\nNA,x\nnull,x\n" NA ",x\nNA,x\n', missing_values=("na", "null"))
        self.assertEqual(result["summary"]["missing_cells"], 4)
        self.assertEqual(result["summary"]["duplicate_rows"], 1)

    def test_no_header_preserves_first_data_record(self):
        result = self.profile("1,2\n3,4\n", has_header=False)
        self.assertEqual([column["name"] for column in result["columns"]], ["Coluna 1", "Coluna 2"])
        self.assertEqual(result["summary"]["row_count"], 2)
        self.assertEqual(result["preview"][0], ["1", "2"])

    def test_numeric_first_record_warns_but_does_not_change_header_choice(self):
        result = self.profile("1,2\n3,4\n")
        self.assertEqual(result["summary"]["row_count"], 1)
        self.assertTrue(any("cabeçalho" in warning for warning in result["warnings"]))

    def test_blank_and_duplicate_headers_are_not_merged(self):
        result = self.profile("a,a,\n1,x,2\n2,y,3\n")
        self.assertEqual([column["name"] for column in result["columns"]], ["a", "a", "Coluna 3"])
        self.assertEqual(len(result["columns"]), 3)
        self.assertEqual(len(result["warnings"]), 2)

    def test_header_only_has_no_invented_types_or_rows(self):
        result = self.profile("a,b\n")
        self.assertEqual(result["summary"]["row_count"], 0)
        self.assertTrue(all(column["inferred_type"] == "unknown" for column in result["columns"]))
        self.assertTrue(all(column["minimum"] is None for column in result["columns"]))
        self.assertEqual(result["preview"], [])

    def test_blank_records_are_reported_separately(self):
        result = self.profile("\na,b\n\n1,2\n,\n")
        self.assertEqual(result["blank_records_skipped"], 2)
        self.assertEqual(result["summary"]["row_count"], 2)
        self.assertEqual(result["summary"]["missing_cells"], 2)

    def test_boolean_iso_date_datetime_and_mixed_types(self):
        result = self.profile("b,date,time,mix\ntrue,2024-02-29,2024-02-29T12:30:00Z,1\nfalse,2024-03-01,2024-03-01T12:30:00+00:00,word\n")
        self.assertEqual([column["inferred_type"] for column in result["columns"]], ["boolean", "date", "datetime", "mixed"])
        self.assertIsNone(result["columns"][-1]["minimum"])
        self.assertTrue(any("mistos" in warning for warning in result["warnings"]))

    def test_invalid_date_and_non_finite_and_local_numbers_remain_text(self):
        result = self.profile('date,big,decimal\n2024-02-30,NaN,"1,5"\n')
        self.assertTrue(all(column["inferred_type"] == "string" for column in result["columns"]))

    def test_display_truncation_does_not_change_unique_values(self):
        prefix = "x" * 200
        result = self.profile(f"a\n{prefix}1\n{prefix}2\n")
        self.assertEqual(result["columns"][0]["unique_count"], 2)
        self.assertTrue(result["preview"][0][0].endswith("…"))
        self.assertEqual(len(result["preview"][0][0]), 161)

    def test_bad_csv_and_html_and_binary_are_rejected(self):
        for data in (b"", b"  ", b"\n\n", b"a,b\n1\n", b'a,b\n1,"unclosed', b"<!doctype html><html>error</html>", b"a\x00b\n", b"PK\x03\x04binary"):
            with self.subTest(data=data), self.assertRaises(InspectionError):
                profile_csv(data, "sample.csv")

    def test_byte_row_column_and_cell_limits_fail_without_partial_report(self):
        with self.assertRaises(InspectionError) as error:
            profile_csv(b"x" * (MAX_FILE_BYTES + 1), "sample.csv")
        self.assertEqual(error.exception.status_code, 413)
        for constant, limit, text in (("MAX_ROWS", 1, "a\n1\n2\n"), ("MAX_COLUMNS", 1, "a,b\n1,2\n"), ("MAX_CELL_CHARS", 3, "a\nlong\n")):
            with self.subTest(constant=constant), patch("profiling." + constant, limit):
                with self.assertRaises(InspectionError) as error:
                    self.profile(text)
                self.assertEqual(error.exception.status_code, 413)

    def test_read_options_reject_invalid_values(self):
        for options in ({"delimiter": "!"}, {"encoding": "pickle"}, {"has_header": "invalid"},
                        {"missing_values": "a" * 41}, {"missing_values": ",".join(str(i) for i in range(11))}):
            with self.subTest(options=options), self.assertRaises(InspectionError):
                CsvOptions.from_form(options)
        self.assertTrue(CsvOptions.from_form({}).has_header)
        self.assertFalse(CsvOptions.from_form({"has_header": "off"}).has_header)


if __name__ == "__main__":
    unittest.main()
