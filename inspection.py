"""Análise interna dos ficheiros CSV e JSON de um dataset Zenodo."""

from dataclasses import asdict

from flask import Blueprint, jsonify, render_template, request

from file_access import download_file, public_file
from filters import read_filters
from json_profiling import profile_json
from profiling import CsvOptions, InspectionError, MAX_FILE_BYTES, MAX_ROWS, MAX_COLUMNS, profile_csv
from zenodo import ZenodoError, get_dataset
from storage import save_dataset

inspection = Blueprint("inspection", __name__)


@inspection.after_request
def private_analysis(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@inspection.app_context_processor
def inspection_context():
    return {"inspection_limits": {"bytes": MAX_FILE_BYTES, "rows": MAX_ROWS, "columns": MAX_COLUMNS}}


def _source(dataset, file):
    return {
        "kind": "zenodo", "repository": dataset.source, "record_id": dataset.identifier,
        "title": dataset.title, "doi": dataset.doi, "record_url": dataset.url,
        "license": asdict(dataset.license) if dataset.license else None, "file_url": file.url,
    }


def _remote_profile(dataset, filename, options):
    file = public_file(dataset, filename)
    if file.analysis_format == "json":
        return profile_json(download_file(file), file.name, _source(dataset, file))
    return profile_csv(download_file(file), file.name, options, _source(dataset, file))


def _options(dataset, values):
    filename = values.get("file", "")
    file = next((file for file in dataset.files or [] if file.name == filename), None)
    return CsvOptions.from_form(values) if file and file.analysis_format == "csv" else CsvOptions()


def _render(dataset=None, error=None, profile=None, status=200, options=None):
    filters, filter_errors = read_filters(request.args)
    filename = request.form.get("file", request.args.get("file", ""))
    selected = next((file for file in dataset.files or [] if file.name == filename), None) if dataset else None
    return render_template(
        "inspect.html", dataset=dataset, error=error, profile=profile,
        options=options or CsvOptions(), selected_file=filename,
        selected_kind=selected.analysis_format if selected else None,
        unsupported=selected is not None and selected.analysis_format is None,
        query=request.args.get("q", "").strip(), page=request.args.get("page", "1"),
        filter_params=filters.as_params() if not filter_errors else {},
    ), status


@inspection.route("/datasets/zenodo/<identifier>/inspect", methods=["GET", "POST"])
def inspect_dataset(identifier):
    dataset = None
    options = None
    try:
        dataset = get_dataset(identifier)
        save_dataset(dataset)
        if request.method == "GET":
            return _render(dataset=dataset, options=_options(dataset, request.args))
        options = _options(dataset, request.form)
        profile = _remote_profile(dataset, request.form.get("file", ""), options)
        return _render(dataset=dataset, profile=profile, options=options)
    except (InspectionError, ZenodoError) as exc:
        return _render(dataset=dataset, error=str(exc), status=exc.status_code, options=options)


@inspection.post("/api/datasets/zenodo/<identifier>/inspect")
def inspect_dataset_api(identifier):
    try:
        dataset = get_dataset(identifier)
        save_dataset(dataset)
        options = _options(dataset, request.form)
        return jsonify(_remote_profile(dataset, request.form.get("file", ""), options))
    except (InspectionError, ZenodoError) as exc:
        return jsonify({"error": str(exc)}), exc.status_code
