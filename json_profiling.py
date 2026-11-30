"""Perfil de JSON: tipos nativos, vista de registos e inventário aninhado completo."""

import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from profiling import DISPLAY_CHARS, MAX_CELL_CHARS, MAX_COLUMNS, MAX_FILE_BYTES, MAX_ROWS, PREVIEW_ROWS, InspectionError

MAX_JSON_DEPTH = 32
MAX_JSON_NODES = 200_000
MAX_JSON_PATHS = 2_000
LABELS = {"null": "Nulo", "boolean": "Booleano", "integer": "Inteiro", "number": "Número decimal",
          "string": "Texto", "object": "Objeto", "array": "Lista", "mixed": "Tipos mistos", "unknown": "Sem valores"}


def _kind(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, Decimal):
        return "number"
    return "object" if isinstance(value, dict) else "array" if isinstance(value, list) else "string"


def _text(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, list):
        return "[" + ",".join(_text(item) for item in value) + "]"
    if isinstance(value, dict):
        return "{" + ",".join(json.dumps(key, ensure_ascii=False) + ":" + _text(value[key]) for key in sorted(value)) + "}"
    return json.dumps(value, ensure_ascii=False)


def _display(value):
    text = _text(value)
    return text if len(text) <= DISPLAY_CHARS else text[:DISPLAY_CHARS] + "…"


def _identity(value):
    # Tipos distintos: true não é 1; ordem das propriedades não altera um objeto.
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return (_kind(value), value)
    if isinstance(value, (int, Decimal)):
        return ("numeric", Decimal(value))
    if isinstance(value, list):
        return ("array", tuple(_identity(item) for item in value))
    return ("object", tuple((key, _identity(value[key])) for key in sorted(value)))


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InspectionError("O JSON contém uma propriedade repetida no mesmo objeto; a análise não substitui valores silenciosamente.")
        result[key] = value
    return result


def _number(value):
    if len(value) > 1_000:
        raise InspectionError("O JSON contém um número demasiado longo.", 413)
    number = Decimal(value)
    if not number.is_finite() or abs(number.as_tuple().exponent) > 10_000:
        raise InspectionError("O JSON contém um número fora dos limites suportados.", 413)
    return number


def _integer(value):
    if len(value) > 1_000:
        raise InspectionError("O JSON contém um número demasiado longo.", 413)
    return int(value)


def _constant(value):
    raise InspectionError("O JSON não pode conter NaN ou Infinity.")


def _structure(root):
    paths = {}
    nodes = depth_seen = 0

    def visit(value, path, depth):
        nonlocal nodes, depth_seen
        nodes += 1
        depth_seen = max(depth_seen, depth)
        if depth > MAX_JSON_DEPTH or nodes > MAX_JSON_NODES:
            raise InspectionError("O JSON excede os limites de profundidade ou de valores analisados.", 413)
        if isinstance(value, str):
            if len(value) > MAX_CELL_CHARS:
                raise InspectionError("O JSON contém um texto demasiado longo.", 413)
            if any(0xD800 <= ord(char) <= 0xDFFF for char in value):
                raise InspectionError("O JSON contém sequências Unicode inválidas.")
        if path not in paths:
            if len(paths) >= MAX_JSON_PATHS:
                raise InspectionError("O JSON excede o limite de caminhos estruturais suportados.", 413)
            paths[path] = {"path": path, "types": Counter(), "occurrences": 0, "null_count": 0,
                           "examples": [], "minimum_length": None, "maximum_length": None}
        entry = paths[path]
        kind = _kind(value)
        entry["types"][kind] += 1
        entry["occurrences"] += 1
        entry["null_count"] += value is None
        if isinstance(value, (dict, list)):
            length = len(value)
            entry["minimum_length"] = length if entry["minimum_length"] is None else min(entry["minimum_length"], length)
            entry["maximum_length"] = length if entry["maximum_length"] is None else max(entry["maximum_length"], length)
            example = f"{LABELS[kind]} ({length} elementos)"
        else:
            example = _display(value)
        if example not in entry["examples"] and len(entry["examples"]) < 3:
            entry["examples"].append(example)
        if isinstance(value, dict):
            for key, child in value.items():
                if len(key) > MAX_CELL_CHARS or any(0xD800 <= ord(c) <= 0xDFFF for c in key):
                    raise InspectionError("O JSON contém um nome de propriedade inválido ou demasiado longo.")
                visit(child, path + "[" + json.dumps(key, ensure_ascii=False) + "]", depth + 1)
        elif isinstance(value, list):
            for child in value:
                visit(child, path + "[*]", depth + 1)

    visit(root, "$", 0)
    for entry in paths.values():
        entry["types"] = dict(entry["types"])
        entry["type_labels"] = ", ".join(f"{LABELS[kind]}: {count}" for kind, count in entry["types"].items())
    return list(paths.values()), nodes, depth_seen


