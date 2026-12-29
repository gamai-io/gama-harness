"""Static checks for dynamic slash autocomplete in ui/app.js (SLASH_AUTOCOMPLETE_V1)."""
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[2]


def _app_js():
    return (ROOT / "ui" / "app.js").read_text(encoding="utf-8")


def _slash_block(js):
    start = js.index("function slashMatches(q)")
    end = js.index("var _paletteFiles", start)
    return js[start:end]


def test_slash_list_endpoint_and_state_present():
    js = _app_js()
    assert 'fetchJSON("/slash/list", { timeout: 4000 })' in js
    for name in (
        "_slashRemote",
        "_slashRemoteTs",
        "_slashRemoteLoading",
        "_slashRemoteLoaded",
        "loadSlashCommands",
        "ensureSlashCommands",
        "slashRemoteItems",
    ):
        assert name in js, name
    block = js[js.index("function loadSlashCommands"):js.index("function slashMatches")]
    assert "if (!token()) return Promise.resolve([]);" in block
    assert "60000" in block
    assert "j.commands" in block
    assert "Array.isArray" in block
    # re-render open cmd menu after fetch resolves
    assert '_menuKind === "cmd"' in block
    assert 'renderMention(_cmds, "cmd")' in block


def test_slash_remote_items_mapping_and_run():
    js = _app_js()
    block = js[js.index("function slashRemoteItems"):js.index("function slashMatches")]
    assert "argument_hint" in block
    assert "min_args" in block
    assert 'source = String(cmd.source || "custom")' in block
    assert "hint || minArgs > 0" in block
    assert 'inp.value = name + " "' in block
    assert "send(name, getSid(), [], {})" in block
    assert "typeof send === \"function\"" in block
    assert "typeof autoGrow === \"function\"" in block
    assert "typeof updateMentionMenu === \"function\"" in block


def test_local_builtin_commands_preserved_and_remote_merged():
    js = _app_js()
    block = _slash_block(js)
    for cmd in ('"/theme"', '"/keybinds"', '"/notify"', '"/rewind"'):
        assert cmd in block, cmd
    assert "slashRemoteItems()" in block
    assert "/theme" in js and "showKeybinds" in block and "toggleNotify" in block and "rewindSession" in block
    # dedupe local ids and cap total items
    assert "_localIds" in block
    assert "_mergeRemote(" in block and "], 80)" in block
    assert "merged.slice(0, 80)" in block
    # no hardcoded remote command list inside slashMatches
    for forbidden in ('"/help"', '"/model"', '"/compact"', '"/status"'):
        assert forbidden not in block, forbidden


def test_no_hardcoded_remote_commands_in_loader():
    js = _app_js()
    block = js[js.index("function loadSlashCommands"):js.index("var _paletteFiles")]
    for forbidden in ('"/help"', '"/model"', '"/compact"', '"/status"', '"/review"'):
        assert forbidden not in block, forbidden


def test_lazy_load_triggers():
    js = _app_js()
    block = _slash_block(js)
    assert "ensureSlashCommands();" in block
    # updateMentionMenu triggers ensure when input starts with /
    umm = js[js.index("function updateMentionMenu"):js.index("function moveMenu")]
    assert 'if (v.charAt(0) === "/") {' in umm
    assert "ensureSlashCommands();" in umm
    # composer init and slash button prefetch
    init = js[js.index("function initComposer"):js.index("/* ---- attachments frontend ---- */")]
    assert "loadSlashCommands()" in init
    assert "if (token())" in init
    assert "updateMentionMenu();" in init
    sbtn = init[init.index('$("slashBtn")'):]
    assert "loadSlashCommands()" in sbtn


def test_node_syntax_check_if_available():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--check", str(ROOT / "ui" / "app.js")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
