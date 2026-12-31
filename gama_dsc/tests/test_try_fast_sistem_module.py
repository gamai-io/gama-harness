"""Offline characterization tests for gama_try_fast_sistem.try_fast_sistem
and the harness wrapper g.try_fast_sistem(text)."""
import io
import json as _json
import os as _os
import re as _real_re
import socket as _socket
import time as _time
import types
import urllib.request

import pytest

import gama_try_fast_sistem as m
import gama_harness as g

LINK = "https://gama.example/ui"


def _boom(*a, **k):
    raise RuntimeError("boom")


class _Mgr:
    def __init__(self, st):
        self._st = st

    def status(self):
        return self._st


def _ns(**kw):
    logs = []
    n = types.SimpleNamespace(
        MCP_TOOLS=[],
        PLUGINS={},
        PLUGIN_TOOLS=[],
        TOOLS=[],
        _MCPM=[None],
        _brain_hdr=lambda: {},
        _brain_url=lambda: "http://brain.local",
        _fastcheck=lambda s: s,
        _fastpath_off=lambda: False,
        _gamacode_web_url=lambda: LINK,
        _mcp_is_mgr=lambda x: isinstance(x, _Mgr),
        _profile=lambda: "",
        _re=_real_re,
        _typo_fix=lambda s: s,
        log=lambda s: logs.append(s),
        os=_os,
        requests=types.SimpleNamespace(Request=lambda url, headers=None: ("REQ", url, headers)),
        socket=_socket,
        time=_time,
    )
    n.logs = logs
    for k, v in kw.items():
        setattr(n, k, v)
    return n


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _fake_urlopen(payload, seen=None):
    def f(req, timeout=None):
        if seen is not None:
            seen.append((req, timeout))
        return _Resp(_json.dumps(payload).encode())
    return f


# ---------- gating ----------

def test_fastpath_off_returns_none():
    assert m.try_fast_sistem(_ns(_fastpath_off=lambda: True), "koji je link") is None


@pytest.mark.parametrize("txt", ["", None, "kolika je temperatura", "napravi mi tabelu"])
def test_non_system_returns_none(txt):
    n = _ns()
    assert m.try_fast_sistem(n, txt) is None
    assert n.logs == []


def test_exception_logged_returns_none():
    n = _ns(_fastcheck=_boom)
    assert m.try_fast_sistem(n, "koji je link") is None
    assert n.logs == ["try_fast_sistem greska: boom"]


def test_typo_fix_and_fastcheck_applied_and_lowercased():
    seen = []
    n = _ns(_typo_fix=lambda s: seen.append(("typo", s)) or "KOJI JE LINK",
            _fastcheck=lambda s: seen.append(("fc", s)) or s)
    r = m.try_fast_sistem(n, "koj je lnk")
    assert seen == [("typo", "koj je lnk"), ("fc", "KOJI JE LINK")]
    assert r["fastpath"] == "sistem"


def test_typo_fix_none_becomes_empty():
    seen = []
    n = _ns(_typo_fix=lambda s: None, _fastcheck=lambda s: seen.append(s) or s)
    assert m.try_fast_sistem(n, "x") is None
    assert seen == [""]


# ---------- link ----------

@pytest.mark.parametrize("txt", ["Koji je tvoj link?", "link na web", "gdje je vodj", "gdje je vođ"])
def test_link(txt):
    r = m.try_fast_sistem(_ns(), txt)
    assert r == {"ok": True, "say": "Main link (ONE entry, all capabilities):\n**%s**" % LINK,
                 "steps": 1, "fastpath": "sistem"}


def test_link_word_without_qualifier_misses():
    assert m.try_fast_sistem(_ns(), "link") is None


# ---------- identity ----------

def test_identity_defaults():
    r = m.try_fast_sistem(_ns(), "ko si ti")
    assert r["ok"] and r["steps"] == 1 and r["fastpath"] == "sistem"
    assert "Imam 0 alata, 0 MCP servera (0/0 zivih), 0 pluginova (0 alata); profil: default." in r["say"]
    assert "**%s**" % LINK in r["say"]
    assert r["say"].startswith("Ja sam GAMACODE")


