"""Static checks for the local-only VS Code extension v0 (packaging/vscode-extension)."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
EXT = REPO / "packaging" / "vscode-extension"


def _read(name):
    return (EXT / name).read_text(encoding="utf-8")


def test_required_files_exist():
    for name in ("package.json", "extension.js", "README.md", ".vscodeignore", "LICENSE"):
        assert (EXT / name).is_file(), f"missing {name}"


def test_package_json_manifest():
    pkg = json.loads(_read("package.json"))
    assert pkg["private"] is True
    assert pkg["main"] == "./extension.js"
    assert pkg["engines"]["vscode"] == "^1.85.0"
    assert pkg["capabilities"]["untrustedWorkspaces"]["supported"] is False

    cmd_ids = {c["command"] for c in pkg["contributes"]["commands"]}
    assert {"gamacode.chat", "gamacode.stop", "gamacode.status", "gamacode.setToken"} <= cmd_ids

    props = pkg["contributes"]["configuration"]["properties"]
    assert props["gamacode.harnessUrl"]["default"] == "http://127.0.0.1:7125"
    assert props["gamacode.verifyTls"]["default"] is True
    assert props["gamacode.timeoutSec"]["type"] == "number"
    assert props["gamacode.sessionId"]["type"] == "string"

    # No npm dependencies / publish scripts.
    assert not pkg.get("dependencies")
    assert not pkg.get("devDependencies")
    scripts = pkg.get("scripts") or {}
    assert not any("publish" in k.lower() or "publish" in str(v).lower() for k, v in scripts.items())


def test_extension_markers():
    src = _read("extension.js")
    for marker in (
        "/chat_stream",
        "/stop",
        "/session",
        "/health",
        "X-Token",
        "context.secrets",
        "SecretStorage",
        "rejectUnauthorized",
        "verifyTls",
        "isSameOrigin",
        "isLoopbackHost",
        "createSseParser",
    ):
        assert marker in src, f"missing marker: {marker}"

    # SSE event handling for delta/status/error/done.
    for ev in ("'delta'", "'status'", "'error'", "'done'"):
        assert ev in src, f"missing SSE event handling: {ev}"
    assert "res.on('data'" in src and "res.setEncoding('utf8')" in src


def test_token_safety_and_no_unsafe_patterns():
    src = _read("extension.js")
    assert "assertSafeTokenTransport" in src
    assert "Refusing to send token over plain http://" in src
    assert "Rejected cross-origin redirect" in src
    # rejectUnauthorized must be derived from verifyTls, never hardcoded false.
    assert "rejectUnauthorized = opts.verifyTls !== false" in src
    assert not re.search(r"rejectUnauthorized\s*[:=]\s*false", src)
    # No eval / Function constructor.
    assert not re.search(r"\beval\s*\(", src)
    assert not re.search(r"\bnew\s+Function\s*\(", src)
    # No hardcoded token literals.
    assert not re.search(r"\btoken\s*[:=]\s*['\"][A-Za-z0-9_\-]{12,}['\"]", src, re.I)
    # No diff apply/reject features in v0.
    assert not re.search(r"\bapplyDiff\b|\brejectDiff\b|\bapplyEdit\b", src)
    # No automatic webview.
    assert "createWebviewPanel" not in src


NEW_COMMANDS = (
    "gamacode.askSelection",
    "gamacode.newSession",
    "gamacode.permissionMode",
    "gamacode.openUi",
)


def test_new_commands_declared_and_registered():
    pkg = json.loads(_read("package.json"))
    cmd_ids = {c["command"] for c in pkg["contributes"]["commands"]}
    src = _read("extension.js")
    readme = _read("README.md")
    for cmd in NEW_COMMANDS:
        assert cmd in cmd_ids, f"manifest missing {cmd}"
        assert f"registerCommand('{cmd}'" in src, f"not registered: {cmd}"
        assert cmd in readme, f"README missing {cmd}"


def test_new_command_markers_read_only():
    src = _read("extension.js")
    for marker in (
        "MAX_CONTEXT_CHARS = 20000",
        "activeTextEditor",
        "languageId",
        "showInputBox",
        "showQuickPick",
        "/permissions/mode",
        "'plan', 'ask', 'acceptEdits', 'yolo', 'default'",
        "openExternal",
        "'/ui'",
        "workspaceState.update(SID_STATE_KEY",
    ):
        assert marker in src, f"missing marker: {marker}"
    # Still a read-only client: no workspace edits, no webview, no eval.
    assert not re.search(r"WorkspaceEdit|applyEdit|\.edit\(|writeFile|createWebviewPanel", src)


V03_COMMANDS = (
    "gamacode.testConnection",
    "gamacode.explainSelection",
    "gamacode.findBugsSelection",
)


def test_v03_commands_declared_registered_documented():
    pkg = json.loads(_read("package.json"))
    assert pkg["version"] == "0.3.0"
    cmd_ids = {c["command"] for c in pkg["contributes"]["commands"]}
    src = _read("extension.js")
    readme = _read("README.md")
    for cmd in V03_COMMANDS:
        assert cmd in cmd_ids, f"manifest missing {cmd}"
        assert f"registerCommand('{cmd}'" in src, f"not registered: {cmd}"
        assert cmd in readme, f"README missing {cmd}"
    menu_cmds = {m["command"] for m in pkg["contributes"]["menus"]["editor/context"]}
    assert {"gamacode.explainSelection", "gamacode.findBugsSelection"} <= menu_cmds


def test_v03_status_bar_and_prompts_read_only():
    src = _read("extension.js")
    for marker in (
        "createStatusBarItem",
        "statusBarItem.command = 'gamacode.testConnection'",
        "probeConnection",
        "'/session?sid='",
        "'/health'",
        "Explain the selected code",
        "Review the selection for bugs",
        "collectEditorContext()",
        "buildSelectionPrompt(",
    ):
        assert marker in src, f"missing marker: {marker}"
    # Status bar is refreshed on events only: no polling loop.
    assert not re.search(r"setInterval\s*\(", src)
    # The probe goes through the token-safe request path.
    probe = src[src.index("async function probeConnection"):src.index("async function cmdTestConnection")]
    assert "assertSafeTokenTransport" in probe and "requestJson" in probe
    assert not re.search(r"\beval\s*\(|WorkspaceEdit|applyEdit|createWebviewPanel", src)


def test_settings_verify_tls_default_true():
    pkg = json.loads(_read("package.json"))
    props = pkg["contributes"]["configuration"]["properties"]
    assert props["gamacode.verifyTls"]["default"] is True
    src = _read("extension.js")
    assert "val === undefined ? true : Boolean(val)" in src


def test_readme_local_only():
    readme = _read("README.md")
    low = readme.lower()
    assert "not published" in low
    assert "token" in low and "loopback" in low
    assert "scripts/package_vscode.py" in readme
    assert "secretstorage" in low


def test_license_apache_2_0():
    assert "Apache License" in _read("LICENSE")
    assert "Version 2.0" in _read("LICENSE")


def test_vscodeignore_present():
    lines = [l.strip() for l in _read(".vscodeignore").splitlines() if l.strip()]
    assert "node_modules/**" in lines or "**/node_modules/**" in lines


def test_node_syntax_check():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    proc = subprocess.run([node, "--check", str(EXT / "extension.js")], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
