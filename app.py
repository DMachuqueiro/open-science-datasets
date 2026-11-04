from flask import Flask, render_template, request

from filters import read_filters
from models import SearchPage
from zenodo import ZenodoError, get_dataset, search_datasets

app = Flask(__name__)


def _page_number(value):
    try:
        page = int(value)
        return page if page > 0 else 1
    except (TypeError, ValueError):
        return 1


@app.get("/")
def index():
    query = request.args.get("q", "").strip()
    page = _page_number(request.args.get("page", "1"))
    filters, filter_errors = read_filters(request.args)
    search = SearchPage(page=page)
    error = None
    if query and not filter_errors:
        try:
            search = search_datasets(query, page, filters)
        except ZenodoError as exc:
            error = str(exc)
    return render_template(
        "index.html", query=query, search=search, error=error,
        filters=filters, filter_errors=filter_errors, filter_params=filters.as_params(),
    ), 400 if filter_errors else 200


@app.get("/datasets/zenodo/<identifier>")
def dataset_detail(identifier):
    query = request.args.get("q", "").strip()
    page = _page_number(request.args.get("page", "1"))
    filters, filter_errors = read_filters(request.args)
    dataset = None
    error = None
    status = 200
    try:
        dataset = get_dataset(identifier)
    except ZenodoError as exc:
        error = str(exc)
        status = exc.status_code
    template = "_detail_content.html" if request.headers.get("X-Requested-With") == "fetch" else "detail.html"
    return render_template(
        template, dataset=dataset, error=error, query=query, page=page,
        filter_params=filters.as_params() if not filter_errors else {},
    ), status


if __name__ == "__main__":
    app.run()
