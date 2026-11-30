"""Análise integral de CSV pequenos, sem alterar ou executar o seu conteúdo."""

import csv
import hashlib
import io
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ROWS = 50_000
MAX_COLUMNS = 200
MAX_CELL_CHARS = 16_384
PREVIEW_ROWS = 10
DISPLAY_CHARS = 160
DELIMITERS = {"auto": None, "comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|"}
ENCODINGS = {"auto", "utf-8-sig", "utf-16", "cp1252"}
TYPE_LABELS = {
    "integer": "Inteiro", "number": "Número decimal", "boolean": "Booleano",
    "date": "Data ISO", "datetime": "Data/hora ISO", "string": "Texto",
    "mixed": "Tipos mistos", "unknown": "Sem valores",
}


class InspectionError(Exception):
    def __init__(self, message, status_code=422):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class CsvOptions:
    delimiter: str = "auto"
    encoding: str = "auto"
    has_header: bool = True
    missing_values: tuple = ()

    @classmethod
    def from_form(cls, form):
        delimiter = form.get("delimiter", "auto")
        encoding = form.get("encoding", "auto")
        markers = tuple(dict.fromkeys(
            value.strip() for value in form.get("missing_values", "").split(",") if value.strip()
        ))
        header = form.get("has_header", "on")
        if delimiter not in DELIMITERS or encoding not in ENCODINGS or header not in {"on", "off"}:
            raise InspectionError("Escolhe um separador e uma codificação suportados.", 400)
        if len(markers) > 10 or any(len(value) > 40 for value in markers):
            raise InspectionError("Indica até 10 marcadores de valores em falta, com até 40 caracteres cada.", 400)
        return cls(delimiter, encoding, header == "on", markers)


def _decode(data, encoding):
    if encoding == "auto":
        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            encoding = "utf-16"
        else:
            try:
                return data.decode("utf-8-sig"), "UTF-8", []
            except UnicodeDecodeError:
                encoding = "cp1252"
    try:
        text = data.decode(encoding)
    except UnicodeError as exc:
        raise InspectionError("Não foi possível ler o texto. Experimenta outra codificação.") from exc
    label = {"utf-8-sig": "UTF-8", "utf-16": "UTF-16 (BOM)", "cp1252": "Windows-1252"}[encoding]
    warnings = ["A leitura usa Windows-1252. Confirma os acentos e escolhe outra codificação se necessário."] if encoding == "cp1252" else []
    return text, label, warnings


def _delimiter(text, option):
    if option != "auto":
        return DELIMITERS[option]
    sample = text[:65_536]
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        # O Sniffer pode falhar com uma só coluna ou linhas irregulares.
        # A validação da largura de cada registo ocorre sempre a seguir.
        first_line = sample.splitlines()[0]
        return max(",;\t|", key=first_line.count) if any(c in first_line for c in ",;\t|") else ","


def _kind(value):
    value = value.strip()
    if value.lower() in {"true", "false"}:
        return "boolean"
    # Zeros iniciais podem ser códigos: conservar a classificação como texto.
    if re.fullmatch(r"[+-]?(?:0|[1-9][0-9]*)", value) and len(value) <= 40:
        return "integer"
    if (len(value) <= 100 and re.fullmatch(
            r"[+-]?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", value)):
        try:
            if Decimal(value).is_finite():
                return "number"
        except InvalidOperation:
            pass
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            date.fromisoformat(value)
            return "date"
        except ValueError:
            pass
    if re.match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}", value):
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
            return "datetime"
        except ValueError:
            pass
    return "string"


def _inferred_type(types):
    kinds = set(types)
    if not kinds:
        return "unknown"
    if kinds <= {"integer", "number"}:
        return "number" if "number" in kinds else "integer"
    return next(iter(kinds)) if len(kinds) == 1 else "mixed"


def _display(value):
    return value if len(value) <= DISPLAY_CHARS else value[:DISPLAY_CHARS] + "…"


