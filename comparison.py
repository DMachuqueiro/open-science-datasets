"""Comparação uniforme de metadados, sem descarregar ficheiros automaticamente."""

from concurrent.futures import ThreadPoolExecutor

from flask import Blueprint, render_template, request

from zenodo import ZenodoError, get_dataset
from sources import get_reference, valid_reference
from storage import save_dataset

comparison = Blueprint("comparison", __name__)
MAX_COMPARE = 4


def _display(value):
    if value is None:
        return {"text": "Não disponibilizado pela fonte.", "missing": True}
    if value == "" or value == []:
        return {"text": "Campo vazio na fonte.", "missing": True}
    return {"text": str(value), "missing": False}


def _fields(dataset):
    formats = list(dict.fromkeys([*(dataset.formats or []), *(file.format for file in dataset.files or [] if file.format)]))
    if dataset.files and any(not file.format for file in dataset.files):
        formats.append("Formato não disponibilizado para alguns ficheiros.")
    authors = None if dataset.authors is None else "; ".join(
        author.name or "Nome não disponibilizado" for author in dataset.authors
    )
    sizes_known = dataset.files is not None and all(file.size is not None for file in dataset.files)
    return [dataset.source, dataset.short_description, authors, dataset.doi,
            dataset.publication_date, dataset.updated,
            (dataset.license.name or dataset.license.identifier) if dataset.license else None,
            ", ".join(dataset.keywords) if dataset.keywords is not None else None,
            ", ".join(formats) if dataset.files is not None or dataset.formats is not None else None,
            len(dataset.files) if dataset.files is not None else None,
            f"{sum(file.size for file in dataset.files)} bytes" if sizes_known else None,
            dataset.access_right]


def _load(identifier):
    try:
        dataset = get_reference(identifier) if identifier.startswith("openaire:") else get_dataset(identifier)
        return {"identifier": identifier, "dataset": dataset, "error": None}
    except ZenodoError as exc:
        return {"identifier": identifier, "dataset": None, "error": str(exc)}


@comparison.get("/compare")
def compare():
    identifiers = request.args.getlist("id")
    error = None
    entries = []
    rows = []
    if identifiers:
        if (not 2 <= len(identifiers) <= MAX_COMPARE
                or any(not valid_reference(value) for value in identifiers)
                or len({value if value.startswith('openaire:') else str(int(value)) for value in identifiers}) != len(identifiers)):
            error = "Escolhe entre 2 e 4 datasets diferentes, com identificadores válidos."
        else:
            with ThreadPoolExecutor(max_workers=MAX_COMPARE) as executor:
                entries = list(executor.map(_load, identifiers))
            for entry in entries:
                if entry["dataset"]:
                    save_dataset(entry["dataset"])
            fields = [_fields(entry["dataset"]) if entry["dataset"] else [None] * 12 for entry in entries]
            labels = ["Repositório", "Resumo da descrição", "Autores", "DOI", "Publicação", "Atualização",
                      "Licença", "Palavras-chave", "Formatos indicados", "Número de ficheiros", "Tamanho total indicado", "Acesso"]
            for index, label in enumerate(labels):
                values = [_display(column[index]) for column in fields]
                rows.append({"label": label, "values": values})
    return render_template("compare.html", entries=entries, rows=rows, error=error,
                           identifiers=identifiers if not error else [], max_compare=MAX_COMPARE), 400 if error else 200
