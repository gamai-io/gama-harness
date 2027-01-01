"""Batch 109 extracted functions, group A: wrapper forwarding + package behavior (temp/fake only)."""
import inspect
import os
import re
import subprocess
import sys
import types
import urllib.parse
import urllib.request

import pytest

import gama_harness as GH
from gama_core.runtime.farm import _farm as farm_fn
from gama_core.mcp.mcp_oauth import _mcp_oauth as oauth_fn
from gama_core.fastpath.try_fast_files_count import try_fast_files_count as files_count_fn
from gama_core.llm.route_scope import _route_scope as route_scope_fn
from gama_core.text.lean_direct_qa import _lean_direct_qa as lean_fn
from gama_core.text.cli_contract import _cli_contract as cli_fn
from gama_core.tools.repo_loop_repo_dir import _repo_loop_repo_dir as repo_dir_fn
from gama_core.integrations.harbor_bridge_file_stats import _harbor_bridge_file_stats as hb_stats_fn
from gama_core.media.pdf_bytes_to_text import _pdf_bytes_to_text as pdf_fn
from gama_core.fastpath.try_fast_compare_prices import try_fast_compare_prices as compare_fn
from gama_core.web.cors_allow_origin import _cors_allow_origin as cors_fn
from gama_core.tools.repo_changed_test_files import _repo_changed_test_files as changed_fn


def H(**kw):
    """Fake harness namespace."""
    ns = types.SimpleNamespace(os=os, re=re, _re=re, urllib=urllib, subprocess=subprocess)
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


# ---------------------------------------------------------------- wrappers
def _spy(monkeypatch, attr):
    calls = []

    def spy(*a, **k):
        calls.append((a, k))
        return "SENTINEL"

    monkeypatch.setattr(GH, attr, spy)
    return calls


@pytest.mark.parametrize("wrapper,core,args", [
    ("_farm", "_farm_core", ({"action": "list"},)),
    ("_cli_contract", "_cli_contract_core", ("x",)),
    ("_lean_direct_qa", "_lean_direct_qa_core", ("x",)),
    ("try_fast_files_count", "try_fast_files_count_core", ("x",)),
    ("try_fast_compare_prices", "try_fast_compare_prices_core", ("x",)),
    ("_repo_changed_test_files", "_repo_changed_test_files_core", ("/r",)),
    ("_repo_loop_repo_dir", "_repo_loop_repo_dir_core", ("t", [])),
    ("_harbor_bridge_file_stats", "_harbor_bridge_file_stats_core", (["a"],)),
    ("_cors_allow_origin", "_cors_allow_origin_core", ("o", "h")),
])
def test_wrapper_forwards_module_as_harness(monkeypatch, wrapper, core, args):
    fn = getattr(GH, wrapper)
    if getattr(fn, "__name__", None) != wrapper:
        if GH._external_profile():
            pytest.skip("fastpath gate overrides try_fast_* wrapper in external profile")
        pytest.fail("unexpected wrapper override: %s" % wrapper)
    calls = _spy(monkeypatch, core)
    assert getattr(GH, wrapper)(*args) == "SENTINEL"
    ((a, k),) = calls
    assert a[0] is GH
    assert a[1:] == args
    assert k == {}


def test_wrapper_mcp_oauth_default_and_explicit(monkeypatch):
    calls = _spy(monkeypatch, "_mcp_oauth_core")
    assert GH._mcp_oauth() == "SENTINEL"
    assert calls[-1][0] == (GH,) and calls[-1][1] == {"args": None}
    GH._mcp_oauth({"action": "x"})
    assert calls[-1][1] == {"args": {"action": "x"}}


def test_wrapper_route_scope_default_method(monkeypatch):
    calls = _spy(monkeypatch, "_route_scope_core")
    GH._route_scope("/p")
    assert calls[-1][0] == (GH, "/p") and calls[-1][1] == {"method": "GET"}
    GH._route_scope("/p", "POST")
    assert calls[-1][1] == {"method": "POST"}