def profile_csv(data, filename, options=None, source=None):
    """Estatísticas de todos os registos aceites; apenas exemplos são abreviados."""
    options = options or CsvOptions()
    if len(data) > MAX_FILE_BYTES:
        raise InspectionError("O ficheiro excede o limite de 5 MiB para análise.", 413)
    if not data or not data.strip():
        raise InspectionError("O ficheiro está vazio.")
    text, encoding, warnings = _decode(data, options.encoding)
    if any(ord(char) < 32 and char not in "\r\n\t" for char in text):
        raise InspectionError("O ficheiro contém dados binários ou caracteres de controlo incompatíveis com CSV.")
    if text.lstrip().lower().startswith(("<!doctype html", "<html")):
        raise InspectionError("Foi recebida uma página HTML em vez de um ficheiro CSV.")
    if not text.strip():
        raise InspectionError("O ficheiro não contém registos CSV.")
    delimiter = _delimiter(text, options.delimiter)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    names = None
    columns = []
    distinct = []
    types = []
    numeric_bounds = []
    seen_rows = set()
    preview = []
    row_count = duplicates = blanks = 0
    missing_markers = {value.casefold() for value in options.missing_values}
    try:
        for record in reader:
            if not record:
                blanks += 1
                if blanks > MAX_ROWS:
                    raise InspectionError("O CSV excede o limite de registos em branco suportado.", 413)
                continue
            if len(record) > MAX_COLUMNS:
                raise InspectionError(f"O CSV excede o limite de {MAX_COLUMNS} colunas.", 413)
            if any(len(value) > MAX_CELL_CHARS for value in record):
                raise InspectionError(f"Uma célula excede o limite de {MAX_CELL_CHARS} caracteres.", 413)
            if names is None:
                original_names = record if options.has_header else [""] * len(record)
                names = [value.strip() or f"Coluna {i + 1}" for i, value in enumerate(original_names)]
                if options.has_header and any(not value.strip() for value in original_names):
                    warnings.append("Existem cabeçalhos vazios; são apresentados nomes por posição.")
                if len(set(names)) < len(names):
                    warnings.append("Existem nomes de colunas repetidos. Usa também a posição para distinguir as colunas.")
                if (options.has_header and len(record) > 1
                        and sum(_kind(value) != "string" for value in record) * 2 >= len(record)):
                    warnings.append("A primeira linha parece conter valores de dados. Confirma a opção de cabeçalho; escolher 'Sem cabeçalho' inclui essa linha na análise.")
                columns = [{"index": i + 1, "name": name, "original_name": original_names[i],
                            "missing_count": 0, "examples": []} for i, name in enumerate(names)]
                distinct = [set() for _ in names]
                types = [Counter() for _ in names]
                numeric_bounds = [[None, None] for _ in names]
                if options.has_header:
                    continue
            if len(record) != len(names):
                raise InspectionError(
                    f"O registo na linha física {reader.line_num} tem {len(record)} campos; "
                    f"eram esperados {len(names)}. Confirma o separador e o cabeçalho."
                )
            row_count += 1
            if row_count > MAX_ROWS:
                raise InspectionError(f"O CSV excede o limite de {MAX_ROWS} linhas de dados.", 413)
            row_key = tuple(record)
            if row_key in seen_rows:
                duplicates += 1
            seen_rows.add(row_key)
            if len(preview) < PREVIEW_ROWS:
                preview.append([_display(value) for value in record])
            for i, value in enumerate(record):
                if not value.strip() or value.strip().casefold() in missing_markers:
                    columns[i]["missing_count"] += 1
                    continue
                kind = _kind(value)
                types[i][kind] += 1
                if value not in distinct[i] and len(columns[i]["examples"]) < 3:
                    columns[i]["examples"].append(_display(value))
                distinct[i].add(value)
                if kind in {"integer", "number"}:
                    number = Decimal(value.strip())
                    lower, upper = numeric_bounds[i]
                    numeric_bounds[i] = [number if lower is None else min(lower, number),
                                         number if upper is None else max(upper, number)]
    except csv.Error as exc:
        raise InspectionError("O CSV tem aspas inválidas ou um campo demasiado grande. Confirma o ficheiro e o separador.") from exc
    if names is None:
        raise InspectionError("O ficheiro não contém registos CSV.")
    for i, column in enumerate(columns):
        inferred = _inferred_type(types[i])
        column.update({
            "inferred_type": inferred, "type_label": TYPE_LABELS[inferred],
            "type_counts": dict(types[i]), "non_missing_count": row_count - column["missing_count"],
            "missing_percent": round(100 * column["missing_count"] / row_count, 2) if row_count else 0,
            "unique_count": len(distinct[i]),
            "minimum": str(numeric_bounds[i][0]) if inferred in {"integer", "number"} else None,
            "maximum": str(numeric_bounds[i][1]) if inferred in {"integer", "number"} else None,
        })
    missing = sum(column["missing_count"] for column in columns)
    if not row_count:
        warnings.append("O ficheiro só tem cabeçalho; não existem linhas de dados para inferir tipos.")
    if any(column["inferred_type"] == "mixed" for column in columns):
        warnings.append("Há colunas com tipos mistos; confirma a sua interpretação antes de preparar os dados.")
    return {
        "report_version": 2, "format": "csv", "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "file": {"name": filename, "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()},
        "source": source or {"kind": "unknown", "license": None},
        "encoding": encoding, "delimiter": delimiter,
        "has_header": options.has_header, "missing_values": ["", *options.missing_values],
        "coverage": "complete", "blank_records_skipped": blanks,
        "summary": {"row_count": row_count, "column_count": len(columns), "duplicate_rows": duplicates,
                    "missing_cells": missing,
                    "missing_percent": round(100 * missing / (row_count * len(columns)), 2) if row_count else 0},
        "columns": columns, "preview": preview, "preview_limit": PREVIEW_ROWS,
        "display_value_limit": DISPLAY_CHARS, "warnings": warnings,
    }
