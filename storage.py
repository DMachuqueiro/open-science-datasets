"""SQLite local: catálogo partilhado e trabalho privado por sessão do navegador."""

import json
import os
import secrets
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

from flask import current_app, g, session, abort, request

from models import Author, DataFile, Dataset, License, RelatedResource, SearchPage
from filters import dataset_formats


def now():
    return datetime.now(timezone.utc).isoformat()


SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
 reference TEXT PRIMARY KEY, source TEXT NOT NULL, identifier TEXT NOT NULL,
 title TEXT NOT NULL, search_text TEXT NOT NULL, published TEXT,
 license TEXT, formats TEXT NOT NULL, metadata TEXT NOT NULL, saved_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS datasets_source ON datasets(source);
CREATE TABLE IF NOT EXISTS workspaces (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
 original BLOB NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS workspace_owner ON workspaces(owner);
CREATE TABLE IF NOT EXISTS relations (
 id INTEGER PRIMARY KEY, owner TEXT NOT NULL,
 origin TEXT NOT NULL REFERENCES datasets(reference),
 target TEXT NOT NULL REFERENCES datasets(reference),
 kind TEXT NOT NULL, description TEXT NOT NULL,
 UNIQUE(owner, origin, target, kind), CHECK(origin != target)
);
PRAGMA user_version = 1;
"""


def init_app(app):
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    key_path = Path(app.instance_path) / "session.key"
    if not os.environ.get("SECRET_KEY"):
        try:
            with key_path.open("x", encoding="ascii") as handle:
                handle.write(secrets.token_hex(32))
        except FileExistsError:
            pass
    app.secret_key = os.environ.get("SECRET_KEY") or key_path.read_text(encoding="ascii")
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=timedelta(days=365))
    app.config.setdefault("DATABASE", os.environ.get("DATABASE_PATH") or str(Path(app.instance_path) / "catalog.sqlite3"))
    app.extensions["default_database"] = app.config["DATABASE"]
    app.teardown_appcontext(close_db)
    app.jinja_env.globals["csrf_token"] = csrf_token


def db():
    if "db" not in g:
        path = current_app.config["DATABASE"]
        # Isolar os dados de teste do catálogo de utilização.
        if current_app.testing and path == current_app.extensions["default_database"]:
            path = ":memory:"
        g.db = sqlite3.connect(path, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.executescript(SCHEMA)
    return g.db


def close_db(error=None):
    connection = g.pop("db", None)
    if connection:
        connection.close()


def owner():
    session.permanent = True
    if "workspace_owner" not in session:
        session["workspace_owner"] = secrets.token_hex(24)
    return session["workspace_owner"]


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(24)
    return session["csrf"]


def require_csrf():
    submitted = request.form.get("csrf_token", "")
    if not submitted or not secrets.compare_digest(submitted, session.get("csrf", "")):
        abort(400, description="O formulário expirou. Atualiza a página e tenta novamente.")


def reference(dataset):
    return dataset.identifier if dataset.source == "Zenodo" else "openaire:" + dataset.identifier


def restore(payload):
    data = json.loads(payload)
    for key, cls in (("authors", Author), ("files", DataFile), ("related_resources", RelatedResource)):
        if data.get(key) is not None:
            data[key] = [cls(**item) for item in data[key]]
    if data.get("license") is not None:
        data["license"] = License(**data["license"])
    return Dataset(**data)


def save_dataset(dataset):
    if dataset.source not in {"Zenodo", "OpenAIRE"} or not dataset.identifier:
        return
    payload = asdict(dataset)
    searchable = " ".join(filter(None, [dataset.title, dataset.description, dataset.doi,
                         dataset.identifier, *(dataset.keywords or []),
                         *(author.name for author in dataset.authors or [])])).casefold()
    formats = "|".join(sorted(dataset_formats(dataset)))
    license_id = (dataset.license.identifier or "").casefold() if dataset.license else None
    connection = db()
    connection.execute("""INSERT INTO datasets VALUES(?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(reference) DO UPDATE SET title=excluded.title, search_text=excluded.search_text,
        published=excluded.published, license=excluded.license, formats=excluded.formats,
        metadata=excluded.metadata, saved_at=excluded.saved_at""",
        (reference(dataset), dataset.source, dataset.identifier, dataset.title or "Sem título", searchable,
         dataset.publication_date, license_id, formats, json.dumps(payload, ensure_ascii=False), now()))
    connection.commit()


def cached_dataset(ref):
    row = db().execute("SELECT metadata FROM datasets WHERE reference=?", (ref,)).fetchone()
    return restore(row[0]) if row else None


def search_catalog(query, page, filters, source="", subject=""):
    clauses, params = [], []
    for term in (query + " " + subject).casefold().split():
        clauses.append("instr(search_text, ?) > 0")
        params.append(term)
    for column, value, operator in (("source", source, "="), ("license", filters.license, "="),
                                    ("substr(published,1,10)", filters.date_from, ">="), ("substr(published,1,10)", filters.date_to, "<=")):
        if value:
            clauses.append(column + " " + operator + " ?")
            params.append(value)
    if filters.file_format:
        clauses.append("instr('|' || formats || '|', ?) > 0")
        params.append("|" + filters.file_format + "|")
    if filters.language:
        clauses.append("EXISTS (SELECT 1 FROM json_each(datasets.metadata, '$.languages') WHERE value=?)")
        params.append(filters.language)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    total = db().execute("SELECT count(*) FROM datasets" + where, params).fetchone()[0]
    page = min(max(1, page), max(1, (total + 19) // 20))
    rows = db().execute("SELECT metadata FROM datasets" + where + " ORDER BY saved_at DESC, reference LIMIT 20 OFFSET ?",
                        [*params, (page - 1) * 20]).fetchall()
    return SearchPage([restore(row[0]) for row in rows], page, total, True,
                      page - 1 if page > 1 else None, page + 1 if page * 20 < total else None)