def test_wrapper_pdf_defaults(monkeypatch):
    calls = _spy(monkeypatch, "_pdf_bytes_to_text_core")
    GH._pdf_bytes_to_text(b"x")
    assert calls[-1][0] == (GH, b"x") and calls[-1][1] == {"limit": 6000, "min_chars": 40}
    GH._pdf_bytes_to_text(b"x", limit=5, min_chars=1)
    assert calls[-1][1] == {"limit": 5, "min_chars": 1}


def test_signatures_and_defaults():
    assert list(inspect.signature(route_scope_fn).parameters) == ["harness", "path", "method"]
    assert inspect.signature(route_scope_fn).parameters["method"].default == "GET"
    p = inspect.signature(pdf_fn).parameters
    assert list(p) == ["harness", "b", "limit", "min_chars"]
    assert p["limit"].default == 6000 and p["min_chars"].default == 40
    assert inspect.signature(oauth_fn).parameters["args"].default is None
    assert list(inspect.signature(repo_dir_fn).parameters) == ["harness", "text", "traj"]
    assert list(inspect.signature(cors_fn).parameters) == ["harness", "origin", "host"]


def test_real_harness_end_to_end_simple():
    assert GH._route_scope("/chat", "POST") == "chat"
    assert GH._cors_allow_origin("", "h") is None


# ---------------------------------------------------------------- farm
def _fake_farm(monkeypatch, **attrs):
    m = types.ModuleType("gama_farm")
    for k, v in attrs.items():
        setattr(m, k, v)
    monkeypatch.setitem(sys.modules, "gama_farm", m)
    return m


