"""Pesquisa SQL, integrações e relações introduzidas pelo utilizador."""

import sqlite3
from flask import Blueprint, render_template, request, redirect, url_for, abort, flash

from filters import read_discovery_filters
from storage import cached_dataset, db, owner, require_csrf

catalog = Blueprint("catalog", __name__)
RELATION_TYPES = {"derivedFrom": "Derivado de", "complements": "Complementa", "sameSubject": "Mesmo tema",
                  "alternative": "Alternativa", "trainingTest": "Treino / teste"}


@catalog.get("/catalog")
def index():
    filters, errors = read_discovery_filters(request.args)
    query = request.args.get("q", "").strip()[:300]
    return redirect(url_for("index", q=query, saved_page=max(1, request.args.get("page", 1, type=int) or 1), _anchor="saved-results", **filters.as_params()))


@catalog.route("/relations", methods=["GET", "POST"])
def relations():
    error = None
    status = 200
    if request.method == "POST":
        require_csrf()
        action = request.form.get("action", "save")
        if action == "delete":
            result = db().execute("DELETE FROM relations WHERE id=? AND owner=?", (request.form.get("id"), owner()))
            if result.rowcount != 1:
                abort(404)
            db().commit()
            flash("Relação eliminada.")
            return redirect(url_for("catalog.relations"))
        origin, target = request.form.get("origin", ""), request.form.get("target", "")
        kind = request.form.get("kind", "")
        description = request.form.get("description", "").strip()
        if origin == target or not cached_dataset(origin) or not cached_dataset(target) or kind not in RELATION_TYPES or len(description) > 1000:
            error, status = "Escolhe dois datasets diferentes do catálogo e um tipo de relação válido (descrição até 1000 caracteres).", 400
        else:
            try:
                relation_id = request.form.get("id")
                if relation_id:
                    result = db().execute("UPDATE relations SET origin=?,target=?,kind=?,description=? WHERE id=? AND owner=?",
                                          (origin, target, kind, description, relation_id, owner()))
                    if result.rowcount != 1:
                        abort(404)
                else:
                    db().execute("INSERT INTO relations(owner,origin,target,kind,description) VALUES(?,?,?,?,?)",
                                 (owner(), origin, target, kind, description))
                db().commit()
                flash("Relação guardada.")
                return redirect(url_for("catalog.relations"))
            except sqlite3.IntegrityError:
                db().rollback()
                error, status = "Essa relação já existe.", 400
    rows = db().execute("""SELECT r.*, a.title origin_title,b.title target_title FROM relations r
        JOIN datasets a ON a.reference=r.origin JOIN datasets b ON b.reference=r.target WHERE owner=? ORDER BY r.id DESC""", (owner(),)).fetchall()
    choices = db().execute("SELECT reference,title,source FROM datasets ORDER BY title").fetchall()
    return render_template("relations.html", relations=rows, choices=choices, kinds=RELATION_TYPES, error=error), status


@catalog.get("/catalog/<path:ref>")
def detail(ref):
    dataset = cached_dataset(ref)
    if not dataset:
        abort(404)
    filters, errors = read_discovery_filters(request.args)
    return render_template("catalog_detail.html", dataset=dataset, query=request.args.get("q", ""),
                           page=request.args.get("page", "1"), filter_params=filters.as_params() if not errors else {})
