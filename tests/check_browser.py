"""Testes de interface em Edge/Chrome headless.

Executar na raiz: .venv/Scripts/python.exe tests/check_browser.py
Usa apenas dados simulados e um perfil de navegador temporário e isolado.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from werkzeug.serving import make_server
from browser_protocol import CDP

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import app
from flask import Response, request
from models import SearchPage
from metadata import normalize_zenodo_record
from profiling import CsvOptions, profile_csv
from sources import normalize_openaire


def find_browser():
    for root in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES"), os.environ.get("LOCALAPPDATA")):
        if root:
            for suffix in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
                path = Path(root) / suffix
                if path.is_file():
                    return str(path)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", default=find_browser(), help="Caminho do Edge/Chrome")
    parser.add_argument("--case", action="append", help="Executar apenas um cenário (repetível)")
    args = parser.parse_args()
    if not args.browser:
        parser.error("Indica o executável do Edge/Chrome com --browser.")

    records = [normalize_zenodo_record({
        "id": identifier,
        "metadata": {"title": title, "description": "<p>Descrição do dataset.</p>", "doi": f"10.5281/zenodo.{identifier}", "language": "eng"},
        "files": [{"key": name, "size": 40, "links": {"self": f"https://zenodo.org/api/records/{identifier}/files/{name}/content"}} for name in ("data.csv", "data.json", "archive.zip")],
    }) for identifier, title in ((123, '<img src=x onerror="window.injected=true"> Clima'), (456, "Oceanos"))]
    openaire_record = normalize_openaire({"id": "doi_________::browser123", "type": "dataset", "mainTitle": "Clima OpenAIRE",
                                         "descriptions": ["Dataset agregado multi federated"], "formats": ["text/csv"], "language":{"code":"eng","label":"English"}})

    @app.get("/_test/scenario.js")
    def scenario():
        return Response(Path(__file__).with_name("browser_selection.js").read_text(encoding="utf-8"), mimetype="text/javascript")

    @app.get("/_test/profile")
    def profile_page():
        from flask import render_template
        return render_template("inspect.html", profile=profile_csv(b"id,value\n001,1\n002,\n002,\n", "sample.csv", source={"kind":"zenodo","record_id":"123","license":None}),
                               dataset=records[0], unsupported=False, selected_kind="csv", error=None, options=CsvOptions(),
                               selected_file="data.csv", query="", page=1, filter_params={})

    @app.after_request
    def inject_scenario(response):
        if response.mimetype == "text/html" and request.headers.get("X-Requested-With") != "fetch":
            response.set_data(response.get_data(as_text=True).replace(
                "</head>", '<script src="/_test/scenario.js" defer></script></head>',
            ))
        return response

    def search(query, page, filters):
        return SearchPage(results=records, page=page, total=60, total_is_exact=True,
                          previous_page=page - 1 if page > 1 else None, next_page=page + 1)

    def other_search(query, page=1, subject="", filters=None):
        return SearchPage(results=[openaire_record], total=1) if query in {"multi", "federated"} else SearchPage()

    def detail(identifier):
        return next(record for record in records if record.identifier == identifier)

    cases = [
        ("add", "/?q=climate&date_from=2020-01-01&page=2"),
        ("reload", "/?q=other&page=3"),
        ("direct", "/datasets/zenodo/123?q=climate&date_from=2020-01-01&page=2"),
        ("remove", "/?q=climate"),
        ("empty", "/?q=climate"),
        ("storage", "/?q=climate"),
        ("corrupt", "/?q=climate"),
        ("blocked", "/?q=climate"),
        ("filters", "/?q=climate&date_from=2020-01-01&page=2"),
        ("filters-invalid", "/?q=climate&date_from=2025-02-29"),
        ("compare-picker", "/compare?test=1"),
        ("compare-content", "/compare?id=123&id=456"),
        ("compare-error", "/compare?id=123&id=456"),
        ("inspect-json", "/datasets/zenodo/123/inspect?file=data.json"),
        ("unsupported", "/datasets/zenodo/123/inspect?file=archive.zip"),
        ("inspect-remote", "/datasets/zenodo/123/inspect?file=data.csv"),
        ("profile-export", "/_test/profile?test=1"),
        ("catalog-sql", "/?q=Oceanos"),
        ("relation-crud", "/relations?test=1"),
        ("preparation-flow", "/datasets/zenodo/123/inspect?file=data.csv"),
        ("multi-source", "/?q=multi"),
        ("federated", "/?q=federated"),
        ("navigation", "/?test=1"),
        ("search-options", "/?q=federated&date_from=2020-01-01&file_format=csv&language=eng"),
        ("collection", "/collection?test=1"),
    ]
    if args.case:
        cases = [(name, path) for name, path in cases if name in args.case]
        if not cases:
            parser.error("Cenário desconhecido.")
    def csv_bytes(file):
        if file.name.endswith(".json"):
            return b'[{"id":"003","category":"A","nested":{"ok":true}},{"id":"004","category":null}]'
        return b"id,value\n001,1\n002,\n002,\n" if "/123/" in file.url else b"id,category\n003,A\n004,B\n"

    with patch("discovery.search_datasets", side_effect=search), patch("app.get_dataset", side_effect=detail), \
            patch("comparison.get_dataset", side_effect=detail), patch("inspection.get_dataset", side_effect=detail), \
            patch("inspection.download_file", side_effect=csv_bytes), patch("workspaces.get_dataset", side_effect=detail), \
            patch("discovery.search_openaire", side_effect=other_search), \
            patch("integrations.get_openaire", return_value=openaire_record), patch("comparison.get_reference", return_value=openaire_record), \
            patch("integrations.repository_index", return_value=([{"id":"r3d100010468", "name":"Zenodo", "doi":None}], "v40")), \
            patch("workspaces.download_file", side_effect=csv_bytes), TemporaryDirectory(prefix="dataset-browser-db-") as database_dir:
        app.config.update(TESTING=True, DATABASE=str(Path(database_dir) / "test.sqlite3"))
        from storage import save_dataset
        with app.app_context():
            for record in records:
                save_dataset(record)
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TemporaryDirectory(prefix="dataset-browser-") as profile:
                process = subprocess.Popen([
                    args.browser, "--headless", "--disable-gpu", "--no-first-run",
                    "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
                    f"--user-data-dir={profile}", "--remote-debugging-port=0",
                    "--remote-allow-origins=http://localhost", "about:blank",
                ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                cdp = None
                try:
                    port_file = Path(profile) / "DevToolsActivePort"
                    deadline = time.monotonic() + 15
                    while not port_file.exists() and time.monotonic() < deadline:
                        time.sleep(.05)
                    port = int(port_file.read_text().splitlines()[0])
                    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    with opener.open(f"http://127.0.0.1:{port}/json/list", timeout=5) as response:
                        targets = json.load(response)
                    cdp = CDP(next(target for target in targets if target["type"] == "page")["webSocketDebuggerUrl"])
                    cdp.call("Page.enable")
                    for name, path in cases:
                        cdp.call("Runtime.evaluate", expression="document.getElementById('browser-result')?.remove()")
                        cdp.call("Page.navigate", url=f"http://127.0.0.1:{server.server_port}{path}&_case={name}")
                        deadline = time.monotonic() + 15
                        result = None
                        while time.monotonic() < deadline:
                            try:
                                response = cdp.call("Runtime.evaluate", expression="(()=>{const e=document.getElementById('browser-result');return e?{state:e.dataset.browserResult,text:e.textContent}:null})()", returnByValue=True)
                                result = response.get("result", {}).get("value")
                                if result and (result["text"] == "PASS: " + name or result["text"].startswith("FAIL: " + name + ":")):
                                    break
                            except RuntimeError:
                                # Um POST nativo pode substituir o contexto JavaScript durante a navegação.
                                pass
                            time.sleep(.05)
                        if not result or result.get("state") != "passed" or result.get("text") != "PASS: " + name:
                            print(f"FAIL: {name}: {result}", flush=True)
                            return 1
                        print(f"PASS: {name}", flush=True)
                finally:
                    if cdp:
                        cdp.close()
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
    print(json.dumps({"passed": len(cases), "api": "simulada", "profile": "temporário"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