@pytest.mark.parametrize("txt", ["identitet", "koja firma", "ko ste vi", "ko je vod"])
def test_identity_triggers(txt):
    assert m.try_fast_sistem(_ns(), txt)["fastpath"] == "sistem"


def test_identity_counts_mcp_plugins_profile():
    mgr = _Mgr({"a": {"alive": True}, "b": {"alive": False}, "c": None, "d": {"alive": 1}})
    n = _ns(TOOLS=[1, 2, 3], MCP_TOOLS=[4, 5], _MCPM=[mgr],
            PLUGINS={"p": 1, "q": 2}, PLUGIN_TOOLS=[1, 2, 3, 4, 5, 6, 7],
            _profile=lambda: "pro")
    say = m.try_fast_sistem(n, "ko si")["say"]
    assert "Imam 5 alata, 4 MCP servera (2/4 zivih), 2 pluginova (7 alata); profil: pro." in say


def test_identity_not_manager_zero_mcp():
    n = _ns(_MCPM=[object()])
    assert "0 MCP servera (0/0 zivih)" in m.try_fast_sistem(n, "ko si")["say"]


def test_identity_mcp_status_error_swallowed():
    class Bad(_Mgr):
        def status(self):
            raise RuntimeError("x")
    n = _ns(_MCPM=[Bad({})], _mcp_is_mgr=lambda x: True)
    assert "0 MCP servera (0/0 zivih)" in m.try_fast_sistem(n, "ko si")["say"]


def test_identity_status_none_treated_empty():
    n = _ns(_MCPM=[_Mgr(None)])
    assert "0 MCP servera" in m.try_fast_sistem(n, "ko si")["say"]


def test_identity_plugins_error_zero():
    n = _ns(PLUGINS=None)
    assert "0 pluginova (0 alata)" in m.try_fast_sistem(n, "ko si")["say"]


# ---------- changelog ----------

def test_changelog_lines_and_limit(monkeypatch):
    seen = []
    evs = [{"t": "2026-01-01T10:00:00.123", "where": "w%d" % i, "what": "x" * 300} for i in range(6)]
    evs.append("notdict")
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen({"events": evs}, seen))
    r = m.try_fast_sistem(_ns(), "zadnjih 3 dogadjaja")
    assert seen[0][0] == "http://127.0.0.1:7123/events?limit=3" and seen[0][1] == 5
    assert r["fastpath"] == "changelog" and r["ok"] and r["steps"] == 1
    lines = r["say"].split("\n")
    # last 3 items of list: w4, w5, "notdict" (skipped) -> 2 lines
    assert lines[0] == "Zadnjih 2 dogadjaja (change-log):"
    assert lines[1] == "- 2026-01-01T10:00:00 [w4] " + "x" * 170
    assert len(lines) == 3


def test_changelog_cap_20_and_list_payload(monkeypatch):
    seen = []
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen([{"what": "a"}], seen))
    r = m.try_fast_sistem(_ns(), "change log 99")
    assert seen[0][0].endswith("limit=20")
    assert r["say"] == "Zadnjih 1 dogadjaja (change-log):\n- " + "" + " [] a"


def test_changelog_default_five(monkeypatch):
    seen = []
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen({"events": []}, seen))
    r = m.try_fast_sistem(_ns(), "changelog")
    assert seen[0][0].endswith("limit=5")
    assert r == {"ok": True, "say": "Change log is empty (no events).", "steps": 1, "fastpath": "changelog"}


