"""Verificação RF03/RF04 em Edge/Chrome headless, sem dependências adicionais.

Executar na raiz: .venv/Scripts/python.exe tests/check_browser.py
Usa apenas dados simulados e um perfil de navegador temporário e isolado.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from werkzeug.serving import make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import app
from flask import Response, request
from models import SearchPage
from metadata import normalize_zenodo_record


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
        "metadata": {"title": title, "description": "<p>Descrição do dataset.</p>", "doi": f"10.5281/zenodo.{identifier}"},
    }) for identifier, title in ((123, '<img src=x onerror="window.injected=true"> Clima'), (456, "Oceanos"))]

    @app.get("/_test/scenario.js")
    def scenario():
        return Response(Path(__file__).with_name("browser_selection.js").read_text(encoding="utf-8"), mimetype="text/javascript")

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

    def detail(identifier):
        return next(record for record in records if record.identifier == identifier)

    cases = [
        ("add", "/?q=climate&license=cc-by-4.0&file_format=csv&page=2"),
        ("reload", "/?q=other&page=3"),
        ("direct", "/datasets/zenodo/123?q=climate&license=cc-by-4.0&file_format=csv&page=2"),
        ("remove", "/?q=climate"),
        ("empty", "/?q=climate"),
        ("storage", "/?q=climate"),
        ("corrupt", "/?q=climate"),
        ("blocked", "/?q=climate"),
        ("filters", "/?q=climate&license=cc-by-4.0&file_format=csv&page=2"),
        ("filters-invalid", "/?q=climate&date_from=2025-02-29"),
    ]
    if args.case:
        cases = [(name, path) for name, path in cases if name in args.case]
        if not cases:
            parser.error("Cenário desconhecido.")
    with patch("app.search_datasets", side_effect=search), patch("app.get_dataset", side_effect=detail):
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TemporaryDirectory(prefix="dataset-browser-") as profile:
                for name, path in cases:
                    url = f"http://127.0.0.1:{server.server_port}{path}&_case={name}"
                    process = subprocess.run([
                        args.browser, "--headless", "--disable-gpu", "--no-first-run",
                        "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
                        f"--user-data-dir={profile}", "--dump-dom", "--virtual-time-budget=8000", url,
                    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)
                    html = process.stdout.decode("utf-8", errors="replace")
                    marker = 'data-browser-result="passed"'
                    if process.returncode != 0 or marker not in html:
                        print(f"FAIL: {name}\n{html[-7000:]}\n{process.stderr.decode('utf-8', errors='replace')[-2000:]}")
                        return 1
                    print(f"PASS: {name}", flush=True)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
    print(json.dumps({"passed": len(cases), "api": "simulada", "profile": "temporário"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