def test_farm_import_failure(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_farm", None)
    r = farm_fn(H(), {"action": "list"})
    assert r["ok"] is False and r["err"].startswith("gama_farm:")


def test_farm_list_default_and_non_dict(monkeypatch):
    _fake_farm(monkeypatch, list_personas=lambda: ["a", "b"])
    r = farm_fn(H(), None)
    assert r == {"ok": True, "action": "list", "count": 2, "personas": ["a", "b"]}


def test_farm_list_error(monkeypatch):
    def boom():
        raise RuntimeError("bad")

    _fake_farm(monkeypatch, list_personas=boom)
    r = farm_fn(H(), {"action": "LIST"})
    assert r["ok"] is False and "bad" in r["err"]


def test_farm_unknown_action_and_missing_task(monkeypatch):
    _fake_farm(monkeypatch)
    r = farm_fn(H(), {"action": "zzz"})
    assert r["ok"] is False and "Unknown action" in r["err"]
    r = farm_fn(H(), {"action": "run", "task": "  "})
    assert r["ok"] is False and r["action"] == "run"


def test_farm_run_timeout_clamp_and_model_override(monkeypatch):
    seen = {}

    def run(task, personas=None, timeout=None):
        seen.update(task=task, personas=personas, timeout=timeout, models=gf.resolve_models())
        return {"ok": True}

    gf = _fake_farm(monkeypatch, run=run, resolve_models=lambda: {"p1": "m1", "p2": "m2"})
    orig = gf.resolve_models
    r = farm_fn(H(), {"action": "run", "task": "t", "timeout": 9999, "model": "X", "personas": ["p1"]})
    assert r == {"ok": True, "action": "run"}
    assert seen["timeout"] == 300 and seen["models"] == {"p1": "X", "p2": "X"}
    assert seen["personas"] == ["p1"]
    assert gf.resolve_models is orig  # restored
    farm_fn(H(), {"action": "run", "task": "t", "timeout": 1})
    assert seen["timeout"] == 5 and seen["models"] == {"p1": "m1", "p2": "m2"}
    farm_fn(H(), {"action": "run", "task": "t", "timeout": "abc"})
    assert seen["timeout"] == 90


def test_farm_run_errors(monkeypatch):
    def run(*a, **k):
        raise ValueError("kaput")

    _fake_farm(monkeypatch, run=run, resolve_models=lambda: {})
    r = farm_fn(H(), {"action": "run", "task": "t"})
    assert r["ok"] is False and "kaput" in r["err"]
    _fake_farm(monkeypatch, run=lambda *a, **k: "notdict", resolve_models=lambda: {})
    r = farm_fn(H(), {"action": "run", "task": "t"})
    assert r["ok"] is False and "Unexpected" in r["err"]


# ---------------------------------------------------------------- mcp_oauth
class FakeMO(types.ModuleType):
    def __init__(self):
        super().__init__("gama_mcp_oauth")
        self.log = []

    def status(self, server=None):
        self.log.append(("status", server))
        return {"ok": True, "s": server}

    def start(self, srv):
        self.log.append(("start", srv))
        return {"ok": True}

    def complete(self, srv, code, state, **kw):
        self.log.append(("complete", srv, code, state, kw))
        return {"ok": True}

    def refresh(self, srv):
        self.log.append(("refresh", srv))
        return {"ok": True}

    def access_token(self, srv, force_refresh=False):
        self.log.append(("access_token", srv, force_refresh))

    def invalidate(self, srv, keep_refresh=True):
        self.log.append(("invalidate", srv, keep_refresh))
        return {"ok": True}


@pytest.fixture
def mo(monkeypatch):
    m = FakeMO()
    monkeypatch.setitem(sys.modules, "gama_mcp_oauth", m)
    return m


def test_oauth_status_default(mo):
    assert oauth_fn(H())["ok"] is True
    assert mo.log == [("status", None)]
    oauth_fn(H(), {"server": " s "})
    assert mo.log[-1] == ("status", "s")


@pytest.mark.parametrize("act", ["start", "complete", "refresh", "invalidate"])
def test_oauth_server_required(mo, act):
    r = oauth_fn(H(), {"action": act})
    assert r["ok"] is False and "server" in r["err"] and mo.log == []


def test_oauth_complete_paths(mo):
    r = oauth_fn(H(), {"action": "complete", "server": "s"})
    assert r["ok"] is False and "code" in r["err"]
    oauth_fn(H(), {"action": "complete", "server": "s", "code": "C", "state": "S"})
    assert mo.log[-1] == ("complete", "s", "C", "S", {})
    oauth_fn(H(), {"action": "complete", "server": "s", "error": "denied", "error_description": "d"})
    assert mo.log[-1] == ("complete", "s", "", "", {"error": "denied", "error_description": "d"})


def test_oauth_refresh_force_and_invalidate(mo):
    oauth_fn(H(), {"action": "refresh", "server": "s", "force": True})
    assert mo.log == [("access_token", "s", True), ("refresh", "s")]
    mo.log.clear()
    oauth_fn(H(), {"action": "refresh", "server": "s"})
    assert mo.log == [("refresh", "s")]
    oauth_fn(H(), {"action": "invalidate", "server": "s", "keep_refresh": False})
    assert mo.log[-1] == ("invalidate", "s", False)
    oauth_fn(H(), {"action": "invalidate", "server": "s"})
    assert mo.log[-1] == ("invalidate", "s", True)


def test_oauth_unknown_exception_and_import_error(mo, monkeypatch):
    r = oauth_fn(H(), {"action": "bogus"})
    assert r["ok"] is False and "unknown action" in r["err"]

    def boom(server=None):
        raise RuntimeError("x" * 500)

    mo.status = boom
    r = oauth_fn(H(), {})
    assert r["ok"] is False and r["err"].startswith("mcp_oauth status:") and len(r["err"]) < 260
    monkeypatch.setitem(sys.modules, "gama_mcp_oauth", None)
    assert oauth_fn(H())["ok"] is False


# ---------------------------------------------------------------- files_count
def test_files_count(tmp_path):
    (tmp_path / "a.py").write_text("")
    (tmp_path / "b.PY").write_text("")
    (tmp_path / "c.txt").write_text("")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "x.py").write_text("")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "d.py").write_text("")
    r = files_count_fn(H(), "koliko .py fajlova ima u %s" % tmp_path)
    assert r["ok"] and r["count"] == 3 and r["fastpath"] == "files_count"
    assert r["trajectory"][0]["args"]["ext"] == ".py"
    r = files_count_fn(H(), "koliko fajlova u %s?" % tmp_path)
    assert r["count"] == 4  # .git excluded


