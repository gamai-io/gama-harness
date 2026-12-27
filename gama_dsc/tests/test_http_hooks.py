import json
import sys

from gama_http_hooks import dispatch


def _plugin(tmp_path, source, name="p"):
    folder = tmp_path / name
    folder.mkdir()
    (folder / "hook.py").write_text(source, encoding="utf-8")
    (folder / "plugin.json").write_text(json.dumps({
        "name": name, "hooks": [{"event": "session.http.request",
                                    "cmd": [sys.executable, "hook.py"]}]
    }), encoding="utf-8")
    return tmp_path


def test_http_hook_override(tmp_path):
    root = _plugin(tmp_path, """import json, sys
event = json.load(sys.stdin)
print(json.dumps({'response': {'status': 201, 'headers': {'x-hook': 'yes'},
                               'body': {'url': event['url']}}}))
""")
    result = dispatch("https://example.test", plugins_root=str(root))
    assert result["handled"] is True
    assert result["response"]["status"] == 201
    assert result["response"]["body"]["url"] == "https://example.test"


def test_http_no_hooks(tmp_path):
    result = dispatch("https://example.test", plugins_root=str(tmp_path))
    assert result == {"handled": False, "response": None, "errors": []}


def test_http_failing_hook_is_fail_open(tmp_path):
    root = _plugin(tmp_path, "raise RuntimeError('boom')\n")
    result = dispatch("https://example.test", plugins_root=str(root))
    assert result["handled"] is False
    assert result["response"] is None
    assert result["errors"]


def test_http_hooks_disabled(tmp_path, monkeypatch):
    root = _plugin(tmp_path, "raise RuntimeError('must not run')\n")
    monkeypatch.setenv("GAMA_HTTP_HOOKS", "0")
    assert dispatch("https://example.test", plugins_root=str(root)) == {
        "handled": False, "response": None, "errors": []
    }
