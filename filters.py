"""Filtros validados e correspondência com a pesquisa pública do Zenodo."""

import re
from dataclasses import dataclass
from datetime import date

# Código ISO 639-3, designação na interface e valor esperado pelo OpenAIRE.
LANGUAGES = {
    "por": ("Português", "Portuguese"), "eng": ("Inglês", "English"),
    "spa": ("Espanhol", "Spanish"), "fra": ("Francês", "French"),
    "deu": ("Alemão", "German"), "ita": ("Italiano", "Italian"),
    "nld": ("Neerlandês", "Dutch"), "rus": ("Russo", "Russian"),
    "zho": ("Chinês", "Chinese"), "jpn": ("Japonês", "Japanese"), "ara": ("Árabe", "Arabic"),
}
LANGUAGE_ALIASES = dict(zip(("pt", "en", "es", "fr", "de", "it", "nl", "ru", "zh", "ja", "ar"), LANGUAGES))
LANGUAGE_ALIASES.update({"fre": "fra", "ger": "deu", "dut": "nld", "chi": "zho"})
MIME_EXTENSIONS = {"text/csv": "csv", "application/csv": "csv", "application/json": "json", "text/json": "json",
                   "text/tab-separated-values": "tsv", "text/plain": "txt", "application/pdf": "pdf",
                   "application/zip": "zip", "application/gzip": "gz", "application/xml": "xml", "text/xml": "xml",
                   "application/vnd.apache.parquet": "parquet", "application/x-parquet": "parquet",
                   "application/vnd.ms-excel": "xls", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx"}


def language_code(value):
    value = value.strip().lower() if isinstance(value, str) else ""
    return LANGUAGE_ALIASES.get(value, value)


def dataset_formats(dataset):
    result = set()
    reported = [*(dataset.formats or []), *(file.format for file in dataset.files or [] if file.format)]
    for value in reported:
        value = value.lower().split(";", 1)[0].strip().lstrip(".")
        result.add(MIME_EXTENSIONS.get(value, value))
    for file in dataset.files or []:
        if file.name and "." in file.name:
            result.add(file.name.rsplit(".", 1)[-1].lower())
    return result


@dataclass
class SearchFilters:
    date_from: str = ""
    date_to: str = ""
    license: str = ""
    file_format: str = ""
    language: str = ""

    def as_params(self):
        return {key: value for key, value in vars(self).items() if value}

    def apply(self, query):
        clauses = []
        if self.date_from or self.date_to:
            clauses.append(
                f"publication_date:[{self.date_from or '*'} TO {self.date_to or '*'}]"
            )
        if self.license:
            clauses.append(f'license.identifier:"{self.license}"')
        if self.file_format:
            clauses.append(f'filetype:"{self.file_format}"')
        if self.language:
            clauses.append(f'language:"{self.language}"')
        if not clauses:
            return query
        # Agrupar a pesquisa mantém os filtros obrigatórios também com OR.
        return " AND ".join([f"({query})", *clauses])


def read_filters(args):
    filters = SearchFilters(**{
        key: args.get(key, "").strip()
        for key in ("date_from", "date_to", "license", "file_format", "language")
    })
    filters.license = filters.license.lower()
    filters.file_format = filters.file_format.lower()
    filters.language = language_code(filters.language)
    if (filters.file_format.startswith(".")
            and re.fullmatch(r"[a-z0-9][a-z0-9.+_-]{0,39}", filters.file_format[1:])):
        filters.file_format = filters.file_format[1:]
    errors = {}
    if filters.language and filters.language not in LANGUAGES:
        errors["language"] = "Escolhe uma das línguas disponíveis."
    for key in ("date_from", "date_to"):
        value = getattr(filters, key)
        if not value:
            continue
        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                raise ValueError
            date.fromisoformat(value)
        except ValueError:
            errors[key] = "Introduz uma data válida no formato AAAA-MM-DD."
    if (filters.date_from and filters.date_to and not errors
            and filters.date_from > filters.date_to):
        errors["date_to"] = "A data final deve ser igual ou posterior à data inicial."
    for key, limit, label in (("license", 100, "licença"), ("file_format", 40, "extensão")):
        value = getattr(filters, key)
        if value and not re.fullmatch(r"[a-z0-9][a-z0-9.+_-]{0," + str(limit - 1) + r"}", value):
            errors[key] = (
                f"O identificador de {label} deve ter até {limit} caracteres: "
                "letras, números, pontos, hífenes, sinais + ou _."
            )
    return filters, errors


def read_discovery_filters(args):
    """Filtros da pesquisa conjunta; o formato OpenAIRE é verificado nos metadados."""
    return read_filters({key: args.get(key, "") for key in ("date_from", "date_to", "file_format", "language")})