def test_files_count_negatives(tmp_path):
    assert files_count_fn(H(), None) is None
    assert files_count_fn(H(), "how many files in %s" % tmp_path) is None
    assert files_count_fn(H(), "koliko fajlova") is None
    assert files_count_fn(H(), "koliko fajlova u %s/nope" % tmp_path) is None


def test_files_count_more_than_eight_shows_ellipsis(tmp_path):
    for i in range(10):
        (tmp_path / ("f%02d.md" % i)).write_text("")
    r = files_count_fn(H(), "koliko .md fajlova u %s" % tmp_path)
    assert r["count"] == 10 and "…" in r["say"]


# ---------------------------------------------------------------- route_scope
def _rs(path, method="GET", ext=False):
    return route_scope_fn(H(_external_profile=lambda: ext), path, method)


def test_route_scope_get():
    assert _rs("/x") == "read"
    assert _rs("/stats?x=1") == "admin"
    assert _rs("/ADMIN/foo", "head") == "admin"
    assert _rs("/tokens/a", "OPTIONS") == "admin"
    assert _rs("/fleet/x") == "admin"
    assert _rs(None) == "read"


def test_route_scope_post_and_others():
    assert _rs("/chat", "POST") == "chat"
    assert _rs("/stream/abc", "POST") == "chat"
    assert _rs("/approve", "POST") == "approvals"
    assert _rs("/invite", "POST") == "admin"
    assert _rs("/job", "POST") == "write"
    assert _rs("/x", "PUT") == "write" and _rs("/x", "delete") == "write"
    assert _rs("/x", "TRACE") == "read"


def test_route_scope_external_profile():
    assert _rs("/file/save", "POST", ext=False) == "write"
    assert _rs("/file/save", "POST", ext=True) == "admin"
    assert _rs("/mcp/call", "POST", ext=True) == "admin"


# ---------------------------------------------------------------- lean_direct_qa
@pytest.fixture
def plan(monkeypatch):
    m = types.ModuleType("gama_turnplan")
    m.result = {"kind": "chat"}
    m.classify = lambda t: m.result
    monkeypatch.setitem(sys.modules, "gama_turnplan", m)
    return m


def test_lean_positive(plan):
    assert lean_fn(H(), "Kako radi fotosinteza?") is True
    assert lean_fn(H(), "what is the capital of France") is True
    assert lean_fn(H(), "napravi nesto bez alata") is True


@pytest.mark.parametrize("t", [
    "", None, "x" * 901, "Objasni fajl a", "Objasni ```x```", "what is /etc", "explain main.py",
    "nastavi", "Continue please", "random statement", "Explain the class",
])
def test_lean_negative(plan, t):
    assert lean_fn(H(), t) is False


def test_lean_env_disable_and_plan(plan, monkeypatch):
    monkeypatch.setenv("GAMA_LEAN_DIRECT_QA", "off")
    assert lean_fn(H(), "what is love") is False
    monkeypatch.delenv("GAMA_LEAN_DIRECT_QA")
    plan.result = {"kind": "research"}
    assert lean_fn(H(), "what is love") is False
    plan.result = {"kind": "chat", "artifact": "code"}
    assert lean_fn(H(), "what is love") is False