def profile_json(data, filename, source=None):
    if len(data) > MAX_FILE_BYTES:
        raise InspectionError("O ficheiro excede o limite de 5 MiB para análise.", 413)
    try:
        root = json.loads(data, object_pairs_hook=_pairs, parse_int=_integer, parse_float=_number, parse_constant=_constant)
    except RecursionError as exc:
        raise InspectionError("O JSON excede a profundidade suportada.", 413) from exc
    except (ValueError, UnicodeError, InvalidOperation) as exc:
        raise InspectionError("JSON inválido. É necessário um único documento JSON em UTF-8, UTF-16 ou UTF-32; JSON Lines não é suportado.") from exc
    structure, nodes, depth = _structure(root)
    warnings = []
    if isinstance(root, list):
        records = root
        tabular = bool(records) and all(isinstance(item, dict) for item in records) and any(records)
        description = "Cada elemento da lista raiz corresponde a um registo."
    else:
        records = [root]
        tabular = isinstance(root, dict) and bool(root)
        description = "A raiz é um único registo. Objetos e listas aninhados são descritos no inventário estrutural; não são convertidos em linhas adicionais."
    if len(records) > MAX_ROWS:
        raise InspectionError("O JSON excede o limite de 50 000 registos na vista tabular.", 413)
    names = list(dict.fromkeys(key for row in records for key in row)) if tabular else ["valor"]
    if len(names) > MAX_COLUMNS:
        raise InspectionError("O JSON excede o limite de 200 campos na vista tabular.", 413)
    columns, preview = [], []
    for i, name in enumerate(names):
        values = [(row[name] if tabular else row) for row in records if not tabular or name in row]
        absent = len(records) - len(values)
        nulls = sum(value is None for value in values)
        non_null = [value for value in values if value is not None]
        types = Counter(_kind(value) for value in non_null)
        if not types:
            inferred = "null" if nulls else "unknown"
        elif set(types) <= {"integer", "number"}:
            inferred = "number" if "number" in types else "integer"
        else:
            inferred = next(iter(types)) if len(types) == 1 else "mixed"
        examples = []
        seen = set()
        for value in non_null:
            identity = _identity(value)
            if identity not in seen and len(examples) < 3:
                examples.append(_display(value))
            seen.add(identity)
        numeric = [Decimal(value) for value in non_null] if inferred in {"integer", "number"} else []
        columns.append({"index": i + 1, "name": name, "original_name": name, "synthetic": not tabular,
                        "inferred_type": inferred, "type_label": LABELS[inferred], "type_counts": {**dict(types), **({"null": nulls} if nulls else {})},
                        "missing_count": absent + nulls, "absent_count": absent, "null_count": nulls,
                        "non_missing_count": len(non_null), "unique_count": len(seen), "examples": examples,
                        "missing_percent": round(100 * (absent + nulls) / len(records), 2) if records else 0,
                        "minimum": str(min(numeric)) if numeric else None, "maximum": str(max(numeric)) if numeric else None})
    for row in records[:PREVIEW_ROWS]:
        preview.append([_display(row[name]) if name in row else "(ausente)" for name in names] if tabular else [_display(row)])
    identities = {_identity(row) for row in records}
    missing = sum(column["missing_count"] for column in columns)
    if not records:
        warnings.append("A lista raiz está vazia; não há registos para observar os tipos dos campos.")
    if not tabular:
        warnings.append("A coluna 'valor' é uma vista do valor raiz ou dos elementos da lista, não uma propriedade publicada no ficheiro.")
    if any(column["inferred_type"] == "mixed" for column in columns):
        warnings.append("Existem campos com tipos JSON diferentes entre os registos.")
    return {"report_version": 2, "format": "json", "analyzed_at": datetime.now(timezone.utc).isoformat(),
            "file": {"name": filename, "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()},
            "source": source or {"kind": "unknown", "license": None}, "encoding": "JSON Unicode (UTF-8/16/32)",
            "coverage": "complete", "root_type": LABELS[_kind(root)], "record_description": description,
            "node_count": nodes, "maximum_depth": depth, "structure": structure,
            "summary": {"row_count": len(records), "column_count": len(columns), "duplicate_rows": len(records) - len(identities),
                        "missing_cells": missing, "missing_percent": round(100 * missing / (len(records) * len(columns)), 2) if records else 0},
            "columns": columns, "preview": preview, "preview_limit": PREVIEW_ROWS, "display_value_limit": DISPLAY_CHARS, "warnings": warnings}