def test_changelog_error(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    r = m.try_fast_sistem(_ns(), "changelog")
    assert r == {"ok": False, "say": "Change-log nedostupan: boom", "steps": 0, "fastpath": "changelog"}


# ---------- local memory ----------

def test_local_mem_hits(monkeypatch):
    seen = []
    hits = [{"text": "line1\nline2"}, {"text": "  "}, {"text": "b" * 400}, {"nope": 1}, {"text": "e"}]
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen({"hits": hits}, seen))
    n = _ns(_brain_hdr=lambda: {"H": "1"})
    r = m.try_fast_sistem(n, "kad istice local cert")
    req = seen[0][0]
    assert req[0] == "REQ" and req[1].startswith("http://brain.local/search?q=") and "k=4" in req[1]
    assert req[2] == {"H": "1"} and seen[0][1] == 6
    assert r["fastpath"] == "local-mem" and r["steps"] == 1
    assert "- line1 line2\n- " + "b" * 300 + "\n" in r["say"]
    assert r["say"].startswith("Iz zajednicke memorije")
    assert "ssh-keygen -L" in r["say"]


def test_local_mem_no_hits_falls_through(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen({"hits": []}))
    assert m.try_fast_sistem(_ns(), "efp cert") is None


def test_local_mem_search_error_falls_through(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    assert m.try_fast_sistem(_ns(), "sshca token") is None


def test_local_mem_needs_both_keywords(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    assert m.try_fast_sistem(_ns(), "local") is None
    assert m.try_fast_sistem(_ns(), "cert") is None


# ---------- HC news ----------

def test_hc_no_files_today(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = m.try_fast_sistem(_ns(), "hc novo danas")
    assert r["fastpath"] == "hc-news" and r["ok"]
    assert r["say"].startswith("HC status (stvarni podaci sa masine, %s):" % _socket.gethostname())
    assert "Nema HC fajlova izmijenjenih danas" in r["say"]


def test_hc_today_files_and_caps(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ws = tmp_path / "workspace"
    ws.mkdir()
    (ws / "gama_hc_daemon.py").write_text('_HC_CAPS = ["a", "b_1", "c"]\n')
    (ws / "gama_hc_core.py").write_text("x" * 2048)
    r = m.try_fast_sistem(_ns(), "human compute update")
    say = r["say"]
    assert "Danas izmijenjeno (mtime):" in say
    assert "gama_hc_daemon.py" in say and "gama_hc_core.py" in say and "2.0 KB" in say
    assert "Trenutno HC podrzava 3 komandi." in say


def test_hc_requires_second_keyword(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert m.try_fast_sistem(_ns(), "hc") is None


def test_hc_error_swallowed(monkeypatch):
    bad_time = types.SimpleNamespace(time=_boom, strftime=_time.strftime, localtime=_time.localtime)
    assert m.try_fast_sistem(_ns(time=bad_time), "hcd verzija") is None


# ---------- live seams / wrapper ----------

def test_live_seam_resolved_at_call_time():
    n = _ns()
    assert m.try_fast_sistem(n, "koji je link")["say"].endswith("**%s**" % LINK)
    n._gamacode_web_url = lambda: "NEW"
    assert m.try_fast_sistem(n, "koji je link")["say"].endswith("**NEW**")


def test_missing_dep_attribute_raises():
    n = _ns()
    del n.socket
    with pytest.raises(AttributeError):
        m.try_fast_sistem(n, "link")


def test_wrapper_delegates(monkeypatch):
    if getattr(g.try_fast_sistem, "__name__", "") != "try_fast_sistem":
        pytest.skip("external profile overrides try_fast_sistem")
    calls = []
    monkeypatch.setattr(g, "try_fast_sistem_core",
                        lambda h, t: calls.append((h, t)) or "SENTINEL")
    assert g.try_fast_sistem("hello") == "SENTINEL"
    assert calls == [(g, "hello")]


def test_wrapper_core_is_module_function():
    if getattr(g.try_fast_sistem, "__name__", "") != "try_fast_sistem":
        pytest.skip("external profile overrides try_fast_sistem")
    assert g.try_fast_sistem_core is m.try_fast_sistem


def test_harness_real_namespace_has_deps():
    for name in ("MCP_TOOLS", "PLUGINS", "PLUGIN_TOOLS", "TOOLS", "_MCPM", "_brain_hdr", "_brain_url",
                 "_fastcheck", "_fastpath_off", "_gamacode_web_url", "_mcp_is_mgr", "_profile",
                 "_re", "_typo_fix", "log", "os", "requests", "socket", "time"):
        assert hasattr(g, name), name
