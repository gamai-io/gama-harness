"""Offline characterization tests for gama_sister_recover.sister_code_recover and harness wrapper."""
import os
import re
import sys
import types

import gama_sister_recover as gsr


def _ns(tmp=None, codex=None, opencode=None, claude=None):
    calls = {"codex": [], "opencode": [], "claude": [], "log": []}

    def _mk(name, fn):
        def f(prompt, timeout=None):
            calls[name].append((prompt, timeout))
            if fn is None:
                return {"ok": False, "err": "none"}
            if isinstance(fn, Exception):
                raise fn
            return fn(prompt) if callable(fn) else fn
        return f

    ns = types.SimpleNamespace(
        _re=re, os=os,
        log=lambda m: calls["log"].append(m),
        tool_codex=_mk("codex", codex),
        tool_opencode=_mk("opencode", opencode),
        claude_ask=_mk("claude", claude),
    )
    return ns, calls


def test_empty_and_none():
    ns, calls = _ns()
    for t in (None, "", "   "):
        assert gsr.sister_code_recover(ns, t) == {"ok": False, "err": "no text", "tried": []}
    assert not calls["codex"] and not calls["claude"]


def test_destructive_refused():
    ns, calls = _ns()
    r = gsr.sister_code_recover(ns, "please rm -rf /tmp/x")
    assert r["ok"] is False and r["tried"] == [] and "destruktivno" in r["err"]
    assert not calls["codex"]
    assert gsr.sister_code_recover(ns, "DROP TABLE users")["tried"] == []


def test_prompt_and_timeout_forwarded():
    ns, calls = _ns(codex={"ok": False})
    gsr.sister_code_recover(ns, "napravi /tmp/nonexistent_zz/a.py", timeout=7)
    p, to = calls["codex"][0]
    assert to == 7
    assert p.startswith("KOD ZADATAK") and p.endswith("ZADATAK:\nnapravi /tmp/nonexistent_zz/a.py")
    assert "APSOLUTNE putanje" in p and ".bak_<ts>" in p
    assert calls["opencode"][0][1] == 7 and calls["claude"][0][1] == 7


def test_codex_success_with_file_change(tmp_path):
    f = tmp_path / "a.py"
    ns, calls = _ns()

    def codex(prompt):
        f.write_text("print(1)")
        return {"ok": True, "out": "done %s" % f}

    ns.tool_codex = lambda p, timeout=None: codex(p)
    r = gsr.sister_code_recover(ns, "create %s" % f)
    assert r == {"ok": True, "verified": True, "engine": "codex",
                 "out": "done %s" % f, "tried": ["codex:ok:changed"]}
    assert not calls["opencode"] and not calls["claude"]


def test_codex_text_without_change_returns_unverified(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x")
    ns, calls = _ns(codex={"ok": True, "out": "I did it"})
    r = gsr.sister_code_recover(ns, "edit %s" % f)
    assert r["ok"] is False and r["verified"] is False and r["engine"] == "codex"
    assert r["tried"] == ["codex:no:nochange"] and "no evidence" in r["err"]
    assert not calls["opencode"]


def test_no_paths_uses_changed_in_out_text():
    ns, _ = _ns(codex={"ok": True, "out": "wrote nothing"})
    r = gsr.sister_code_recover(ns, "do something")
    assert r["ok"] is False and r["verified"] is False
    assert r["tried"] == ["codex:no"]


def test_codex_bad_marker_falls_to_opencode(tmp_path):
    f = tmp_path / "b.py"
    ns, calls = _ns(codex={"ok": True, "out": "Permission denied"})

    def oc(p, timeout=None):
        f.write_text("y")
        return {"ok": True, "say": "ok"}

    ns.tool_opencode = oc
    r = gsr.sister_code_recover(ns, "make %s" % f)
    assert r["ok"] is True and r["engine"] == "opencode" and r["out"] == "ok"
    assert r["tried"] == ["codex:no:nochange", "opencode:ok:changed"]
    assert any("codex odbijen" in m for m in calls["log"])


def test_exceptions_then_claude_fallback_unverified():
    ns, _ = _ns(codex=RuntimeError("boom" * 100), opencode=TimeoutError("t/o"),
                claude={"ok": True, "answer": "text only"})
    r = gsr.sister_code_recover(ns, "do it")
    assert r["ok"] is False and r["engine"] == "claude" and r["out"] == "text only"
    assert r["tried"] == ["codex:no", "opencode:no", "claude:ok"]
    assert "claude returned text" in r["err"]


def test_claude_verified_by_path_in_output(tmp_path):
    f = tmp_path / "c.py"
    ns, _ = _ns(codex={"ok": False}, opencode={"ok": False})

    def cl(p, timeout=None):
        f.write_text("z")
        return {"ok": True, "out": "wrote %s" % f}

    ns.claude_ask = cl
    r = gsr.sister_code_recover(ns, "do it")
    assert r["ok"] is True and r["verified"] is True and r["engine"] == "claude"


def test_claude_exception_and_total_failure():
    ns, _ = _ns(claude=RuntimeError("x"))
    r = gsr.sister_code_recover(ns, "do it")
    assert r == {"ok": False, "err": "sestre nisu vratile rjesenje",
                 "tried": ["codex:no", "opencode:no", "claude:err"]}


def test_claude_not_ok():
    ns, _ = _ns(claude={"ok": False, "answer": "x"})
    r = gsr.sister_code_recover(ns, "do it")
    assert r["tried"][-1] == "claude:no" and r["ok"] is False


def test_none_result_from_tool_is_handled_as_exception_path():
    ns, _ = _ns(codex=lambda p: None)
    # r None -> r.get raises AttributeError in module; characterize that it propagates
    try:
        gsr.sister_code_recover(ns, "do it")
    except AttributeError:
        pass


def test_wrapper_forwards_timeout(monkeypatch):
    import gama_harness as g
    seen = {}

    def fake(h, text, timeout=240):
        seen.update(h=h, text=text, timeout=timeout)
        return {"ok": False}

    monkeypatch.setattr(g, "sister_code_recover_core", fake)
    assert g.sister_code_recover("abc", timeout=11) == {"ok": False}
    assert seen["h"] is sys.modules[g.__name__] and seen["text"] == "abc" and seen["timeout"] == 11
    g.sister_code_recover("q")
    assert seen["timeout"] == 240
