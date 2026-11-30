"""Smoke test opcional das APIs reais; usa SQLite temporário e não escreve nas fontes."""

import io
import json
import re
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import app
from preparation import build
from storage import db


def main():
    with TemporaryDirectory(prefix="datasets-live-") as directory:
        app.config.update(TESTING=True, DATABASE=str(Path(directory) / "live.sqlite3"))
        client = app.test_client()
        for path in ("/?q=iris&date_from=2020-01-01&date_to=2026-11-30&file_format=csv&language=eng", "/repositories?q=Zenodo", "/repositories/r3d100010468"):
            response = client.get(path)
            assert response.status_code == 200, (path, response.status_code)
            assert not re.search(r'<p\b(?![^>]*\bhidden)[^>]*role="alert"', response.text), (path, "A fonte apresentou um erro")
            print("PASS", path, flush=True)
        response = client.post("/api/datasets/zenodo/1319069/inspect", data={"file": "iris.csv"})
        assert response.status_code == 200, response.text[:300]
        report = response.json
        assert report["summary"]["row_count"] == 150 and report["summary"]["column_count"] == 5
        print("PASS CSV real: 150 linhas e 5 colunas", flush=True)
        client.get("/datasets/zenodo/1319069/inspect?file=iris.csv")
        with client.session_transaction() as session:
            token = session["csrf"]
        response = client.post("/datasets/zenodo/1319069/prepare", data={"file": "iris.csv", "csrf_token": token})
        assert response.status_code == 302, response.text[:300]
        location = response.location
        with app.app_context():
            row = db().execute("SELECT * FROM workspaces").fetchone()
            state = json.loads(row["state"])
            fields, _, _ = build(row["original"], state)
        form = {"csrf_token": token, "action": "annotate", "purpose": "Classificar espécies de íris usando medições das flores.", "task": "classification"}
        for index, field in enumerate(fields):
            prefix = field["id"] + "_"
            form.update({prefix + "name": field["name"], prefix + "type": "string" if index == 4 else "number",
                         prefix + "description": "Espécie" if index == 4 else "Medição da flor", prefix + "role": "target" if index == 4 else "input"})
        response = client.post(location, data=form)
        assert response.status_code == 302, response.text[:300]
        response = client.get(location + "/export")
        assert response.status_code == 200, response.text[:300] if response.mimetype != "application/zip" else ""
        with zipfile.ZipFile(io.BytesIO(response.data)) as archive:
            assert len(json.loads(archive.read("data.json"))) == 150
            assert "original.csv" in archive.namelist()
        print("PASS preparação, anotações, validação Frictionless e exportação do Iris real", flush=True)
        response = client.post("/api/datasets/zenodo/15631696/inspect", data={"file": "event_galaxies_MS250610m.json"})
        assert response.status_code == 200 and response.json["format"] == "json", response.text[:300]
        print("PASS JSON real:", response.json["summary"]["row_count"], "registos", flush=True)


if __name__ == "__main__":
    main()
