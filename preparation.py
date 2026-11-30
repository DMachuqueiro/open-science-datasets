"""Preparação reproduzível. Os bytes originais são sempre preservados."""

import copy
import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from jsonschema import Draft4Validator

from json_profiling import _identity, _text, profile_json
from profiling import CsvOptions, InspectionError, _decode, profile_csv

TYPES = ("string", "integer", "number", "boolean", "date", "datetime", "object", "array", "any")
ROLES = {"input": "Entrada", "target": "Alvo", "ignore": "Contexto / excluir do treino"}
TASKS = {"exploration": "Exploração", "classification": "Classificação", "regression": "Regressão", "clustering": "Agrupamento", "other": "Outra"}


def read_table(data, filename, kind, options):
    if kind == "csv":
        options = CsvOptions(**{**options, "missing_values": tuple(options.get("missing_values", []))})
        report = profile_csv(data, filename, options)
        text, _, _ = _decode(data, options.encoding)
        records = [row for row in csv.reader(io.StringIO(text, newline=""), delimiter=report["delimiter"], strict=True) if row]
        if options.has_header:
            records = records[1:]
        markers = {value.casefold() for value in options.missing_values}
        rows = [[None if not v.strip() or v.strip().casefold() in markers else v for v in row] for row in records]
    else:
        report = profile_json(data, filename)
        root = json.loads(data, parse_float=Decimal)
        records = root if isinstance(root, list) else [root]
        tabular = bool(records) and all(isinstance(row, dict) for row in records) and any(records)
        rows = [[row.get(column["name"]) if tabular else row for column in report["columns"]] for row in records]
    fields = []
    used = set()
    for index, column in enumerate(report["columns"]):
        name = column["name"] or f"coluna_{index + 1}"
        base = name
        suffix = 2
        while name in used:
            name = f"{base}_{suffix}"
            suffix += 1
        used.add(name)
        inferred = column["inferred_type"]
        fields.append({"id": f"c{index}", "name": name, "original_name": column["name"],
                       "type": "string" if kind == "csv" else inferred if inferred in TYPES else "any",
                       "description": "", "role": "input"})
    return fields, [dict(zip((field["id"] for field in fields), row)) for row in rows], report


def cast(value, kind):
    if value is None or kind == "any":
        return value
    try:
        if kind == "string":
            return value if isinstance(value, str) else _text(value)
        if kind == "integer":
            if isinstance(value, bool) or not re.fullmatch(r"[+-]?[0-9]{1,1000}", str(value).strip()):
                raise ValueError
            return int(value)
        if kind == "number":
            if isinstance(value, (bool, dict, list)):
                raise ValueError
            number = Decimal(str(value).strip())
            if not number.is_finite() or abs(number.as_tuple().exponent) > 10000:
                raise ValueError
            return number
        if kind == "boolean":
            if isinstance(value, bool):
                return value
            if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
                return value.strip().lower() == "true"
            raise ValueError
        if kind in {"object", "array"}:
            if isinstance(value, str):
                profile_json(value.encode("utf-8"), "cell.json")
            decoded = json.loads(value, parse_float=Decimal) if isinstance(value, str) else value
            if not isinstance(decoded, dict if kind == "object" else list):
                raise ValueError
            return decoded
        if kind == "date":
            if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                raise ValueError
            return date.fromisoformat(value).isoformat()
        if kind == "datetime":
            if not isinstance(value, str):
                raise ValueError
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError
            return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    except (ValueError, TypeError, InvalidOperation, OverflowError, RecursionError):
        raise InspectionError(f"O valor não é compatível com o tipo {kind}. Revê as anotações ou trata os dados.") from None
    raise InspectionError("Tipo de campo não suportado.", 400)


