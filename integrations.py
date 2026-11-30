from flask import Blueprint, redirect, render_template, request, url_for

from filters import read_discovery_filters
from repositories import repository_detail, repository_index
from sources import get_openaire, zenodo_instance
from storage import save_dataset
from zenodo import ZenodoError

integrations = Blueprint("integrations", __name__)


@integrations.get("/openaire")
def index():
    query = request.args.get("q", "").strip()[:300]
    subject = request.args.get("subject", "").strip()[:200]
    query = " ".join(filter(None, (query, subject)))
    page = max(1, request.args.get("page", 1, type=int) or 1)
    filters, errors = read_discovery_filters(request.args)
    return redirect(url_for("index", q=query, page=page, **filters.as_params()))


@integrations.get("/datasets/openaire/<identifier>")
def openaire_detail(identifier):
    try:
        dataset = get_openaire(identifier)
        save_dataset(dataset)
        filters, errors = read_discovery_filters(request.args)
        template = "_detail_content.html" if request.headers.get("X-Requested-With") == "fetch" else "openaire_detail.html"
        return render_template(template, dataset=dataset, query=request.args.get("q", ""), page=request.args.get("page", "1"), filter_params=filters.as_params() if not errors else {}, error=None)
    except ZenodoError as exc:
        return render_template("request_error.html", error=str(exc)), exc.status_code


@integrations.get("/datasets/openaire/<identifier>/inspect")
def openaire_inspect(identifier):
    try:
        dataset = get_openaire(identifier)
        linked = zenodo_instance(dataset)
        if linked:
            filters, errors = read_discovery_filters(request.args)
            context = filters.as_params() if not errors else {}
            if request.args.get("q"):
                context.update(q=request.args["q"], page=request.args.get("page", "1"))
            return redirect(url_for("inspection.inspect_dataset", identifier=linked, **context))
        return render_template("openaire_inspect.html", dataset=dataset)
    except ZenodoError as exc:
        return render_template("request_error.html", error=str(exc)), exc.status_code


@integrations.get("/repositories")
def repositories():
    query = request.args.get("q", "").strip()[:300]
    page = max(1, request.args.get("page", 1, type=int) or 1)
    results, error, version, total = [], None, None, 0
    try:
        entries, version = repository_index()
        matches = [entry for entry in entries if all(term in entry["name"].casefold() for term in query.casefold().split())]
        total = len(matches)
        results = matches[(page - 1) * 20:page * 20]
    except ZenodoError as exc:
        error = str(exc)
    return render_template("repositories.html", query=query, results=results, version=version, total=total, page=page, error=error)


@integrations.get("/repositories/<identifier>")
def repository(identifier):
    try:
        return render_template("repository.html", repository=repository_detail(identifier))
    except ZenodoError as exc:
        return render_template("request_error.html", error=str(exc)), exc.status_code
