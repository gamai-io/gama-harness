"""Optional Playwright browser test for the UI i18n slice (BS/EN switch + persistence).

Skips cleanly when Playwright or a Chromium binary is unavailable. Serves the
local ``ui/`` directory over 127.0.0.1 only (no external network).
"""
from __future__ import annotations

import http.server
import mimetypes
import os
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
UI_DIR = REPO_ROOT / "ui"


class _UIHandler(http.server.BaseHTTPRequestHandler):
    """Map ``/ui/<name>`` -> ``ui/<name>`` and ``/`` -> ``ui/index.html``."""

    def log_message(self, fmt, *args):  # keep pytest output quiet
        pass

    def _resolve(self):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if path in ("/", "/index.html"):
            rel = "index.html"
        elif path.startswith("/ui/"):
            rel = path[len("/ui/"):]
        else:
            return None
        rel = rel.lstrip("/")
        target = (UI_DIR / rel).resolve()
        try:
            target.relative_to(UI_DIR.resolve())
        except ValueError:
            return None
        return target if target.is_file() else None

    def do_GET(self):
        target = self._resolve()
        if target is None:
            self.send_error(404)
            return
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        try:
            data = target.read_bytes()
        except OSError:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture(scope="module")
def ui_server():
    if not (UI_DIR / "index.html").is_file():
        pytest.skip("ui/index.html not found")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _UIHandler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_ui_i18n_bs_switch_and_persistence(ui_server):
    sync_api = pytest.importorskip("playwright.sync_api")
    sync_playwright = sync_api.sync_playwright

    pw_cm = sync_playwright()
    try:
        pw = pw_cm.__enter__()
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"playwright unavailable: {exc}")

    browser = None
    try:
        try:
            exe = os.environ.get("GAMA_TEST_CHROMIUM_EXECUTABLE") or None
            browser = pw.chromium.launch(headless=True, timeout=15000, executable_path=exe)
        except Exception as exc:  # pragma: no cover - missing browser binary
            pytest.skip(f"chromium cannot launch: {exc}")

        context = browser.new_context()
        # Block any request that is not served by our local test server.
        def _route(route):
            url = route.request.url
            if url.startswith(ui_server) or url.startswith("data:") or url.startswith("blob:"):
                route.continue_()
            else:
                route.abort()

        context.route("**/*", _route)
        page = context.new_page()
        page.set_default_timeout(15000)

        try:
            page.goto(ui_server + "/", wait_until="domcontentloaded", timeout=15000)
            page.wait_for_function("() => !!(window.GamaI18n && window.GamaI18n.set)", timeout=15000)

            if page.locator("#uiLang").count():
                page.select_option("#uiLang", "bs")
            else:
                page.evaluate("() => window.GamaI18n.set('bs')")

            page.wait_for_function(
                "() => (document.getElementById('send') || {}).textContent === 'Pošalji'"
                " && document.documentElement.lang === 'bs'",
                timeout=10000,
            )
            assert page.locator("#send").inner_text().strip() == "Pošalji"
            assert page.evaluate("() => document.documentElement.lang") == "bs"

            page.reload(wait_until="domcontentloaded", timeout=15000)
            page.wait_for_function(
                "() => (document.getElementById('send') || {}).textContent === 'Pošalji'"
                " && document.documentElement.lang === 'bs'",
                timeout=10000,
            )
            assert page.locator("#send").inner_text().strip() == "Pošalji"
            assert page.evaluate("() => document.documentElement.lang") == "bs"
            assert page.evaluate("() => localStorage.getItem('gama_ui_lang')") == "bs"
        finally:
            context.close()
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
        pw_cm.__exit__(None, None, None)