def test_lean_plan_failure_ignored(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_turnplan", None)
    assert lean_fn(H(), "what is love") is True


def test_lean_bad_harness_raises_attr_error():
    with pytest.raises(AttributeError):
        lean_fn(types.SimpleNamespace(), "x")


# ---------------------------------------------------------------- cli_contract
def _mk_cli(tmp_path):
    (tmp_path / "wc").mkdir()
    (tmp_path / "in.txt").write_text("a b")
    return tmp_path


def test_cli_contract_ok(tmp_path):
    d = _mk_cli(tmp_path)
    inp = d / "in.txt"
    txt = "Projekat u %s. Pokreni python3 -m wc %s --top 3 i vrati samo validan JSON." % (d, inp)
    r = cli_fn(H(), txt)
    assert r["mod"] == "wc" and r["n"] == 3 and r["cwd"] == str(d)
    assert r["args"] == ["python3", "-m", "wc", os.path.realpath(str(inp)), "--top", "3"]
    assert r["cmd"].startswith("python3 -m wc ")


def test_cli_contract_module_file(tmp_path):
    (tmp_path / "wc2.py").write_text("")
    (tmp_path / "i.txt").write_text("")
    r = cli_fn(H(), "in %s: python -m wc2 %s/i.txt --top 1 only json" % (tmp_path, tmp_path))
    assert r and r["mod"] == "wc2"


def test_cli_contract_negatives(tmp_path):
    d = _mk_cli(tmp_path)
    inp = d / "in.txt"
    assert cli_fn(H(), None) is None
    assert cli_fn(H(), "python3 -m wc %s --top 3" % inp) is None  # no JSON phrase
    assert cli_fn(H(), "%s python3 -m wc %s --top x only json" % (d, inp)) is None
    assert cli_fn(H(), "%s python3 -m pytest %s --top 3 only json" % (d, inp)) is None
    assert cli_fn(H(), "%s python3 -m wc %s/missing --top 3 only json" % (d, d)) is None
    assert cli_fn(H(), "python3 -m nomod %s --top 3 only json" % inp) is None


# ---------------------------------------------------------------- repo_loop_repo_dir
def _git(repo, *a):
    subprocess.run(["git", "-C", str(repo)] + list(a), check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "proj"
    r.mkdir()
    try:
        _git(r, "init", "-q")
    except Exception:
        pytest.skip("git unavailable")
    return r


def test_repo_dir_from_text(repo):
    (repo / "src").mkdir()
    got = repo_dir_fn(H(), "fix bug in %s/src/mod.py" % repo, [])
    assert os.path.realpath(got) == os.path.realpath(str(repo))


def test_repo_dir_from_traj(repo):
    (repo / "pkg").mkdir()
    traj = [{"args": {"path": str(repo / "pkg" / "f.py")}}, "junk", {"args": None}]
    got = repo_dir_fn(H(), "no paths here", traj)
    assert os.path.realpath(got) == os.path.realpath(str(repo))
    got = repo_dir_fn(H(), "", [{"args": {"cwd": str(repo)}}])
    assert os.path.realpath(got) == os.path.realpath(str(repo))


def test_repo_dir_negatives():
    assert repo_dir_fn(H(), "", []) == ""
    assert repo_dir_fn(H(), None, None) == ""
    assert repo_dir_fn(H(), "look at /tmp/zzznonexist/a", []) == ""
    with pytest.raises(AttributeError):
        repo_dir_fn(types.SimpleNamespace(), "x", [])


# ---------------------------------------------------------------- harbor_bridge_file_stats
def _no_call(*a):
    pytest.fail("bridge must not be called")


def test_hb_stats_inactive_and_empty():
    assert hb_stats_fn(H(_harbor_bridge_active=lambda: False, _harbor_bridge_call=_no_call), ["a"]) is None
    h = H(_harbor_bridge_active=lambda: True, _harbor_bridge_call=_no_call)
    assert hb_stats_fn(h, []) == {}
    assert hb_stats_fn(h, [None, ""]) == {}


def test_hb_stats_parse():
    calls = []

    def call(op, payload):
        calls.append((op, payload))
        return {"output": "GAMA_G:/a b:12\nGAMA_M:/c\nGAMA_G:/d:zz\nnoise"}

    h = H(_harbor_bridge_active=lambda: True, _harbor_bridge_call=call)
    r = hb_stats_fn(h, ["/a b", "/c", "/d", "/e"])
    assert r == {"/a b": 12, "/c": None, "/d": 0, "/e": None}
    assert len(calls) == 1
    assert calls[0][0] == "run" and "'/a b'" in calls[0][1]["cmd"] and calls[0][1]["timeout"] == 5


@pytest.mark.parametrize("resp", [None, "str", {"ok": False}, {"output": "garbage"}, {"out": ""}])
def test_hb_stats_bad_responses(resp):
    h = H(_harbor_bridge_active=lambda: True, _harbor_bridge_call=lambda *a: resp)
    assert hb_stats_fn(h, ["/a"]) == {}


def test_hb_stats_out_key_and_exception():
    h = H(_harbor_bridge_active=lambda: True, _harbor_bridge_call=lambda *a: {"out": "GAMA_G:/a:5"})
    assert hb_stats_fn(h, ["/a"]) == {"/a": 5}

    def boom(*a):
        raise RuntimeError("x")

    h = H(_harbor_bridge_active=lambda: True, _harbor_bridge_call=boom)
    assert hb_stats_fn(h, ["/a"]) == {}


# ---------------------------------------------------------------- pdf_bytes_to_text
def _no_pdftotext(monkeypatch):
    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: types.SimpleNamespace(returncode=1, stdout=b""))


def test_pdf_empty():
    assert pdf_fn(H(), b"") == ""
    assert pdf_fn(H(), None) == ""


def test_pdf_garbage_returns_empty(monkeypatch):
    _no_pdftotext(monkeypatch)
    monkeypatch.setitem(sys.modules, "pypdf", None)
    monkeypatch.setitem(sys.modules, "PyPDF2", None)
    assert pdf_fn(H(), b"not a pdf") == ""


def test_pdf_pypdf_fake_and_limits(monkeypatch):
    class Pg:
        def __init__(self, t):
            self.t = t

        def extract_text(self):
            return self.t

    class Reader:
        def __init__(self, f):
            self.pages = [Pg("Hello   world\t\t x" + "y" * 100), Pg(None), Pg("\n\n\nsecond")]

    fake = types.ModuleType("pypdf")
    fake.PdfReader = Reader
    monkeypatch.setitem(sys.modules, "pypdf", fake)
    _no_pdftotext(monkeypatch)
    t = pdf_fn(H(), b"%PDF-fake")
    assert t.startswith("Hello world x") and "\nsecond" in t and "  " not in t
    assert len(pdf_fn(H(), b"%PDF-fake", limit=10)) == 10
    assert pdf_fn(H(), b"%PDF-fake", min_chars=10000) == ""


def test_pdf_pdftotext_path(monkeypatch):
    out = ("word " * 60).encode()
    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=out))
    t = pdf_fn(H(), b"%PDF")
    assert t.startswith("word word") and len(t) == len(out.decode().strip())


