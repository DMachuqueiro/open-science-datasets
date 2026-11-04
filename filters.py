"""Filtros validados e correspondência com a pesquisa pública do Zenodo."""

import re
from dataclasses import dataclass
from datetime import date


@dataclass
class SearchFilters:
    date_from: str = ""
    date_to: str = ""
    license: str = ""
    file_format: str = ""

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
        if not clauses:
            return query
        # Agrupar a pesquisa mantém os filtros obrigatórios também com OR.
        return " AND ".join([f"({query})", *clauses])


def read_filters(args):
    filters = SearchFilters(**{
        key: args.get(key, "").strip()
        for key in ("date_from", "date_to", "license", "file_format")
    })
    filters.license = filters.license.lower()
    filters.file_format = filters.file_format.lower()
    if (filters.file_format.startswith(".")
            and re.fullmatch(r"[a-z0-9][a-z0-9.+_-]{0,39}", filters.file_format[1:])):
        filters.file_format = filters.file_format[1:]
    errors = {}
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
