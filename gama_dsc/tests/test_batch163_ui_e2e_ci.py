"""Batch 163: offline static checks for the UI E2E CI wiring."""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "ui_e2e_smoke.sh"
CI = ROOT / ".github" / "workflows" / "ci.yml"
E2E = ROOT / "gama_dsc" / "tests" / "test_ui_e2e_browser.py"


def _script() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_script_exists_and_executable():
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK)


def test_script_contents():
    s = _script()
    for needle in (
        "set -euo pipefail",
        "GAMA_E2E_URL",
        "GAMA_E2E_TOKEN",
        "test_ui_e2e_browser.py",
        "test_ui_i18n_browser.py",
        "2 passed",
        "trap",
    ):
        assert needle in s, needle
    low = s.lower()
    assert "skipped" in low
    assert "health" in low
    assert "curl" in low or "urllib" in low


def test_script_does_not_echo_token():
    for line in _script().splitlines():
        t = line.strip()
        if t.startswith("#"):
            continue
        if t.startswith(("echo", "printf")) and "GAMA_E2E_TOKEN" in t:
            raise AssertionError(f"token echoed: {line}")
        if "set -x" in t:
            raise AssertionError("set -x would leak token")


def test_ci_workflow():
    s = CI.read_text(encoding="utf-8")
    for needle in (
        "ui-e2e",
        "playwright install --with-deps chromium",
        "bash scripts/ui_e2e_smoke.sh",
        "setup-python",
        "timeout-minutes",
        "ruff",
        "mypy",
        "pytest",
        "smoke",
    ):
        assert needle in s, needle


def test_e2e_browser_token_injection():
    s = E2E.read_text(encoding="utf-8")
    for needle in ("GAMA_E2E_TOKEN", "add_init_script", "gama_token"):
        assert needle in s, needle


def test_script_bash_syntax():
    r = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
