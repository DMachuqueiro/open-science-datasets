"""re3data: índice XML e descrição 4.0; fallback explícito para índice v1."""

import threading
import time
import xml.etree.ElementTree as ET
import re

import requests
from metadata import safe_url
from zenodo import ZenodoError

BASE = "https://www.re3data.org/api/"
_cache = None
_lock = threading.Lock()


def _xml(path):
    try:
        with requests.get(BASE + path, timeout=(5, 12), stream=True) as response:
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_content(16384):
                data.extend(chunk)
                if len(data) > 5 * 1024 * 1024:
                    raise ValueError("XML demasiado grande")
        if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
            raise ValueError("Declaração XML não suportada")
        return ET.fromstring(data)
    except (requests.RequestException, ValueError, ET.ParseError) as exc:
        raise ZenodoError("Não foi possível consultar o re3data. Tenta novamente mais tarde.") from exc


def repository_index():
    global _cache
    with _lock:
        if _cache and time.monotonic() - _cache[0] < 900:
            return _cache[1], _cache[2]
        version = "v40"
        try:
            root = _xml("v40/repositories")
        except ZenodoError:
            root, version = _xml("v1/repositories"), "v1"
        result = []
        for item in root:
            values = {element.tag.rsplit("}", 1)[-1]: element.text for element in item}
            identifier = values.get("id") or ""
            if re.fullmatch(r"r3d[0-9]{1,20}", identifier):
                result.append({"id": identifier, "name": values.get("name") or identifier, "doi": safe_url(values.get("doi"))})
        if not result:
            raise ZenodoError("O índice do re3data está vazio ou tem um formato inesperado.")
        _cache = time.monotonic(), result, version
        return result, version


def repository_detail(identifier):
    if not re.fullmatch(r"r3d[0-9]{1,20}", identifier):
        raise ZenodoError("Identificador re3data inválido.")
    root = _xml("v40/repository/" + identifier)
    values = {}
    for element in root.iter():
        name = element.tag.rsplit("}", 1)[-1]
        value = (element.text or "").strip()
        if value:
            values.setdefault(name, []).append(value)
    return {"id": identifier, "name": values.get("repositoryName", [identifier])[0],
            "url": safe_url(values.get("repositoryUrl", [None])[0]),
            "description": "\n".join(values.get("description", [])), "subjects": values.get("subjectName", []),
            "apis": [value for value in values.get("apiUrl", []) if safe_url(value)],
            "languages": values.get("repositoryLanguage", []), "types": values.get("contentTypeName", [])}