# ---------------------------------------------------------------- compare_prices
ROWS = {
    "xhd211": [("XHD211", "Item A", 10.0, 12.5, None, 3)],
    "xhd113": [("XHD113", "Item B", 8.0, 9.0, None, 0)],
    "same1": [("SAME1", "S", 1.0, 5.0, None, 1)],
    "same2": [("SAME2", "S", 1.0, 5.0, None, 1)],
}


def _cp_h():
    return H(_artikal_full=lambda s: ROWS.get(s))


def test_compare_prices_diff():
    r = compare_fn(_cp_h(), "uporedi cijene XHD211 i XHD113")
    assert r["ok"] and r["fastpath"] == "compare_prices" and r["engine"] == "db"
    assert "| XHD211 | Item A | 10.00 | 12.50 | 3 |" in r["say"]
    assert "Najjeftiniji MPC:** XHD113 (9.00)" in r["say"] and "razlika **3.50 KM**" in r["say"]
    assert [e["sku"] for e in r["evidence_sources"]] == ["XHD211", "XHD113"]


def test_compare_prices_equal_price():
    h = H(_artikal_full=lambda s: [("AB12", "S", 1.0, 5.0, None, 1)] if s in ("ab12", "cd34") else None)
    r = compare_fn(h, "poredi cijene AB12 i CD34")
    assert r and "MPC je isti" in r["say"] and "5.00" in r["say"]