def build(data, state):
    fields, rows, report = read_table(data, state["filename"], state["format"], state["options"])
    for operation in state["operations"]:
        kind = operation["kind"]
        if kind == "select":
            fields = [field for field in fields if field["id"] in operation["columns"]]
            rows = [{field["id"]: row[field["id"]] for field in fields} for row in rows]
        elif kind == "drop_missing":
            rows = [row for row in rows if all(value is not None for value in row.values())]
        elif kind == "fill":
            column = operation["column"]
            if column not in {field["id"] for field in fields}:
                raise InspectionError("A coluna de preenchimento já não está selecionada.")
            for row in rows:
                if row[column] is None:
                    row[column] = operation["value"]
        elif kind == "trim":
            rows = [{key: value.strip() if isinstance(value, str) else value for key, value in row.items()} for row in rows]
        elif kind == "deduplicate":
            seen, unique = set(), []
            for row in rows:
                interpreted = {field["id"]: cast(row[field["id"]], operation.get("types", {}).get(field["id"], field["type"])) for field in fields}
                key = _identity(interpreted)
                if key not in seen:
                    seen.add(key)
                    unique.append(row)
            rows = unique
    for field in fields:
        annotation = state.get("annotations", {}).get(field["id"], {})
        field.update(annotation)
        for row in rows:
            try:
                row[field["id"]] = cast(row[field["id"]], field["type"])
            except InspectionError as exc:
                raise InspectionError(f"Campo «{field['name']}»: {exc}") from exc
    if len({field["name"] for field in fields}) != len(fields):
        raise InspectionError("Os nomes dos campos preparados têm de ser únicos.", 400)
    return fields, rows, report


def change(state, form, fields):
    updated = copy.deepcopy(state)
    updated["revision"] = state.get("revision", 0) + 1
    action = form.get("action", "")
    ids = {field["id"] for field in fields}
    operation = {"kind": action}
    if action == "undo":
        if updated["operations"]:
            updated["operations"].pop()
    elif action == "reset":
        updated["operations"], updated["annotations"] = [], {}
    elif action == "annotate":
        purpose, task = form.get("purpose", "").strip(), form.get("task", "")
        if len(purpose) > 2000 or task not in TASKS:
            raise InspectionError("Indica uma finalidade até 2000 caracteres e uma tarefa válida.", 400)
        updated["purpose"], updated["task"] = purpose, task
        for field in fields:
            prefix = field["id"] + "_"
            annotation = {"name": form.get(prefix + "name", "").strip(), "description": form.get(prefix + "description", "").strip(),
                          "type": form.get(prefix + "type", ""), "role": form.get(prefix + "role", "")}
            if (not annotation["name"] or len(annotation["name"]) > 200 or len(annotation["description"]) > 1000
                    or annotation["type"] not in TYPES or annotation["role"] not in ROLES):
                raise InspectionError("Revê os nomes, tipos e papéis dos campos (nome até 200 e descrição até 1000 caracteres).", 400)
            updated["annotations"][field["id"]] = annotation
        operation["annotations"] = copy.deepcopy(updated["annotations"])
        operation.update(purpose=purpose, task=task)
    else:
        if len(updated["operations"]) >= 20:
            raise InspectionError("O limite é de 20 transformações. Desfaz uma operação ou repõe o original.", 400)
        if action == "select":
            selected = form.getlist("columns")
            if not selected or not set(selected) <= ids:
                raise InspectionError("Seleciona pelo menos uma coluna válida.", 400)
            operation["columns"] = selected
        elif action == "fill":
            value = form.get("value", "")
            if form.get("column") not in ids or not value or len(value) > 1000:
                raise InspectionError("Escolhe uma coluna e um valor de preenchimento até 1000 caracteres.", 400)
            operation.update(column=form["column"], value=value)
        elif action == "deduplicate":
            operation["types"] = {field["id"]: field["type"] for field in fields}
        elif action not in {"drop_missing", "trim"}:
            raise InspectionError("Operação não suportada.", 400)
        updated["operations"].append(operation)
    if len(updated["history"]) >= 100:
        raise InspectionError("O limite é de 100 ações por preparação. Cria uma nova preparação.", 400)
    operation = {**operation, "at": datetime.now(timezone.utc).isoformat()}
    updated["history"].append(operation)
    return updated


