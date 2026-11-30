"""Leitura limitada de ficheiros públicos indicados num registo Zenodo."""

from time import monotonic
from urllib.parse import urljoin, urlsplit
import re

import requests

from metadata import safe_url
from profiling import InspectionError, MAX_FILE_BYTES

DOWNLOAD_TIMEOUT = (5, 10)
DOWNLOAD_DEADLINE = 20
MAX_REDIRECTS = 3


def public_file(dataset, filename):
    if dataset.access_right in {"closed", "restricted", "embargoed"}:
        raise InspectionError("A fonte indica restrições de acesso. A análise só lê ficheiros públicos.", 403)
    matches = [item for item in dataset.files or [] if item.name == filename]
    if len(matches) != 1:
        raise InspectionError("Escolhe um ficheiro disponibilizado neste registo.", 404)
    file = matches[0]
    if file.analysis_format is None:
        raise InspectionError("Formato não suportado. A análise interna suporta apenas CSV e JSON.", 415)
    if file.size is not None and file.size > MAX_FILE_BYTES:
        raise InspectionError("O ficheiro indicado pela fonte excede o limite de 5 MiB para análise.", 413)
    if not file.url:
        raise InspectionError("A fonte não disponibiliza uma ligação pública para este ficheiro.", 422)
    return file


def _file_url(value):
    value = safe_url(value)
    if value:
        parsed = urlsplit(value)
        if (parsed.scheme == "https" and parsed.hostname == "zenodo.org"
                and parsed.port in (None, 443) and not parsed.fragment
                and re.match(r"^/(?:api/records/[0-9]+/files/|records/[0-9]+/files/|api/files/[a-zA-Z0-9-]+/).+", parsed.path)):
            return value
    raise InspectionError("A ligação do ficheiro não é um destino de download suportado do Zenodo.", 422)


def download_file(file):
    url = _file_url(file.url)
    started = monotonic()

    def check_time():
        if monotonic() - started > DOWNLOAD_DEADLINE:
            raise InspectionError("A leitura do ficheiro demorou demasiado tempo. Tenta novamente.", 504)

    try:
        for redirect in range(MAX_REDIRECTS + 1):
            check_time()
            response = requests.get(
                url, stream=True, allow_redirects=False, timeout=DOWNLOAD_TIMEOUT,
                # O endpoint /content rejeita Accept restrito a text/csv (HTTP 406).
                headers={"Accept": "*/*"},
            )
            try:
                check_time()
                if response.status_code in {301, 302, 303, 307, 308}:
                    if redirect == MAX_REDIRECTS or not response.headers.get("Location"):
                        raise InspectionError("O download excedeu os redirecionamentos suportados.", 502)
                    url = _file_url(urljoin(url, response.headers["Location"]))
                    continue
                if response.status_code in {401, 403}:
                    raise InspectionError("O Zenodo não permite o acesso público a este ficheiro.", 403)
                if response.status_code == 404:
                    raise InspectionError("O ficheiro já não está disponível no Zenodo.", 404)
                if response.status_code == 429:
                    raise InspectionError("O Zenodo limitou temporariamente os pedidos. Aguarda e tenta novamente.", 429)
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
                if (content_type in {"text/html", "application/pdf", "application/zip"}
                        or (file.analysis_format == "csv" and content_type == "application/json")):
                    raise InspectionError("O servidor não devolveu o ficheiro CSV ou JSON esperado.")
                try:
                    content_length = int(response.headers.get("Content-Length", ""))
                except (TypeError, ValueError):
                    content_length = None
                if content_length is not None and content_length > MAX_FILE_BYTES:
                    raise InspectionError("O ficheiro excede o limite de 5 MiB para análise.", 413)
                data = bytearray()
                for chunk in response.iter_content(chunk_size=16_384):
                    check_time()
                    if len(data) + len(chunk) > MAX_FILE_BYTES:
                        raise InspectionError("O ficheiro excede o limite de 5 MiB para análise.", 413)
                    data.extend(chunk)
                check_time()
                return bytes(data)
            finally:
                response.close()
    except requests.Timeout as exc:
        raise InspectionError("O Zenodo demorou demasiado tempo a enviar o ficheiro. Tenta novamente.", 504) from exc
    except requests.RequestException as exc:
        raise InspectionError("Não foi possível obter o ficheiro do Zenodo. Tenta novamente mais tarde.", 502) from exc
