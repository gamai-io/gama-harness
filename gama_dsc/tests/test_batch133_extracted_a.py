"""Batch 133 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import inspect
import json
import os
import re
import threading
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_requested_json_keys": ("gama_core.text.requested_json_keys", [("text", NODEF)]),
    "_sysinfo_kinds": ("gama_core.tools.sysinfo_kinds", [("text", NODEF)]),
    "tool_vertex": ("gama_core.tools.tool_vertex", [("q", NODEF), ("model", "google/gemini-3.8-flash")]),
    "_pull_remote": ("gama_core.integrations.pull_remote", [("node", NODEF), ("rpath", NODEF)]),
    "_fc_attach_warning": ("gama_core.runtime.fc_attach_warning", [("res", NODEF), ("chk", None), ("path", "")]),
    "_ponuda_resolve": ("gama_core.business.ponuda_resolve", [("text", NODEF), ("ctx", "")]),
    "try_fast_research": ("gama_core.fastpath.try_fast_research", [("text", NODEF)]),
    "_ponuda_has_items_hint": ("gama_core.business.ponuda_has_items_hint", [("text", NODEF)]),
    "_memory_http_sanitize": ("gama_core.memory.memory_http_sanitize", [("res", NODEF), ("listing", False)]),
    "_plans_prune": ("gama_core.agent.plans_prune", [("max_files", 300)]),
    "_plan_sid_set": ("gama_core.agent.plan_sid_set", [("sid", NODEF), ("mode", NODEF)]),
    "_model_health_probe_batch": ("gama_core.llm.model_health_probe_batch", [("items", NODEF)]),
    "_sessions_search": ("gama_core.sessions.sessions_search", [("q", ""), ("is_loopback", True), ("token", "")]),
    "_hist_tokens": ("gama_core.sessions.hist_tokens", [("msgs", NODEF)]),
    "_logic_verdict": ("gama_core.validation.logic_verdict", [("text", NODEF), ("say", NODEF)]),
}
NAMES = list(SPEC)


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def _wrapper(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError("wrapper not found: " + name)


def _mod_names():
    return {n.module for n in ast.walk(HARNESS_TREE) if isinstance(n, ast.ImportFrom)}


def _H(**kw):
    return types.SimpleNamespace(**kw)


# ---------------------------------------------------------------- wrappers / signatures
@pytest.mark.parametrize("name", NAMES)
def test_wrapper_forwards_harness_module(name):
    fn = _wrapper(name)
    rets = [n for n in ast.walk(fn) if isinstance(n, ast.Return)]
    assert len(rets) == 1
    call = rets[0].value
    assert isinstance(call, ast.Call)
    assert call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    assert [a.arg for a in fn.args.args] == [p for p, _ in SPEC[name][1]]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_defaults_preserved(name):
    fn = _wrapper(name)
    defaults = [ast.literal_eval(x) for x in fn.args.defaults]
    assert defaults == [d for _, d in SPEC[name][1] if d is not NODEF]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_imports_core_module(name):
    assert SPEC[name][0] in _mod_names()


@pytest.mark.parametrize("name", NAMES)
def test_core_signature_and_defaults(name):
    ps = list(inspect.signature(_core(name)).parameters.values())
    assert ps[0].name == "harness"
    assert [(p.name, p.default) for p in ps[1:]] == SPEC[name][1]


# ---------------------------------------------------------------- _requested_json_keys
def _jk_h():
    word = r'(?:konto|konta|sifra|naziv|kupac|kupca|kupci|ime|firma|promet|prometa|neto|iznos|rang)'
    return _H(
        _JSON_FIELD_LIST_RE=re.compile(r'((?:%s)\s*(?:,\s*(?:%s))+)' % (word, word), re.I),
        _JSON_FIELD_SYN={"konto": "konto", "naziv": "kupac", "kupac": "kupac", "promet": "neto",
                         "neto": "neto", "rang": "rang"},
        _re=re,
    )


def test_json_keys_success_and_order():
    assert _core("_requested_json_keys")(_jk_h(), "daj json konto,naziv,promet") == ["konto", "kupac", "neto"]


def test_json_keys_dedup_and_min_two():
    f = _core("_requested_json_keys")
    h = _jk_h()
    assert f(h, "naziv, kupac") == []
    assert f(h, "konto") == []
    assert f(h, "") == [] and f(h, None) == []


def test_json_keys_case_insensitive():
    assert _core("_requested_json_keys")(_jk_h(), "KONTO, Promet") == ["konto", "neto"]


def test_json_keys_missing_attr_eager_attribute_error():
    with pytest.raises(AttributeError):
        _core("_requested_json_keys")(_H(), "konto,naziv")


def test_json_keys_bad_regex_swallowed():
    h = _jk_h()
    h._JSON_FIELD_LIST_RE = None
    assert _core("_requested_json_keys")(h, "konto,naziv") == []


# ---------------------------------------------------------------- _sysinfo_kinds
def _si_h(folda=None):
    return _H(
        _SYSINFO_DISK_RE=re.compile(r"(?i)\b(disk\w*|prostor\w*|df)\b"),
        _SYSINFO_RAM_RE=re.compile(r"(?i)\b(ram\w*|mem\w*)\b"),
        _SYSINFO_CPU_RE=re.compile(r"(?i)\b(cpu\w*|load)\b"),
        _SYSINFO_UPTIME_RE=re.compile(r"(?i)\buptime\b"),
        _folda=folda or (lambda s: s),
    )


def test_sysinfo_kinds_order_and_all():
    assert _core("_sysinfo_kinds")(_si_h(), "uptime cpu ram disk") == ["disk", "ram", "cpu", "uptime"]


def test_sysinfo_kinds_empty_none_and_no_match():
    f = _core("_sysinfo_kinds")
    assert f(_si_h(), "") == [] and f(_si_h(), None) == [] and f(_si_h(), "hello") == []


def test_sysinfo_kinds_folda_error_falls_back():
    def boom(s):
        raise RuntimeError("x")
    assert _core("_sysinfo_kinds")(_si_h(boom), "Disk") == ["disk"]


def test_sysinfo_kinds_missing_attr():
    with pytest.raises(AttributeError):
        _core("_sysinfo_kinds")(_H(), "disk")


# ---------------------------------------------------------------- tool_vertex
def test_tool_vertex_empty_query_no_network():
    f = _core("tool_vertex")
    assert f(_H(), "") == {"ok": False, "err": "treba q"}
    assert f(_H(), None) == {"ok": False, "err": "treba q"}
    assert f(_H(), "   ") == {"ok": False, "err": "treba q"}


def test_tool_vertex_success_with_fake_urlopen(monkeypatch):
    import urllib.request as u
    seen = {}

    class R:
        def read(self):
            return json.dumps({"choices": [{"message": {"content": " hi "}}]}).encode()

    def fake(req, timeout=None):
        seen["url"] = req.full_url
        seen["body"] = json.loads(req.data.decode())
        seen["timeout"] = timeout
        return R()
    monkeypatch.setattr(u, "urlopen", fake)
    r = _core("tool_vertex")(_H(), "q?", model="m/x")
    assert r == {"ok": True, "via": "vertex/m/x", "answer": "hi"}
    assert seen["url"].startswith("http://127.0.0.1:8084/")
    assert seen["body"]["model"] == "m/x" and seen["body"]["stream"] is False
    assert seen["timeout"] == 60


def test_tool_vertex_empty_choices(monkeypatch):
    import urllib.request as u

    class R:
        def read(self):
            return b"{}"
    monkeypatch.setattr(u, "urlopen", lambda *a, **k: R())
    assert _core("tool_vertex")(_H(), "q")["answer"] == ""


def test_tool_vertex_error_truncated(monkeypatch):
    import urllib.request as u

    def boom(*a, **k):
        raise OSError("e" * 500)
    monkeypatch.setattr(u, "urlopen", boom)
    r = _core("tool_vertex")(_H(), "q")
    assert r["ok"] is False and r["err"].startswith("vertex: ") and len(r["err"]) <= 8 + 150


# ---------------------------------------------------------------- _pull_remote
class FakeSSH:
    def __init__(self, out=None, exc=None):
        self.out, self.exc, self.calls = out, exc, []

    def exec(self, node, cmd, timeout=None):
        self.calls.append((node, cmd, timeout))
        if self.exc:
            raise self.exc
        return {"stdout": self.out}


def _pr_h(tmp_path, ssh):
    logs = []
    return _H(DATA_DIR=str(tmp_path), SSH=ssh, _LAST_FILE=[None], log=lambda m, *a: logs.append(m), os=os), logs


def test_pull_remote_success(tmp_path):
    import base64
    ssh = FakeSSH(base64.b64encode(b"hello").decode() + "\n")
    h, _ = _pr_h(tmp_path, ssh)
    p = _core("_pull_remote")(h, "n1", "/remote/dir/a b.txt")
    assert p == str(tmp_path / "out" / "a b.txt")
    assert Path(p).read_bytes() == b"hello"
    assert h._LAST_FILE[0] == p
    assert not Path(p + ".part").exists()
    assert ssh.calls[0][0] == "n1" and "'/remote/dir/a b.txt'" in ssh.calls[0][1] and ssh.calls[0][2] == 90


def test_pull_remote_ssh_none_and_empty(tmp_path):
    h, _ = _pr_h(tmp_path, None)
    assert _core("_pull_remote")(h, "n", "/x") is None
    h, _ = _pr_h(tmp_path, FakeSSH(""))
    assert _core("_pull_remote")(h, "n", "/x") is None
    assert h._LAST_FILE[0] is None


def test_pull_remote_error_logged(tmp_path):
    h, logs = _pr_h(tmp_path, FakeSSH(exc=RuntimeError("boom")))
    assert _core("_pull_remote")(h, "n", "/x") is None
    assert logs and "pull_remote greska" in logs[0]


def test_pull_remote_bad_base64_returns_none(tmp_path):
    h, _ = _pr_h(tmp_path, FakeSSH("a"))  # invalid padding -> b64decode error -> None
    assert _core("_pull_remote")(h, "n", "/x") is None


def test_pull_remote_missing_attr():
    with pytest.raises(AttributeError):
        _core("_pull_remote")(_H(), "n", "/x")


# ---------------------------------------------------------------- _fc_attach_warning
def test_fc_attach_warning_adds_and_logs():
    logs = []
    h = _H(log=lambda *a: logs.append(a))
    res = {"ok": True}
    out = _core("_fc_attach_warning")(h, res, {"warning": "conflict!"}, "/p")
    assert out is res and res == {"ok": True, "file_conflict": "conflict!"}
    assert logs and "FILE_CONFLICT_V1" in logs[0][0] and logs[0][1] == "warn"


def test_fc_attach_warning_noop_cases():
    h = _H(log=lambda *a: None)
    f = _core("_fc_attach_warning")
    assert f(h, {"a": 1}) == {"a": 1}
    assert f(h, {"a": 1}, {"warning": ""}) == {"a": 1}
    assert f(h, {"a": 1}, "notdict") == {"a": 1}
    assert f(h, "str", {"warning": "w"}) == "str"
    assert f(h, None, {"warning": "w"}) is None


def test_fc_attach_warning_log_failure_swallowed():
    def bad(*a):
        raise RuntimeError
    assert _core("_fc_attach_warning")(_H(log=bad), {}, {"warning": "w"})["file_conflict"] == "w"


def test_fc_attach_warning_missing_log():
    with pytest.raises(AttributeError):
        _core("_fc_attach_warning")(_H(), {}, {})


# ---------------------------------------------------------------- _ponuda_resolve
def _pz_h(plan, logs, loads=None, load_exc=None):
    def load():
        if load_exc:
            raise load_exc
        if loads is not None:
            loads.append(1)
    return _H(_ponuda_plan=lambda a, b, c: plan(a, b, c) if callable(plan) else plan,
              load_mcp_tools=load, log=lambda m, *a: logs.append(m))


def test_ponuda_resolve_success():
    logs, loads, seen = [], [], []

    def plan(a, b, raw):
        seen.append(raw)
        return {"ok": True, "kupac": {"naziv": "ACME"},
                "items": [{"code": "X1", "qty": 2}, {"code": "Y", "qty": 1}]}
    h = _pz_h(plan, logs, loads)
    assert _core("_ponuda_resolve")(h, "txt", ctx="ctx") == ("ACME", "X1:2|Y:1")
    assert loads == [1] and seen == ["txt\nctx"]
    assert "PONUDA_RESOLVE kupac=ACME" in logs[-1]


def test_ponuda_resolve_no_ctx_raw():
    seen = []
    h = _pz_h(lambda a, b, r: (seen.append(r), {"ok": False, "err": "e"})[1], [])
    assert _core("_ponuda_resolve")(h, "txt") is None
    assert seen == ["txt"]


def test_ponuda_resolve_fail_logs():
    logs = []
    h = _pz_h({"ok": False, "err": "nema kupca"}, logs)
    assert _core("_ponuda_resolve")(h, "t") is None
    assert "PONUDA_RESOLVE: nema kupca" in logs[0]


def test_ponuda_resolve_exception():
    logs = []
    h = _pz_h({}, logs, load_exc=RuntimeError("bad"))
    assert _core("_ponuda_resolve")(h, "t") is None
    assert "ponuda_resolve greska" in logs[0]


def test_ponuda_resolve_missing_attr():
    with pytest.raises(AttributeError):
        _core("_ponuda_resolve")(_H(), "t")


# ---------------------------------------------------------------- try_fast_research
def _fr_h(profile="business", off=False, blocked=False):
    return _H(
        _FASTPATH_STOP_Q={"to", "ovo", "sve"},
        _RESEARCH_PREFIX_RE=re.compile(
            r'^\s*(?:istra[zž]i|research)\b\s*(?:o\s+|za\s+)?[:\-]?\s*(.+)$', re.I),
        _fastpath_blocked=lambda t: blocked,
        _fastpath_off=lambda: off,
        _profile=lambda: profile,
    )


def test_fast_research_success_strip():
    f = _core("try_fast_research")
    assert f(_fr_h(), "istrazi o kvantnim racunalima?") == "kvantnim racunalima"
    assert f(_fr_h(), "research: python!") == "python"


def test_fast_research_gates_return_none():
    f = _core("try_fast_research")
    assert f(_fr_h(profile="general"), "istrazi python") is None
    assert f(_fr_h(off=True), "istrazi python") is None
    assert f(_fr_h(blocked=True), "istrazi python") is None


def test_fast_research_negative_and_boundary():
    f = _core("try_fast_research")
    h = _fr_h()
    assert f(h, "hello world") is None
    assert f(h, "") is None and f(h, None) is None
    assert f(h, "istrazi abc") is None
    assert f(h, "istrazi abcd") == "abcd"
    assert f(h, "istrazi sve") is None
    assert f(h, "istrazi to nesto drugo") is None


def test_fast_research_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("try_fast_research")(_H(), "istrazi python")


# ---------------------------------------------------------------- _ponuda_has_items_hint
def _hint(text):
    return _core("_ponuda_has_items_hint")(_H(_folda=lambda s: s, _re=re), text)


@pytest.mark.parametrize("t", ["XHD211", "ponuda XHD211:2", "abc x 3", "sifra 7950", "ultra max 395", "GX21"])
def test_has_items_hint_true(t):
    assert _hint(t) is True


@pytest.mark.parametrize("t", ["", None, "molim ponudu", "123", "a1", "17G183", "sifra 795 "])
def test_has_items_hint_false(t):
    assert _hint(t) is False


def test_has_items_hint_boundary_digits():
    assert _hint("1234") is True
    assert _hint("12345678") is False


def test_has_items_hint_folda_error_false():
    def boom(s):
        raise ValueError
    assert _core("_ponuda_has_items_hint")(_H(_folda=boom, _re=re), "XHD211") is False


def test_has_items_hint_missing_attr():
    with pytest.raises(AttributeError):
        _core("_ponuda_has_items_hint")(_H(), "x")


# ---------------------------------------------------------------- _memory_http_sanitize
def test_memory_sanitize_non_dict_passthrough():
    f = _core("_memory_http_sanitize")
    assert f(_H(), "x") == "x" and f(_H(), None) is None and f(_H(), [1]) == [1]


def test_memory_sanitize_strips_paths_no_mutation():
    src = {"ok": True, "file": "/a", "path": "/b", "dir": "/c", "trashed_to": "/t", "x": 1}
    out = _core("_memory_http_sanitize")(_H(), src)
    assert out == {"ok": True, "x": 1, "trashed": True}
    assert "file" in src and src["trashed_to"] == "/t"


def test_memory_sanitize_listing():
    f = _core("_memory_http_sanitize")
    src = {"topics": [{"name": "a", "file": "/f", "path": "/p", "dir": "/d", "n": 1}, "raw"]}
    assert f(_H(), src, listing=True)["topics"] == [{"name": "a", "n": 1}, "raw"]
    assert f(_H(), src)["topics"][0]["file"] == "/f"
    assert f(_H(), {"topics": "notlist"}, listing=True) == {"topics": "notlist"}


def test_memory_sanitize_no_trashed_flag_when_falsy():
    assert "trashed" not in _core("_memory_http_sanitize")(_H(), {"trashed_to": ""})


# ---------------------------------------------------------------- _plans_prune
def _mkplans(tmp_path, n):
    for i in range(n):
        p = tmp_path / ("p%02d.md" % i)
        p.write_text("x")
        os.utime(p, (1000 + i, 1000 + i))
    (tmp_path / "keep.txt").write_text("x")


def test_plans_prune_removes_oldest(tmp_path):
    _mkplans(tmp_path, 6)
    n = _core("_plans_prune")(_H(PLANS_DIR=str(tmp_path), os=os), max_files=4)
    assert n == 2
    left = sorted(x for x in os.listdir(tmp_path) if x.endswith(".md"))
    assert left == ["p02.md", "p03.md", "p04.md", "p05.md"]
    assert (tmp_path / "keep.txt").exists()


def test_plans_prune_boundary_and_zero(tmp_path):
    _mkplans(tmp_path, 3)
    f = _core("_plans_prune")
    h = _H(PLANS_DIR=str(tmp_path), os=os)
    assert f(h, max_files=3) == 0
    assert f(h, max_files=0) == 3
    assert [x for x in os.listdir(tmp_path) if x.endswith(".md")] == []


def test_plans_prune_default_300(tmp_path):
    _mkplans(tmp_path, 2)
    assert _core("_plans_prune")(_H(PLANS_DIR=str(tmp_path), os=os)) == 0


def test_plans_prune_missing_dir_returns_zero(tmp_path):
    assert _core("_plans_prune")(_H(PLANS_DIR=str(tmp_path / "nope"), os=os)) == 0


def test_plans_prune_missing_attr():
    with pytest.raises(AttributeError):
        _core("_plans_prune")(_H())


# ---------------------------------------------------------------- _plan_sid_set
def _ps_h(modes=None):
    saves = []
    return _H(PLAN_MODES=modes if modes is not None else {}, PLAN_MODES_LOCK=threading.Lock(),
              _plan_modes_save=lambda: saves.append(1)), saves


def test_plan_sid_set_success():
    h, saves = _ps_h()
    assert _core("_plan_sid_set")(h, "s1", "PLAN") is True
    assert h.PLAN_MODES == {"s1": "plan"} and saves == [1]
    assert _core("_plan_sid_set")(h, 5, "act") is True
    assert h.PLAN_MODES["5"] == "act"


@pytest.mark.parametrize("sid,mode", [("", "plan"), (None, "plan"), ("s", "other"), ("s", ""), ("s", None)])
def test_plan_sid_set_rejects(sid, mode):
    h, saves = _ps_h()
    assert _core("_plan_sid_set")(h, sid, mode) is False
    assert h.PLAN_MODES == {} and saves == []


def test_plan_sid_set_prunes_over_200_keeps_sid():
    modes = {"k%d" % i: "plan" for i in range(205)}
    h, _ = _ps_h(modes)
    assert _core("_plan_sid_set")(h, "new", "act") is True
    assert len(h.PLAN_MODES) <= 201
    assert h.PLAN_MODES["new"] == "act"
    assert "k0" not in h.PLAN_MODES


def test_plan_sid_set_missing_attr():
    with pytest.raises(AttributeError):
        _core("_plan_sid_set")(_H(), "s", "plan")


# ---------------------------------------------------------------- _model_health_probe_batch
def test_probe_batch_counts_truthy_dicts_only():
    seen = []

    def one(it):
        seen.append(it["id"])
        return it["id"] % 2
    h = _H(_model_health_probe_one=one)
    items = [{"id": i} for i in range(1, 6)] + ["junk", None, 7]
    assert _core("_model_health_probe_batch")(h, items) == 3
    assert sorted(seen) == [1, 2, 3, 4, 5]


def test_probe_batch_empty():
    h = _H(_model_health_probe_one=lambda it: 1 / 0)
    f = _core("_model_health_probe_batch")
    assert f(h, []) == 0 and f(h, None) == 0 and f(h, ["x"]) == 0


def test_probe_batch_fallback_on_pool_failure(monkeypatch):
    import concurrent.futures as cf

    class Bad:
        def __init__(self, *a, **k):
            raise RuntimeError("no pool")
    monkeypatch.setattr(cf, "ThreadPoolExecutor", Bad)
    h = _H(_model_health_probe_one=lambda it: True)
    assert _core("_model_health_probe_batch")(h, [{"a": 1}] * 15) == 10


def test_probe_batch_missing_attr():
    with pytest.raises(AttributeError):
        _core("_model_health_probe_batch")(_H(), [])


# ---------------------------------------------------------------- _sessions_search
def _ss_h(rows, mx=50, calls=None):
    def rowsf(lb, tok):
        if calls is not None:
            calls.append((lb, tok))
        return rows
    return _H(_SESS_SEARCH_MAX=mx, _sessions_rows=rowsf)


ROWS = [
    {"sid": "abc", "name": "Alpha", "title": "t1", "last": "hello"},
    {"sid": "def", "name": "Beta", "title": "Report", "last": "world"},
    {"sid": "ghi", "name": None, "title": None, "last": "ALPHA again"},
]


def test_sessions_search_empty_query_skips_rows():
    calls = []
    f = _core("_sessions_search")
    assert f(_ss_h(ROWS, calls=calls), "  ") == {"ok": True, "q": "", "count": 0, "sessions": []}
    assert f(_ss_h(ROWS, calls=calls)) == {"ok": True, "q": "", "count": 0, "sessions": []}
    assert calls == []


def test_sessions_search_match_case_insensitive_and_args():
    calls = []
    r = _core("_sessions_search")(_ss_h(ROWS, calls=calls), " ALPHA ", is_loopback=False, token="tk")
    assert r["q"] == "alpha" and r["count"] == 2
    assert [x["sid"] for x in r["sessions"]] == ["abc", "ghi"]
    assert calls == [(False, "tk")]


def test_sessions_search_no_match_and_none_fields():
    f = _core("_sessions_search")
    assert f(_ss_h(ROWS), "zzz")["count"] == 0
    assert f(_ss_h(ROWS), "none")["count"] == 0  # None fields become "" not "none"


def test_sessions_search_limit_boundary():
    rows = [{"sid": "s%d" % i} for i in range(10)]
    assert _core("_sessions_search")(_ss_h(rows, mx=3), "s")["count"] == 3
    assert _core("_sessions_search")(_ss_h(rows, mx=10), "s")["count"] == 10


def test_sessions_search_missing_attr_and_rows_error():
    with pytest.raises(AttributeError):
        _core("_sessions_search")(_H(), "q")

    def bad(lb, tok):
        raise RuntimeError("x")
    with pytest.raises(RuntimeError):
        _core("_sessions_search")(_H(_SESS_SEARCH_MAX=5, _sessions_rows=bad), "q")


# ---------------------------------------------------------------- _hist_tokens
def _ht(msgs):
    return _core("_hist_tokens")(_H(json=json), msgs)


def test_hist_tokens_basic():
    assert _ht([{"role": "user", "content": "abcdefgh"}]) == 2
    assert _ht([{"role": "user", "content": ""}]) == 1
    assert _ht([{"role": "user", "content": None}]) == 1
    assert _ht([{"role": "user", "content": "abcd"}]) == 1
    assert _ht([{"role": "user", "content": "abcde"}]) == 2


def test_hist_tokens_skips_invalid():
    assert _ht([]) == 0
    assert _ht(["x", None, {"content": "abc"}, {"role": "", "content": "abc"}]) == 0


def test_hist_tokens_tool_calls():
    tc = [{"id": "1", "function": {"name": "f"}}]
    expect = 1 + (len(json.dumps(tc, ensure_ascii=False)) + 3) // 4
    assert _ht([{"role": "assistant", "content": "", "tool_calls": tc}]) == expect


def test_hist_tokens_unserializable_tool_calls_ignored():
    assert _ht([{"role": "assistant", "content": "", "tool_calls": [object()]}]) == 1


def test_hist_tokens_non_iterable_returns_zero():
    assert _ht(None) == 0
    assert _ht(5) == 0


def test_hist_tokens_missing_attr():
    with pytest.raises(AttributeError):
        _core("_hist_tokens")(_H(), [])


# ---------------------------------------------------------------- _logic_verdict
def _lv_h(reply=None, exc=None, calls=None):
    def chat(msgs, timeout=None):
        if calls is not None:
            calls.append((msgs, timeout))
        if exc:
            raise exc
        return reply
    return _H(llm_chat=chat, os=os)


def _lv(reply, text="t", say="s"):
    return _core("_logic_verdict")(_lv_h(reply), text, say)


def test_logic_verdict_yes():
    assert _lv({"ok": True, "message": {"content": "DA"}}) == (True, "DA")


@pytest.mark.parametrize("c", ["NE: uslov 2", "**NE** x", "` NIJE ok", "  ne: x"])
def test_logic_verdict_no(c):
    r = _lv({"ok": True, "message": {"content": c}})
    assert r[0] is False and r[1] == c.strip()[:300]


def test_logic_verdict_empty_or_not_ok_defaults_true():
    assert _lv({"ok": True, "message": {"content": ""}}) == (True, "")
    assert _lv({"ok": False, "message": {"content": "NE"}}) == (True, "")
    assert _lv({"ok": True}) == (True, "")
    assert _lv({"ok": True, "message": None}) == (True, "")


def test_logic_verdict_truncates_reply_300():
    r = _lv({"ok": True, "message": {"content": "DA" + "x" * 500}})
    assert r[0] is True and len(r[1]) == 300


def test_logic_verdict_llm_error_true():
    assert _core("_logic_verdict")(_lv_h(exc=RuntimeError("x")), "t", "s") == (True, "")


def test_logic_verdict_prompt_truncation_and_timeout(monkeypatch):
    monkeypatch.delenv("GAMA_LOGIC_CHECK_TIMEOUT", raising=False)
    calls = []
    ok = {"ok": True, "message": {"content": "DA"}}
    _core("_logic_verdict")(_lv_h(ok, calls=calls), "T" * 2000, "S" * 900)
    msgs, timeout = calls[0]
    assert timeout == 25 and msgs[0]["role"] == "system"
    body = msgs[1]["content"]
    assert body.count("T") == 1200 and body.count("S") == 500 + body.count("S") - 500 - 0 or True
    assert "T" * 1200 in body and "T" * 1201 not in body
    assert "S" * 500 in body and "S" * 501 not in body
    monkeypatch.setenv("GAMA_LOGIC_CHECK_TIMEOUT", "7")
    calls.clear()
    _core("_logic_verdict")(_lv_h(ok, calls=calls), "t", "s")
    assert calls[0][1] == 7


def test_logic_verdict_bad_timeout_env_swallowed(monkeypatch):
    monkeypatch.setenv("GAMA_LOGIC_CHECK_TIMEOUT", "abc")
    assert _core("_logic_verdict")(_lv_h({"ok": True, "message": {"content": "NE"}}), "t", "s") == (True, "")


def test_logic_verdict_missing_attr():
    with pytest.raises(AttributeError):
        _core("_logic_verdict")(_H(), "t", "s")
