import sqlite3

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

from comparison import comparison
from filters import LANGUAGES, read_filters, read_discovery_filters
from discovery import DiscoveryPage, search_all
from inspection import inspection
from zenodo import ZenodoError, get_dataset
from catalog import catalog
from integrations import integrations
from workspaces import workspaces
from storage import init_app, reference, save_dataset, search_catalog
from sources import local_url

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
init_app(app)
app.register_blueprint(comparison)
app.register_blueprint(inspection)
app.register_blueprint(catalog)
app.register_blueprint(integrations)
app.register_blueprint(workspaces)
app.jinja_env.globals.update(dataset_local_url=local_url, dataset_reference=reference)
app.jinja_env.globals["language_options"] = LANGUAGES


@app.errorhandler(sqlite3.Error)
def database_error(error):
    app.logger.error("Falha de acesso ao catálogo SQLite: %s", type(error).__name__)
    message = "A base de dados está indisponível. Verifica o caminho e as permissões de escrita no servidor e tenta novamente."
    if request.path.startswith("/api/"):
        return jsonify({"error": message}), 503
    return render_template("request_error.html", error=message), 503


@app.errorhandler(400)
@app.errorhandler(404)
def request_error(error):
    return render_template("request_error.html", error=error.description), error.code


@app.errorhandler(RequestEntityTooLarge)
def request_too_large(error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "O pedido excede o limite de 64 KiB. Reduz os campos do formulário."}), 413
    return render_template("request_error.html", error="O pedido excede o limite de 64 KiB. Reduz os campos do formulário."), 413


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
    filters, filter_errors = read_discovery_filters(request.args)
    search = DiscoveryPage(page=page)
    saved = None
    if query and not filter_errors:
        search = search_all(query, page, filters)
        for dataset in search.records:
            save_dataset(dataset)
        saved_page = max(1, request.args.get("saved_page", 1, type=int) or 1)
        saved = search_catalog(query, saved_page, filters)
    return render_template(
        "index.html", query=query, search=search, saved=saved,
        filters=filters, filter_errors=filter_errors, filter_params=filters.as_params(),
    ), 400 if filter_errors else 200


@app.get("/collection")
def collection():
    return render_template("collection.html")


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
        save_dataset(dataset)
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