def test_compare_prices_negatives():
    assert compare_fn(_cp_h(), None) is None
    assert compare_fn(_cp_h(), "hello XHD211 XHD113") is None  # no keyword
    assert compare_fn(_cp_h(), "uporedi cijene XHD211") is None  # one sku
    assert compare_fn(_cp_h(), "uporedi cijene XHD211 i NOPE99") is None  # one row found

    def boom(s):
        raise RuntimeError("x")

    assert compare_fn(H(_artikal_full=boom), "uporedi XHD211 XHD113") is None


# ---------------------------------------------------------------- cors
@pytest.fixture
def noenv(monkeypatch):
    monkeypatch.delenv("GAMA_CORS_ORIGINS", raising=False)


def cors(o, h):
    return cors_fn(H(), o, h)


def test_cors_same_origin(noenv):
    assert cors("http://h:7125", "h:7125") == "http://h:7125"
    assert cors("http://h:80", "h") == "http://h:80"
    assert cors("https://h", "h:443") == "https://h"
    assert cors("http://H:7125/", "h:7125") == "http://H:7125/"


@pytest.mark.parametrize("o", [
    None, "", "null", "NULL", "x" * 600, "ftp://h", "http://", "http://u@h", "http://h/path",
    "http://h?q=1", "http://h#f", "http://evil.com",
])
def test_cors_rejected(noenv, o):
    assert cors(o, "h") is None


def test_cors_env_allowlist(monkeypatch):
    monkeypatch.setenv("GAMA_CORS_ORIGINS", "https://a.com/, http://B.com ,")
    assert cors("https://a.com", "h") == "https://a.com"
    assert cors("http://b.com", "h") == "http://b.com"
    assert cors("https://c.com", "h") is None
    assert cors("https://a.com:8443", "h") is None


def test_cors_no_host(noenv):
    assert cors("http://h", None) is None


# ---------------------------------------------------------------- repo_changed_test_files
def _commit(repo):
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
         "commit", "-q", "-m", "i")


def test_changed_files_finds_tests(repo):
    (repo / "pkg").mkdir()
    (repo / "tests").mkdir()
    (repo / "pkg" / "mod.py").write_text("x=1\n")
    (repo / "pkg" / "other.py").write_text("x=1\n")
    (repo / "tests" / "test_mod.py").write_text("")
    (repo / "pkg" / "test_other.py").write_text("")
    _commit(repo)
    (repo / "pkg" / "mod.py").write_text("x=2\n")
    (repo / "pkg" / "other.py").write_text("x=2\n")
    r = changed_fn(H(), str(repo))
    assert "tests/test_mod.py" in r and "pkg/test_other.py" in r
    assert len(r) <= 3 and len(set(r)) == len(r)


def test_changed_files_no_changes_and_negatives(repo, tmp_path):
    (repo / "a.py").write_text("")
    _commit(repo)
    assert changed_fn(H(), str(repo)) == []
    assert changed_fn(H(), "") == []
    assert changed_fn(H(), None) == []
    assert changed_fn(H(), str(tmp_path / "nonexist")) == []
    with pytest.raises(AttributeError):
        changed_fn(types.SimpleNamespace(), str(repo))


def test_changed_files_not_a_repo(tmp_path):
    d = tmp_path / "plain"
    d.mkdir()
    assert changed_fn(H(), str(d)) == []
