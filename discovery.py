"""Pesquisa conjunta, com paginação por fonte e falhas independentes."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

from models import SearchPage
from sources import search_openaire, zenodo_instance
from storage import reference
from zenodo import ZenodoError, search_datasets


@dataclass
class DiscoveryPage(SearchPage):
    sources: list = field(default_factory=list)
    records: list = field(default_factory=list)
    also_found: dict = field(default_factory=dict)

    @property
    def has_failures(self):
        return any(source["error"] for source in self.sources)


def identity_keys(dataset):
    keys = {("record", dataset.source, dataset.identifier)} if dataset.identifier else set()
    doi = (dataset.doi or "").strip()
    if not doi and dataset.doi_url:
        parts = urlsplit(dataset.doi_url)
        if parts.hostname in {"doi.org", "dx.doi.org"}:
            doi = unquote(parts.path.lstrip("/"))
    if doi:
        for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "doi:"):
            if doi.lower().startswith(prefix):
                doi = doi[len(prefix):]
                break
        doi = doi.strip().casefold()
        if doi.startswith("10.") and "/" in doi and not any(char.isspace() for char in doi):
            keys.add(("doi", doi))
    linked = zenodo_instance(dataset) if dataset.source == "OpenAIRE" else dataset.identifier if dataset.source == "Zenodo" else None
    if linked:
        keys.add(("zenodo", str(linked).lstrip("0") or "0"))
    return keys


def search_all(query, page, filters):
    result = DiscoveryPage(page=page, previous_page=page - 1 if page > 1 else None)
    if not query:
        return result
    with ThreadPoolExecutor(max_workers=2) as executor:
        jobs = [executor.submit(search_datasets, query, page, filters),
                executor.submit(search_openaire, query, page, "", filters)]
        pages = []
        for source, job in zip(("Zenodo", "OpenAIRE"), jobs):
            try:
                found = job.result()
                pages.append(found.results)
                result.records.extend(found.results)
                result.sources.append({"name": source, "total": found.total, "exact": found.total_is_exact, "error": None,
                                       "local_format": bool(filters.file_format and source == "OpenAIRE")})
                if found.next_page:
                    result.next_page = page + 1
            except ZenodoError as exc:
                pages.append([])
                result.sources.append({"name": source, "total": None, "exact": False, "error": str(exc)})
    # Preferir o registo Zenodo quando ambas as fontes identificam o mesmo recurso.
    seen, primary_source, unique = {}, {}, [[], []]
    for index, records in enumerate(pages):
        for dataset in records:
            keys = identity_keys(dataset)
            existing = next((seen[key] for key in keys if key in seen), None)
            if existing is None:
                unique[index].append(dataset)
                existing = reference(dataset) if dataset.identifier else f"unknown:{index}:{len(unique[index])}"
                primary_source[existing] = dataset.source
            elif dataset.source != primary_source[existing] and dataset.source not in result.also_found.setdefault(existing, []):
                result.also_found[existing].append(dataset.source)
            for key in keys:
                seen[key] = existing
    for index in range(max(map(len, unique), default=0)):
        for records in unique:
            if index < len(records):
                result.results.append(records[index])
    return result
