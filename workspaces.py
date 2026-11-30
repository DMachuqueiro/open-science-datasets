"""Rotas de preparação de ficheiros remotos e persistência de sessões de trabalho."""

import io
import json
import secrets
from dataclasses import asdict

from flask import Blueprint, abort, redirect, render_template, request, send_file, url_for, flash

from file_access import download_file, public_file
from inspection import _source
from json_profiling import _display
from preparation import ROLES, TASKS, TYPES, build, change, export_package
from profiling import CsvOptions, InspectionError
from storage import db, now, owner, require_csrf, save_dataset
from zenodo import ZenodoError, get_dataset

workspaces = Blueprint("workspaces", __name__)


@workspaces.after_request
def no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


def _workspace(identifier):
    row = db().execute("SELECT * FROM workspaces WHERE id=? AND owner=?", (identifier, owner())).fetchone()
    if not row:
        abort(404)
    return row, json.loads(row["state"])


@workspaces.get("/workspaces")
def index():
    rows = db().execute("SELECT id,title,created_at FROM workspaces WHERE owner=? ORDER BY created_at DESC", (owner(),)).fetchall()
    return render_template("workspaces.html", workspaces=rows)


@workspaces.post("/datasets/zenodo/<identifier>/prepare")
def create(identifier):
    require_csrf()
    try:
        if db().execute("SELECT count(*) FROM workspaces WHERE owner=?", (owner(),)).fetchone()[0] >= 30:
            raise InspectionError("Podes guardar até 30 preparações. Elimina uma antes de continuar.", 400)
        dataset = get_dataset(identifier)
        file = public_file(dataset, request.form.get("file", ""))
        options = CsvOptions.from_form(request.form) if file.analysis_format == "csv" else CsvOptions()
        data = download_file(file)
        state = {"filename": file.name, "format": file.analysis_format, "options": asdict(options),
                 "source": _source(dataset, file), "operations": [], "history": [], "annotations": {},
                 "purpose": "", "task": "exploration"}
        build(data, state)
        save_dataset(dataset)
        workspace_id = secrets.token_hex(16)
        db().execute("INSERT INTO workspaces VALUES(?,?,?,?,?,?)",
                     (workspace_id, owner(), dataset.title or file.name, data, json.dumps(state), now()))
        db().commit()
        flash("Preparação criada. Podes selecionar colunas, tratar os dados e guardar as anotações.")
        return redirect(url_for("workspaces.edit", identifier=workspace_id))
    except (InspectionError, ZenodoError) as exc:
        return render_template("request_error.html", error=str(exc)), exc.status_code


@workspaces.route("/workspaces/<identifier>", methods=["GET", "POST"])
def edit(identifier):
    workspace, state = _workspace(identifier)
    fields, rows, report = build(workspace["original"], state)
    error, status = None, 200
    if request.method == "POST":
        require_csrf()
        if request.form.get("action") == "delete":
            db().execute("DELETE FROM workspaces WHERE id=? AND owner=?", (identifier, owner()))
            db().commit()
            flash("Preparação eliminada.")
            return redirect(url_for("workspaces.index"))
        try:
            submitted_revision = request.form.get("revision")
            if submitted_revision is not None and submitted_revision != str(state.get("revision", 0)):
                raise InspectionError("Esta preparação foi alterada noutro separador. A versão atual está abaixo; revê os dados e repete a alteração.", 409)
            updated = change(state, request.form, fields)
            new_fields, new_rows, _ = build(workspace["original"], updated)
            updated["history"][-1].update(rowsBefore=len(rows), rowsAfter=len(new_rows), fieldsAfter=len(new_fields))
            result = db().execute("UPDATE workspaces SET state=? WHERE id=? AND owner=? AND state=?",
                                  (json.dumps(updated), identifier, owner(), workspace["state"]))
            if result.rowcount != 1:
                db().rollback()
                raise InspectionError("A preparação foi alterada durante o pedido. Atualiza a página antes de continuar.", 409)
            db().commit()
            flash("Alterações guardadas. A pré-visualização e o histórico foram atualizados.")
            return redirect(url_for("workspaces.edit", identifier=identifier))
        except InspectionError as exc:
            error, status = str(exc), exc.status_code
    missing = sum(value is None for row in rows for value in row.values())
    preview = [["—" if row[field["id"]] is None else _display(row[field["id"]]) for field in fields] for row in rows[:10]]
    return render_template("prepare.html", workspace=workspace, state=state, fields=fields, preview=preview,
                           row_count=len(rows), missing=missing, original_count=report["summary"]["row_count"],
                           types=TYPES, roles=ROLES, tasks=TASKS, error=error), status


@workspaces.get("/workspaces/<identifier>/export")
def export(identifier):
    workspace, state = _workspace(identifier)
    try:
        package = export_package(workspace["original"], state)
    except InspectionError as exc:
        return render_template("request_error.html", error=str(exc)), exc.status_code
    return send_file(io.BytesIO(package), mimetype="application/zip", as_attachment=True,
                     download_name="dataset-preparado.zip", max_age=0)