def validate_descriptor(descriptor, name):
    schema = json.loads((Path(__file__).parent / "schemas" / (name + ".json")).read_text(encoding="utf-8"))
    errors = sorted(Draft4Validator(schema).iter_errors(descriptor), key=lambda error: str(error.path))
    if errors:
        raise InspectionError("A descrição não cumpre a norma Frictionless: " + errors[0].message)


def export_package(data, state):
    fields, rows, _ = build(data, state)
    if not state.get("purpose") or not any(field["role"] == "input" for field in fields):
        raise InspectionError("Guarda a finalidade e pelo menos um campo de entrada antes de exportar.", 400)
    targets = sum(field["role"] == "target" for field in fields)
    if targets > 1 or (state["task"] in {"classification", "regression"} and targets != 1):
        raise InspectionError("Classificação e regressão exigem um campo alvo; é suportado no máximo um alvo.", 400)
    strings = {value for row in rows for value in row.values() if isinstance(value, str)}
    missing_marker = "__MISSING__"
    while missing_marker in strings:
        missing_marker += "_"
    schema = {"fields": [{"name": field["name"], "type": field["type"], "description": field["description"],
                            "mlRole": field["role"]} for field in fields], "missingValues": [missing_marker]}
    validate_descriptor(schema, "table-schema")
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow([field["name"] for field in fields])
    for row in rows:
        values = [row[field["id"]] for field in fields]
        writer.writerow([missing_marker if value is None else value if isinstance(value, str) else _text(value) for value in values])
    prepared = output.getvalue().encode("utf-8")
    source = state["source"]
    package = {"profile": "tabular-data-package", "name": "prepared-dataset", "title": source.get("title") or "Dataset preparado",
               "sources": [{"title": source.get("title") or "Fonte", "path": source["record_url"]}],
               "resources": [{"profile": "tabular-data-resource", "name": "prepared", "path": "data.csv", "format": "csv", "encoding": "utf-8", "schema": schema}],
               "ml": {"purpose": state["purpose"], "task": state["task"], "annotationVersion": 1},
               "provenance": "provenance.json"}
    license_info = source.get("license")
    license_known = bool(license_info and any(license_info.values()))
    if license_info and (license_info.get("identifier") or license_info.get("url")):
        entry = {}
        if license_info.get("identifier"):
            entry["name"] = license_info["identifier"]
        if license_info.get("url"):
            entry["path"] = license_info["url"]
        package["licenses"] = [entry]
    package["licenseStatus"] = "provided-by-source" if license_known else "unknown"
    validate_descriptor(package, "data-package")
    provenance = {"source": source, "sourceFilename": state["filename"], "originalSha256": hashlib.sha256(data).hexdigest(),
                  "preparedSha256": hashlib.sha256(prepared).hexdigest(), "readingOptions": state["options"],
                  "normalization": "CSV: marcadores de ausência tornam-se null; JSON: propriedades ausentes tornam-se null na vista tabular. Objetos/listas mantidos em células JSON.",
                  "operations": state["operations"], "history": state["history"], "fieldMapping": fields,
                  "exportedAt": datetime.now(timezone.utc).isoformat(), "standards": {"Data Package": "1", "Table Schema": "1"},
                  "license": license_info, "licenseStatus": "provided-by-source" if license_known else "unknown"}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("data.csv", prepared)
        archive.writestr("data.json", _text([{field["name"]: row[field["id"]] for field in fields} for row in rows]))
        for name, content in (("datapackage.json", package), ("table-schema.json", schema), ("provenance.json", provenance)):
            archive.writestr(name, json.dumps(content, ensure_ascii=False, indent=2))
        archive.writestr("original." + state["format"], data)
        archive.writestr("README.txt", "Dados preparados a partir de um ficheiro remoto. Consulte provenance.json, a licença da fonte e as anotações mlRole. Campos de contexto não são automaticamente removidos; exclua-os no treino. CSV mantém textos que podem ser fórmulas numa folha de cálculo; importe como texto. As normas validam a descrição; os valores são validados pelos tipos suportados antes da exportação.\n")
    return buffer.getvalue()
