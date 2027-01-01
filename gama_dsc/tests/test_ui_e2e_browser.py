"""Real Playwright browser E2E smoke test for the GAMACODE UI.

Read-only: navigates the UI, opens/closes settings tabs, Agents View, the
session-tree toggle, and the command palette. It never sends chat messages
and never clicks mutating buttons (create/delete/save/toggle).

Skips cleanly when Playwright or a Chromium binary is unavailable, or when
the target URL (``GAMA_E2E_URL``, default ``http://127.0.0.1:8433/ui``) is
unreachable. When ``GAMA_E2E_TOKEN`` is set, it is pre-seeded into
``localStorage["gama_token"]`` before page scripts run so authenticated panels
do not depend on async ``/device/auth`` timing.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request

import pytest

DEFAULT_URL = "http://127.0.0.1:8433/ui"
CHROMIUM_CANDIDATES = (
    "/root/.cache/ms-playwright/chromium-1260/chrome-linux64/chrome",
    "/root/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell",
)


def _target_url() -> str:
    return os.environ.get("GAMA_E2E_URL") or DEFAULT_URL


def _redact_url(url: str) -> str:
    try:
        u = urllib.parse.urlsplit(str(url or ""))
        return urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, "", ""))
    except Exception:
        return "<url>"


def _is_loopback_url(url: str) -> bool:
    try:
        u = urllib.parse.urlsplit(str(url or ""))
        if u.scheme not in ("http", "https"):
            return False
        return (u.hostname or "").lower() in ("127.0.0.1", "localhost", "::1")
    except Exception:
        return False


def _launch_args():
    """Use sandbox by default; --no-sandbox only when running as root/container."""
    try:
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            return ["--no-sandbox"]
    except Exception:
        pass
    return []


def _url_reachable(url: str, timeout: float = 3.0) -> bool:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= int(getattr(resp, "status", 200)) < 500
    except Exception:
        return False


def _launch_browser(pw):
    """Try default chromium launch, then fall back to known binaries."""
    errors = []
    args = _launch_args()
    try:
        return pw.chromium.launch(headless=True, args=args, timeout=20000)
    except Exception as exc:
        errors.append(f"default launch: {exc}")

    candidates = []
    for env_key in ("GAMA_TEST_CHROMIUM_EXECUTABLE", "GAMA_CHROMIUM"):
        env_exe = os.environ.get(env_key)
        if env_exe:
            candidates.append(env_exe)
    candidates.extend(CHROMIUM_CANDIDATES)

    seen = set()
    for exe in candidates:
        if not exe or exe in seen:
            continue
        seen.add(exe)
        if not os.path.exists(exe):
            continue
        try:
            return pw.chromium.launch(
                headless=True,
                executable_path=exe,
                args=args,
                timeout=20000,
            )
        except Exception as exc:
            errors.append(f"{exe}: {exc}")
    raise RuntimeError("; ".join(errors) or "no chromium executable found")


def _click(page, selector: str, timeout: int = 2500) -> None:
    """Click a control, falling back to DOM click if overlay intercepts pointer events."""
    loc = page.locator(selector)
    assert loc.count() >= 1, f"missing selector: {selector}"
    if loc.first.is_visible():
        try:
            loc.first.click(timeout=timeout)
            return
        except Exception:
            pass
    page.eval_on_selector(selector, "el => el.click()")


def _pane_has_control_or_text(page, selector: str) -> bool:
    return bool(
        page.evaluate(
            """(sel) => {
                const p = document.querySelector(sel);
                if (!p) return false;
                if (p.querySelector('input, textarea, select, button')) return true;
                return (p.innerText || '').trim().length > 0;
            }""",
            selector,
        )
    )


def test_gamacode_ui_e2e_smoke():
    sync_api = pytest.importorskip("playwright.sync_api")
    url = _target_url()
    if not _is_loopback_url(url):
        pytest.skip("E2E URL must be loopback http(s): %s" % _redact_url(url))
    if not _url_reachable(url):
        pytest.skip(f"target URL unreachable: {_redact_url(url)}")

    with sync_api.sync_playwright() as pw:
        browser = None
        try:
            browser = _launch_browser(pw)
        except Exception as exc:
            pytest.skip(f"chromium unavailable: {exc}")

        context = None
        try:
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            _tu = urllib.parse.urlsplit(url)
            def _route_guard(route):
                try:
                    ru = urllib.parse.urlsplit(route.request.url)
                    if ru.scheme in ("http", "https") and (ru.hostname != _tu.hostname or ru.port != _tu.port):
                        return route.abort()
                except Exception:
                    pass
                return route.continue_()
            try:
                context.route("**/*", _route_guard)
            except Exception:
                pass
            _e2e_token = (os.environ.get("GAMA_E2E_TOKEN") or "").strip()
            if _e2e_token:
                try:
                    context.add_init_script(
                        "try { window.localStorage.setItem('gama_token', %s); } catch (e) {}"
                        % json.dumps(_e2e_token)
                    )
                except Exception:
                    pass
            page = context.new_page()
            page.set_default_timeout(10000)

            page_errors = []
            console_errors = []
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.on(
                "console",
                lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
            )

            # 1. Navigate and verify core shell.
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(2000)
            title = page.title()
            assert "GAMACODE" in title, f"unexpected title: {title!r}"
            for sel in ("#sendForm", "#agentsBtn", "#sessionTreeToggle", "#paletteModal"):
                assert page.locator(sel).count() == 1, f"core selector missing: {sel}"

            # 2. Open Settings.
            _click(page, "#mcpSettingsBtn")
            settings = page.locator("#mcpSettingsModal")
            settings.wait_for(state="visible")
            assert settings.is_visible()

            # 3. Verify each Settings tab switches its pane and the pane has content.
            tabs = (
                ("#mcpTabPermissions", "#mcpPanePermissions"),
                ("#mcpTabSkills", "#mcpPaneSkills"),
                ("#mcpTabMemory", "#mcpPaneMemory"),
                ("#mcpTabSchedules", "#mcpPaneSchedules"),
                ("#mcpTabPlugins", "#mcpPanePlugins"),
                ("#mcpTabServers", "#mcpPaneServers"),
            )
            pane_evidence = {}
            for tab_sel, pane_sel in tabs:
                assert page.locator(tab_sel).count() == 1, f"missing tab: {tab_sel}"
                _click(page, tab_sel)
                pane = page.locator(pane_sel)
                pane.wait_for(state="visible")
                page.wait_for_timeout(800 if pane_sel == "#mcpPaneServers" else 250)

                deadline = time.time() + 5.0
                has_content = False
                while time.time() < deadline:
                    has_content = _pane_has_control_or_text(page, pane_sel)
                    if has_content:
                        break
                    page.wait_for_timeout(150)
                assert pane.is_visible(), f"pane not visible: {pane_sel}"
                assert has_content, f"pane has no controls or text: {pane_sel}"

                if pane_sel == "#mcpPaneSchedules":
                    sched_ready = False
                    sched_deadline = time.time() + 5.0
                    while time.time() < sched_deadline:
                        sched_ready = bool(
                            page.evaluate(
                                """() => {
                                    const n = document.getElementById('schedNewName');
                                    const t = document.getElementById('schedNewText');
                                    const p = document.getElementById('mcpPaneSchedules');
                                    const txt = p ? (p.innerText || '') : '';
                                    return !!((n && t) || /loading|no scheduled|job|token|required/i.test(txt));
                                }"""
                            )
                        )
                        if sched_ready:
                            break
                        page.wait_for_timeout(150)
                    assert sched_ready, "schedules pane shows neither form nor loading/empty text"

                pane_evidence[pane_sel] = page.evaluate(
                    """(sel) => {
                        const p = document.querySelector(sel);
                        return p ? (p.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 80) : '';
                    }""",
                    pane_sel,
                )

            # 3b. Read-only inventory of each pane (counts only; nothing is clicked).
            pane_inventory = {}
            for _tab, _pane in tabs:
                pane_inventory[_pane] = page.evaluate(
                    """(sel) => {
                        const p = document.querySelector(sel);
                        if (!p) return null;
                        return {
                            controls: p.querySelectorAll('input, textarea, select, button').length,
                            text: (p.innerText || '').trim().length,
                        };
                    }""",
                    _pane,
                )
                assert pane_inventory[_pane] is not None, f"pane vanished: {_pane}"
                assert (
                    pane_inventory[_pane]["controls"] + pane_inventory[_pane]["text"] > 0
                ), f"empty pane inventory: {_pane}"
            # Permissions pane must expose an interactive rules UI (select/input/button).
            assert pane_inventory["#mcpPanePermissions"]["controls"] >= 1
            # Exactly one settings pane is visible at a time (tab switching is exclusive).
            visible_panes = [p for _t, p in tabs if page.locator(p).is_visible()]
            assert visible_panes == ["#mcpPaneServers"], f"visible panes: {visible_panes}"

            # 4. Close Settings, open Agents View, verify rows, close with Escape.
            _click(page, "#mcpSettingsClose")
            settings.wait_for(state="hidden")
            assert settings.is_hidden()

            _click(page, "#agentsBtn")
            agents_modal = page.locator("#agentsModal")
            agents_modal.wait_for(state="visible")
            assert agents_modal.is_visible()
            page.wait_for_function(
                "() => { const b = document.getElementById('agentsBody'); return !!(b && b.children.length > 0); }",
                timeout=8000,
            )
            agents_children = page.locator("#agentsBody > *").count()
            assert agents_children > 0
            agents_text_len = page.evaluate(
                "() => (document.getElementById('agentsBody').innerText || '').trim().length"
            )
            assert agents_text_len > 0, "agents view rows have no text"
            page.keyboard.press("Escape")
            agents_modal.wait_for(state="hidden")
            assert agents_modal.is_hidden()

            # 5. Session tree toggle flips aria-expanded and tree visibility.
            toggle = page.locator("#sessionTreeToggle")
            tree = page.locator("#sessionTree")
            expanded0 = toggle.get_attribute("aria-expanded")
            assert expanded0 in ("true", "false"), f"unexpected aria-expanded: {expanded0!r}"

            _click(page, "#sessionTreeToggle")
            expanded1 = "false" if expanded0 == "true" else "true"
            page.wait_for_function(
                "(exp) => { const b = document.getElementById('sessionTreeToggle'); return !!b && b.getAttribute('aria-expanded') === exp; }",
                arg=expanded1,
            )
            assert toggle.get_attribute("aria-expanded") == expanded1
            if expanded1 == "true":
                tree.wait_for(state="visible", timeout=8000)
                assert tree.is_visible()
            else:
                tree.wait_for(state="hidden")
                assert tree.is_hidden()
            tree_rows = page.locator("#sessionTree .session-tree-row").count()
            if expanded1 == "true" and tree_rows:
                tree_row_text = page.locator("#sessionTree .session-tree-row").first.inner_text()
                assert tree_row_text.strip(), "first session tree row is empty"

            # Toggle back to original state to verify both directions.
            _click(page, "#sessionTreeToggle")
            expanded2 = expanded0
            page.wait_for_function(
                "(exp) => { const b = document.getElementById('sessionTreeToggle'); return !!b && b.getAttribute('aria-expanded') === exp; }",
                arg=expanded2,
            )
            assert toggle.get_attribute("aria-expanded") == expanded2
            if expanded2 == "true":
                tree.wait_for(state="visible", timeout=8000)
                assert tree.is_visible()
            else:
                tree.wait_for(state="hidden")
                assert tree.is_hidden()

            # 6. Command palette via keyboard, filter for usage, close with Escape.
            page.keyboard.press("Control+k")
            palette = page.locator("#paletteModal")
            palette.wait_for(state="visible")
            assert palette.is_visible()
            page.locator("#paletteInput").fill("usage")
            page.wait_for_function(
                "() => { const p = document.getElementById('paletteModal'); return !!(p && !p.hidden && /usage/i.test(p.innerText || '')); }",
                timeout=5000,
            )
            palette_rows = page.locator("#paletteModal .palette-item")
            row_count = palette_rows.count()
            usage_rows = palette_rows.filter(has_text=re.compile("usage", re.I)).count()
            palette_text = palette.inner_text()
            assert row_count >= 1, "palette renders no rows for 'usage'"
            assert usage_rows >= 1, f"no palette row containing usage: {palette_text!r}"
            assert re.search("usage", palette_text, re.I)
            page.keyboard.press("Escape")
            palette.wait_for(state="hidden")
            assert palette.is_hidden()

            # 6a. Palette lists (never executes) a Worktree action if present.
            page.keyboard.press("Control+k")
            palette.wait_for(state="visible")
            page.locator("#paletteInput").fill("worktree")
            page.wait_for_timeout(400)
            worktree_rows = page.locator("#paletteModal .palette-item").count()
            page.keyboard.press("Escape")
            palette.wait_for(state="hidden")

            # 6b. Read-only modal smoke via command palette: Usage, Share, Import.
            for _cmd, _modal in (("Usage details", "#usageModal"),
                                 ("Share session", "#shareModal"),
                                 ("Import session", "#importModal")):
                page.keyboard.press("Control+k")
                page.locator("#paletteModal").wait_for(state="visible")
                page.locator("#paletteInput").fill(_cmd)
                page.wait_for_timeout(400)
                rows2 = page.locator("#paletteModal .palette-item")
                assert rows2.count() >= 1, f"palette no rows for {_cmd}"
                rows2.first.click(timeout=4000)
                mdl = page.locator(_modal)
                mdl.wait_for(state="visible", timeout=5000)
                assert mdl.is_visible(), f"{_modal} did not open"
                page.keyboard.press("Escape")
                page.wait_for_timeout(300)
                # modal keydown/global Escape closes it
                if mdl.is_visible():
                    _btn = page.locator(_modal + " .icon-btn, " + _modal + " [id$='Close']")
                    if _btn.count() >= 1:
                        _btn.first.click(timeout=2000)
                mdl.wait_for(state="hidden", timeout=4000)

            # 7. No page JS errors; allow only harmless network-related console errors.
            network_markers = (
                "Failed to load resource",
                "net::ERR",
                "ERR_CONNECTION",
                "ERR_ABORTED",
                "ERR_FAILED",
                "NetworkError",
                "Failed to fetch",
            )
            network_console_errors = [
                t for t in console_errors if any(marker in t for marker in network_markers)
            ]
            js_console_errors = [t for t in console_errors if t not in network_console_errors]
            assert page_errors == [], f"page JS errors: {page_errors}"
            assert js_console_errors == [], f"console JS errors: {js_console_errors}"

            print(
                "E2E evidence:"
                f" title={title!r}"
                f" settings_panes={len(pane_evidence)}"
                f" agents_children={agents_children}"
                f" tree_expanded0={expanded0}"
                f" tree_rows={tree_rows}"
                f" palette_rows={row_count}"
                f" palette_usage_rows={usage_rows}"
                f" palette_worktree_rows={worktree_rows}"
                f" page_errors={len(page_errors)}"
                f" console_errors={len(console_errors)}"
                f" network_console_errors={len(network_console_errors)}"
            )
        finally:
            if context is not None:
                try:
                    context.close()
                except Exception:
                    pass
            if browser is not None:
                try:
                    browser.close()
                except Exception:
                    pass
