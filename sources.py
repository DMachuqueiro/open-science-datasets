"""Adaptador OpenAIRE Graph v3 e referências comuns às duas fontes."""

import os
import re
from urllib.parse import quote, urlsplit

import requests
from flask import url_for

from metadata import as_dict, plain_text, record_identifier, safe_url, text
from models import Author, Dataset, License, RelatedResource, SearchPage
from filters import LANGUAGES, dataset_formats, language_code
from zenodo import ZenodoError, ZenodoNotFound, ZenodoTimeout, get_dataset as zenodo_dataset

API = "https://api.openaire.eu/graph/v3/research-products"
OA_ID = re.compile(r"[A-Za-z0-9_.:-]{1,200}\Z")


def _items(value):
    return value if isinstance(value, list) else []


def valid_reference(value):
    return bool(isinstance(value, str) and (OA_ID.fullmatch(value[9:]) if value.startswith("openaire:") else record_identifier(value)))


def get_reference(value):
    if not valid_reference(value):
        raise ZenodoError("O identificador do dataset é inválido.")
    return get_openaire(value[9:]) if value.startswith("openaire:") else zenodo_dataset(value)


def local_url(dataset, **params):
    endpoint = "dataset_detail" if dataset.source == "Zenodo" else "integrations.openaire_detail"
    return url_for(endpoint, identifier=dataset.identifier, **params)


def _request(path="", params=None):
    headers = {"Accept": "application/json"}
    token = os.environ.get("OPENAIRE_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        response = requests.get(API + path, params=params, headers=headers, timeout=(5, 15))
        if response.status_code == 404:
            raise ZenodoNotFound("Dataset não encontrado no OpenAIRE.")
        if response.status_code in {401, 403}:
            raise ZenodoError("O OpenAIRE recusou o acesso. Configura OPENAIRE_TOKEN no servidor se a fonte o exigir.")
        if response.status_code == 429:
            raise ZenodoError("O OpenAIRE atingiu o limite de pedidos. Tenta novamente mais tarde.")
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError
        return payload
    except requests.Timeout as exc:
        raise ZenodoTimeout("O OpenAIRE demorou demasiado a responder.") from exc
    except (requests.RequestException, ValueError) as exc:
        raise ZenodoError("Não foi possível consultar o OpenAIRE. Tenta novamente mais tarde.") from exc


def normalize_openaire(record):
    identifier = text(record.get("id"))
    if not identifier or not OA_ID.fullmatch(identifier) or record.get("type") != "dataset":
        return None
    pids = _items(record.get("pids"))
    doi = next((text(pid.get("value")) for pid in pids if isinstance(pid, dict) and pid.get("scheme") == "doi"), None)
    instances = [item for item in _items(record.get("instances")) if isinstance(item, dict)]
    links = list(dict.fromkeys(url for item in instances for value in _items(item.get("urls")) if (url := safe_url(value))))
    license_names = list(dict.fromkeys(item["license"] for item in instances if isinstance(item.get("license"), str) and item["license"]))
    license_info = License(identifier=license_names[0], name=license_names[0]) if len(license_names) == 1 else None
    subjects = [text(as_dict(item.get("subject")).get("value")) for item in _items(record.get("subjects")) if isinstance(item, dict)]
    authors = None
    if isinstance(record.get("authors"), list):
        authors = []
        for item in record["authors"]:
            if not isinstance(item, dict):
                continue
            name = text(item.get("fullName")) or " ".join(filter(None, [text(item.get("name")), text(item.get("surname"))]))
            pid_list = item.get("pid") if isinstance(item.get("pid"), list) else []
            orcid = next((text(pid.get("value")) for pid in pid_list if isinstance(pid, dict) and str(pid.get("scheme", "")).lower() == "orcid"), None)
            authors.append(Author(name=name or None, orcid=orcid, url=safe_url(orcid) or safe_url("https://orcid.org/" + orcid) if orcid else None))
    descriptions = record.get("descriptions")
    description = "\n".join(filter(None, (plain_text(value) for value in descriptions))) if isinstance(descriptions, list) else None
    return Dataset(source="OpenAIRE", identifier=identifier, title=plain_text(record.get("mainTitle")),
                   description=description,
                   url="https://explore.openaire.eu/search/dataset?pid=" + quote(doi or identifier, safe=""),
                   authors=authors,
                   doi=doi, doi_url=safe_url("https://doi.org/" + quote(doi, safe="/")) if doi else None,
                   publication_date=text(record.get("publicationDate")), updated=text(record.get("lastUpdateTimeStamp")),
                   keywords=[value for value in subjects if value] if record.get("subjects") is not None else None,
                   license=license_info, access_right=text(as_dict(record.get("bestAccessRight")).get("label")),
                   access_conditions="Licenças diferentes nas várias instâncias: " + ", ".join(license_names) if len(license_names) > 1 else None,
                   embargo_date=text(record.get("embargoEndDate")), files=None,
                   formats=[value.strip() for value in record["formats"] if isinstance(value, str)] if isinstance(record.get("formats"), list) else None,
                   languages=[language_code(record["language"]["code"])] if isinstance(record.get("language"), dict) and isinstance(record["language"].get("code"), str) else None,
                   related_resources=[RelatedResource(identifier=url, relation="Instância do dataset", url=url) for url in links])


def search_openaire(query, page=1, subject="", filters=None):
    params = {"search": query, "type": "dataset", "page": page, "pageSize": 20}
    if subject:
        params["subjects"] = subject
    if filters and filters.date_from:
        params["fromPublicationDate"] = filters.date_from
    if filters and filters.date_to:
        params["toPublicationDate"] = filters.date_to
    if filters and filters.language:
        params["language"] = LANGUAGES[filters.language][1]
    payload = _request(params=params)
    if not isinstance(payload.get("results"), list):
        raise ZenodoError("O OpenAIRE devolveu uma resposta de pesquisa inválida.")
    records = [normalize_openaire(item) for item in payload["results"] if isinstance(item, dict)]
    records = [item for item in records if item]
    if filters and filters.file_format:
        records = [item for item in records if filters.file_format in dataset_formats(item)]
    total = as_dict(payload.get("header")).get("numFound")
    total = total if isinstance(total, int) and not isinstance(total, bool) and total >= 0 else None
    return SearchPage(records, page, total, total is not None,
                      page - 1 if page > 1 else None, page + 1 if total is not None and page * 20 < total else None)


def get_openaire(identifier):
    if not OA_ID.fullmatch(identifier):
        raise ZenodoError("Identificador OpenAIRE inválido.")
    result = normalize_openaire(_request("/" + quote(identifier, safe="")))
    if not result:
        raise ZenodoError("O registo OpenAIRE não é um dataset válido.")
    return result


def zenodo_instance(dataset):
    """Segue apenas ligações publicadas pelo Graph, sem inferir IDs a partir de DOI."""
    for related in dataset.related_resources or []:
        if not related.url:
            continue
        parts = urlsplit(related.url)
        match = re.fullmatch(r"/records?/(\d+)/?", parts.path)
        if parts.scheme == "https" and parts.hostname == "zenodo.org" and match:
            return match.group(1)
    return None
