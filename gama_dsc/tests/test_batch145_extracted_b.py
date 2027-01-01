"""Batch 145 (part B): tests for functions extracted from gama_harness into gama_core packages."""
import inspect
import os
import re
import sys
import threading
import types
from types import SimpleNamespace as NS
from unittest.mock import MagicMock

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_core.agent.harbor_task_discipline_hint import _harbor_task_discipline_hint as hint_fn
from gama_core.llm.lg_dispatch import _lg_dispatch as lg_fn
from gama_core.llm.llm_chat_stream_core import _llm_chat_stream_core as stream_fn
from gama_core.llm.mm_vision_fallback import _mm_vision_fallback as mm_fn
from gama_core.runtime.bench_tasks_path import _bench_tasks_path as bench_fn
from gama_core.runtime.cost_track import _cost_track as cost_fn
from gama_core.runtime.prometheus_text import _prometheus_text as prom_fn
from gama_core.runtime.run_ident import _run_ident as ident_fn
from gama_core.runtime.stale_info import _stale_info as stale_fn
from gama_core.runtime.static_asset_path import _static_asset_path as asset_fn
from gama_core.runtime.update_install_root import _update_install_root as root_fn
from gama_core.security.policy_action import _policy_action as policy_fn
from gama_core.tools.load_tool_lazy import _load_tool_lazy as lazy_fn


# ---------------------------------------------------------------- helpers
class CV:
    def __init__(self, v=None):
        self.v = v

    def get(self):
        return self.v


def _hp(**kw):
    """Harness namespace with real os/sys/time and a __file__."""
    import time
    base = dict(os=os, sys=sys, time=time, __file__=os.path.join("/tmp", "fake_harness.py"))
    base.update(kw)
    return NS(**base)


def _params(fn):
    return list(inspect.signature(fn).parameters.values())


# ---------------------------------------------------------------- signatures
@pytest.mark.parametrize("fn,names", [
    (lg_fn, ["harness", "name", "args"]),
    (stream_fn, ["harness", "messages", "tools", "tool_choice", "model", "timeout",
                 "on_content", "on_reason", "temperature", "seed"]),
    (mm_fn, ["harness", "items", "prompt", "text"]),
    (policy_fn, ["harness", "tool", "args"]),
    (lazy_fn, ["harness"]),
    (cost_fn, ["harness", "res", "model"]),
    (bench_fn, ["harness"]),
    (prom_fn, ["harness"]),
    (ident_fn, ["harness"]),
    (hint_fn, ["harness"]),
    (stale_fn, ["harness"]),
    (asset_fn, ["harness", "name"]),
    (root_fn, ["harness"]),
])
def test_signature_names(fn, names):
    assert [p.name for p in _params(fn)] == names


def test_signature_defaults():
    d = {p.name: p.default for p in _params(stream_fn)}
    assert d["tools"] is None and d["tool_choice"] is None and d["model"] is None
    assert d["timeout"] == 65 and d["on_content"] is None and d["on_reason"] is None
    assert d["temperature"] is None and d["seed"] is None
    assert _params(policy_fn)[2].default is None
    assert _params(cost_fn)[2].default == ""


# ---------------------------------------------------------------- harness wrappers
@pytest.fixture(scope="module")
def H():
    import gama_harness
    return gama_harness


@pytest.mark.parametrize("wrapper,core", [
    ("_lg_dispatch", "_lg_dispatch_core"),
    ("_llm_chat_stream_core", "_llm_chat_stream_core_core"),
    ("_mm_vision_fallback", "_mm_vision_fallback_core"),
    ("_policy_action", "_policy_action_core"),
    ("_load_tool_lazy", "_load_tool_lazy_core"),
    ("_cost_track", "_cost_track_core"),
    ("_bench_tasks_path", "_bench_tasks_path_core"),
    ("_prometheus_text", "_prometheus_text_wrapped"),
    ("_run_ident", "_run_ident_core"),
    ("_harbor_task_discipline_hint", "_harbor_task_discipline_hint_core"),
    ("_stale_info", "_stale_info_core"),
    ("_static_asset_path", "_static_asset_path_core"),
    ("_update_install_root", "_update_install_root_core"),
])
def test_wrapper_alias_is_package_function(H, wrapper, core):
    assert callable(getattr(H, wrapper))
    alias = getattr(H, core)
    expected = {
        "_lg_dispatch_core": lg_fn, "_llm_chat_stream_core_core": stream_fn,
        "_mm_vision_fallback_core": mm_fn, "_policy_action_core": policy_fn,
        "_load_tool_lazy_core": lazy_fn, "_cost_track_core": cost_fn,
        "_bench_tasks_path_core": bench_fn, "_prometheus_text_wrapped": prom_fn,
        "_run_ident_core": ident_fn, "_harbor_task_discipline_hint_core": hint_fn,
        "_stale_info_core": stale_fn, "_static_asset_path_core": asset_fn,
        "_update_install_root_core": root_fn,
    }[core]
    assert alias is expected


def test_wrapper_signatures_preserved(H):
    assert [p.name for p in _params(H._lg_dispatch)] == ["name", "args"]
    sp = {p.name: p.default for p in _params(H._llm_chat_stream_core)}
    assert sp["timeout"] == 65 and sp["tools"] is None and sp["seed"] is None
    assert [p.name for p in _params(H._mm_vision_fallback)] == ["items", "prompt", "text"]
    assert _params(H._policy_action)[1].default is None
    assert _params(H._cost_track)[1].default == ""
    assert [p.name for p in _params(H._static_asset_path)] == ["name"]
    for n in ("_load_tool_lazy", "_bench_tasks_path", "_prometheus_text", "_run_ident",
              "_harbor_task_discipline_hint", "_stale_info", "_update_install_root"):
        assert _params(getattr(H, n)) == []


def _capture(monkeypatch, H, alias, ret="SENTINEL"):
    calls = []

    def fake(*a, **k):
        calls.append((a, k))
        return ret
    monkeypatch.setattr(H, alias, fake)
    return calls


def test_wrapper_forwards_harness_module(H, monkeypatch):
    for w, alias, args in [
        ("_run_ident", "_run_ident_core", ()),
        ("_stale_info", "_stale_info_core", ()),
        ("_load_tool_lazy", "_load_tool_lazy_core", ()),
        ("_bench_tasks_path", "_bench_tasks_path_core", ()),
        ("_prometheus_text", "_prometheus_text_wrapped", ()),
        ("_harbor_task_discipline_hint", "_harbor_task_discipline_hint_core", ()),
        ("_update_install_root", "_update_install_root_core", ()),
    ]:
        calls = _capture(monkeypatch, H, alias)
        assert getattr(H, w)(*args) == "SENTINEL"
        assert calls == [((H,), {})], w


def test_wrapper_forwards_args_and_defaults(H, monkeypatch):
    c = _capture(monkeypatch, H, "_policy_action_core")
    H._policy_action("bash")
    H._policy_action("bash", {"a": 1})
    assert c[0] == ((H, "bash"), {"args": None})
    assert c[1] == ((H, "bash"), {"args": {"a": 1}})

    c = _capture(monkeypatch, H, "_cost_track_core")
    H._cost_track({"x": 1})
    H._cost_track({"x": 1}, "m")
    assert c[0] == ((H, {"x": 1}), {"model": ""})
    assert c[1] == ((H, {"x": 1}), {"model": "m"})

    c = _capture(monkeypatch, H, "_static_asset_path_core")
    H._static_asset_path("a.js")
    assert c == [((H, "a.js"), {})]

    c = _capture(monkeypatch, H, "_mm_vision_fallback_core")
    H._mm_vision_fallback([1], "p", "t")
    assert c == [((H, [1], "p", "t"), {})]

    c = _capture(monkeypatch, H, "_lg_dispatch_core")
    H._lg_dispatch("n", {"k": 1})
    assert c == [((H, "n", {"k": 1}), {})]

    c = _capture(monkeypatch, H, "_llm_chat_stream_core_core")
    H._llm_chat_stream_core([{"role": "user"}])
    (a, k), = c
    assert a == (H, [{"role": "user"}])
    assert k == dict(tools=None, tool_choice=None, model=None, timeout=65, on_content=None,
                     on_reason=None, temperature=None, seed=None)
    c.clear()
    H._llm_chat_stream_core([], tools=[1], model="m", timeout=5, seed=3)
    assert c[0][1]["tools"] == [1] and c[0][1]["model"] == "m"
    assert c[0][1]["timeout"] == 5 and c[0][1]["seed"] == 3


# ---------------------------------------------------------------- _update_install_root
def test_update_install_root_plain(tmp_path):
    h = _hp(__file__=str(tmp_path / "x" / "gama_harness.py"))
    assert root_fn(h) == str(tmp_path / "x")


def test_update_install_root_frozen(tmp_path, monkeypatch):
    fake_sys = types.SimpleNamespace(frozen=True, executable=str(tmp_path / "bin" / "app"))
    h = _hp(sys=fake_sys)
    assert root_fn(h) == str(tmp_path / "bin")


def test_update_install_root_bad_harness():
    with pytest.raises(AttributeError):
        root_fn(NS())


# ---------------------------------------------------------------- _static_asset_path
def test_static_asset_path_order(tmp_path):
    here = tmp_path / "here"
    ui = tmp_path / "ui"
    here.mkdir()
    ui.mkdir()
    h = _hp(__file__=str(here / "h.py"), _UI_DIR=str(ui))
    assert asset_fn(h, "a.png") is None
    (ui / "a.png").write_text("u")
    assert asset_fn(h, "a.png") == str(ui / "a.png")
    (tmp_path / "a.png").write_text("p")  # dirname(_UI_DIR)
    assert asset_fn(h, "a.png") == str(tmp_path / "a.png")
    (here / "a.png").write_text("h")
    assert asset_fn(h, "a.png") == str(here / "a.png")


def test_static_asset_path_empty_and_dir(tmp_path):
    h = _hp(__file__=str(tmp_path / "h.py"), _UI_DIR=str(tmp_path / "ui"))
    # empty name resolves to directories -> not files
    assert asset_fn(h, "") is None
    assert asset_fn(h, None) is None


def test_static_asset_path_missing_attr():
    with pytest.raises(AttributeError):
        asset_fn(_hp(), "a")


# ---------------------------------------------------------------- _bench_tasks_path
def test_bench_tasks_path_env_dir(tmp_path, monkeypatch):
    d = tmp_path / "b"
    d.mkdir()
    (d / "swe_lite_tasks.json").write_text("[]")
    monkeypatch.setenv("GAMA_BENCH_DIR", str(d))
    h = _hp(__file__=str(tmp_path / "h.py"))
    assert bench_fn(h) == str(d / "swe_lite_tasks.json")


def test_bench_tasks_path_local_and_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_BENCH_DIR", str(tmp_path / "nonexistent"))
    h = _hp(__file__=str(tmp_path / "h.py"))
    p2 = str(tmp_path / "bench" / "swe_lite_tasks.json")
    if not os.path.isfile("/tmp/swebench/bench/swe_lite_tasks.json"):
        assert bench_fn(h) == p2  # nothing exists -> default p2
    (tmp_path / "bench").mkdir()
    (tmp_path / "bench" / "swe_lite_tasks.json").write_text("[]")
    assert bench_fn(h) == p2


def test_bench_tasks_path_exception_returns_empty(monkeypatch):
    class BadOs:
        environ = {}

        class path:
            @staticmethod
            def join(*a):
                raise RuntimeError("boom")
    h = _hp(os=BadOs)
    assert bench_fn(h) == ""


# ---------------------------------------------------------------- _harbor_task_discipline_hint
def test_harbor_hint_read_and_cache(tmp_path, monkeypatch):
    f = tmp_path / "hints.txt"
    f.write_text("hello hints")
    monkeypatch.setenv("GAMA_HARBOR_HINTS_FILE", str(f))
    h = _hp()
    assert hint_fn(h) == "hello hints"
    cache = vars(h)["_HARBOR_HINTS_CACHE"]
    assert cache[0] == str(f) and cache[2] == "hello hints"
    # poison cache with same path/mtime -> cached value is returned
    vars(h)["_HARBOR_HINTS_CACHE"] = (cache[0], cache[1], "CACHED")
    assert hint_fn(h) == "CACHED"
    # changed mtime -> reread
    os.utime(f, (cache[1] + 10, cache[1] + 10))
    assert hint_fn(h) == "hello hints"


def test_harbor_hint_missing_file(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_HARBOR_HINTS_FILE", str(tmp_path / "nope.txt"))
    assert hint_fn(_hp()) == ""


def test_harbor_hint_default_path_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_HARBOR_HINTS_FILE", raising=False)
    assert hint_fn(_hp(__file__=str(tmp_path / "h.py"))) == ""
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "harbor_task_hints.txt").write_text("dflt")
    assert hint_fn(_hp(__file__=str(tmp_path / "h.py"))) == "dflt"


def test_harbor_hint_bad_harness_eager():
    with pytest.raises(AttributeError):
        hint_fn(NS())


# ---------------------------------------------------------------- _run_ident / _stale_info
def _ident_h(tmp_path, **kw):
    vf = tmp_path / "VERSION"
    base = dict(
        _RUN_ID={"ver": "", "sha": "", "files": {}, "started": 0},
        _VERSION_FALLBACK="0.0.fb", _VERSION_FILE=str(vf),
        _file_sha16=lambda p: "sha16",
        __file__=str(tmp_path / "h.py"))
    base.update(kw)
    return _hp(**base)


def test_run_ident_reads_version_and_caches(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_build", None)  # force ImportError -> fallback sha
    (tmp_path / "VERSION").write_text("1.2.3\nextra")
    h = _ident_h(tmp_path)
    r = ident_fn(h)
    assert r is h._RUN_ID
    assert r["ver"] == "1.2.3" and r["sha"] == "sha16" and r["started"] > 0
    t = r["started"]
    assert ident_fn(h)["started"] == t  # cached


def test_run_ident_fallback_version(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_build", None)
    h = _ident_h(tmp_path)  # no VERSION file
    assert ident_fn(h)["ver"] == "0.0.fb"
    (tmp_path / "VERSION").write_text("\n")
    h2 = _ident_h(tmp_path)
    assert ident_fn(h2)["ver"] == "0.0.fb"


def test_run_ident_uses_gama_build(tmp_path, monkeypatch):
    gb = types.ModuleType("gama_build")
    gb.identity = lambda d: {"build": "BUILD1", "files": {"a": "1"}}
    monkeypatch.setitem(sys.modules, "gama_build", gb)
    h = _ident_h(tmp_path)
    r = ident_fn(h)
    assert r["sha"] == "BUILD1" and r["files"] == {"a": "1"}


def test_run_ident_bad_harness():
    with pytest.raises(AttributeError):
        ident_fn(NS())


def test_stale_info_not_stale_and_stale(tmp_path, monkeypatch):
    gb = types.ModuleType("gama_build")
    gb.fingerprint = lambda d: "CUR"
    gb.changed_since = lambda files: ["f1"]
    monkeypatch.setitem(sys.modules, "gama_build", gb)
    rid = {"ver": "1", "sha": "CUR", "files": {}, "started": 12.7}
    h = _hp(_file_sha16=lambda p: "X", _run_ident=lambda: rid, _version=lambda: "2")
    r = stale_fn(h)
    assert r == {"running_ver": "1", "running_build": "CUR", "file_ver": "2",
                 "file_build": "CUR", "started": 12, "changed": ["f1"], "stale": False}
    rid["sha"] = "OLD"
    assert stale_fn(h)["stale"] is True
    rid["sha"] = ""
    assert stale_fn(h)["stale"] is False


def test_stale_info_fallback_without_build(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_build", None)
    rid = {"ver": "1", "sha": "a", "files": None, "started": None}
    h = _hp(_file_sha16=lambda p: "b", _run_ident=lambda: rid, _version=lambda: "1")
    r = stale_fn(h)
    assert r["changed"] == [] and r["file_build"] == "b" and r["stale"] is True
    assert r["started"] == 0


def test_stale_info_bad_harness():
    with pytest.raises(AttributeError):
        stale_fn(NS())


# ---------------------------------------------------------------- _load_tool_lazy
def test_load_tool_lazy_cached_and_missing(tmp_path, monkeypatch):
    logs = []
    monkeypatch.setitem(sys.modules, "gama_tool_lazy", None)
    fake_sys = NS(path=list(sys.path), modules=sys.modules)
    monkeypatch.setenv("GAMA_TOOL_LAZY_DIR", str(tmp_path / "extra"))
    dm = {"loaded": False, "mod": None}
    h = _hp(_DEFERRED_MOD=dm, log=lambda *a: logs.append(a), sys=fake_sys,
            __file__=str(tmp_path / "h.py"))
    assert lazy_fn(h) is None
    assert dm["loaded"] is True
    assert logs and "DEFERRED_TOOLS_V1" in logs[0][0] and logs[0][1] == "warn"
    assert str(tmp_path) in fake_sys.path and str(tmp_path / "extra") in fake_sys.path
    # second call: cached, no more logs
    n = len(logs)
    assert lazy_fn(h) is None and len(logs) == n
    # already loaded returns stored module
    dm["mod"] = "M"
    assert lazy_fn(h) == "M"


def test_load_tool_lazy_success(tmp_path, monkeypatch):
    mod = types.ModuleType("gama_tool_lazy")
    monkeypatch.setitem(sys.modules, "gama_tool_lazy", mod)
    dm = {"loaded": False, "mod": None}
    monkeypatch.setenv("GAMA_TOOL_LAZY_DIR", "")
    h = _hp(_DEFERRED_MOD=dm, log=lambda *a: None, sys=NS(path=[], modules=sys.modules),
            __file__=str(tmp_path / "h.py"))
    assert lazy_fn(h) is mod


def test_load_tool_lazy_log_failure_swallowed(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_tool_lazy", None)

    def bad_log(*a):
        raise RuntimeError("x")
    dm = {"loaded": False, "mod": None}
    h = _hp(_DEFERRED_MOD=dm, log=bad_log, sys=NS(path=[], modules=sys.modules),
            __file__=str(tmp_path / "h.py"))
    assert lazy_fn(h) is None


def test_load_tool_lazy_bad_harness():
    with pytest.raises(AttributeError):
        lazy_fn(NS())


# ---------------------------------------------------------------- _cost_track
def _cost_h(tmp_path, **kw):
    costg = MagicMock()
    base = dict(_BUDGET_FORCE_V=CV(False), _COSTG=costg, _CUR_SID_V=CV("sid1"),
                _bench_sid_has=lambda s: False, __file__=str(tmp_path / "h.py"))
    base.update(kw)
    return _hp(**base), costg


def test_cost_track_with_usage(tmp_path):
    h, g = _cost_h(tmp_path)
    cost_fn(h, {"usage": {"prompt_tokens": 1}, "model": "rm"})
    g.track.assert_called_once_with("sid1", {"prompt_tokens": 1}, model="rm")
    g.reset_mock()
    cost_fn(h, {"usage": {"prompt_tokens": 1}, "model": "rm"}, model="given")
    assert g.track.call_args.kwargs["model"] == "given"


def test_cost_track_estimates_from_content(tmp_path):
    h, g = _cost_h(tmp_path, _CUR_SID_V=CV(None))
    cost_fn(h, {"message": {"content": "a" * 40}})
    sid, u = g.track.call_args.args
    assert sid == "default"
    assert u == {"prompt_tokens": 0, "completion_tokens": 10, "estimated": True}
    g.reset_mock()
    cost_fn(h, {"message": {"content": "ab"}})
    assert g.track.call_args.args[1]["completion_tokens"] == 1  # min 1


def test_cost_track_noop_paths(tmp_path):
    h, g = _cost_h(tmp_path)
    cost_fn(h, {})  # no usage, no content
    cost_fn(h, "notdict")
    cost_fn(h, None)
    g.track.assert_not_called()
    h2, _ = _cost_h(tmp_path, _COSTG=None)
    assert cost_fn(h2, {"usage": {"a": 1}}) is None


def test_cost_track_skips_bench_and_forced(tmp_path):
    h, g = _cost_h(tmp_path, _bench_sid_has=lambda s: True)
    cost_fn(h, {"usage": {"a": 1}})
    g.track.assert_not_called()
    h, g = _cost_h(tmp_path, _BUDGET_FORCE_V=CV(True))
    cost_fn(h, {"usage": {"a": 1}})
    g.track.assert_not_called()
    h, g = _cost_h(tmp_path)
    (tmp_path / "_budget_force").write_text("1")
    cost_fn(h, {"usage": {"a": 1}})
    g.track.assert_not_called()
    # stale force file (> 6h) is ignored
    old = os.path.getmtime(tmp_path / "_budget_force") - 7 * 3600
    os.utime(tmp_path / "_budget_force", (old, old))
    cost_fn(h, {"usage": {"a": 1}})
    g.track.assert_called_once()


def test_cost_track_swallows_tracker_errors(tmp_path):
    h, g = _cost_h(tmp_path)
    g.track.side_effect = RuntimeError("x")
    assert cost_fn(h, {"usage": {"a": 1}}) is None


def test_cost_track_bad_harness():
    with pytest.raises(AttributeError):
        cost_fn(NS(), {})


# ---------------------------------------------------------------- _prometheus_text
def test_prometheus_text_passes_through(monkeypatch):
    seen = {}

    def core(**kw):
        seen.update(kw)
        return "PROM"
    h = _hp(SESSIONS={"a": 1, "b": 2}, _EC_STATS={"e": 1}, _REQ_ACTIVE=[1, 2, 3],
            _REQ_LOCK=threading.Lock(), _STREAM_LOCK=threading.Lock(), _STREAM_SUBS=[1],
            _TRUNC_STATS={"t": 1}, _prometheus_text_core=core,
            _sc_counter_snapshot="scs", _token_metrics_values="tmv", _BOOT_TS=123.0)
    assert prom_fn(h) == "PROM"
    assert seen["sessions_len"] == 2 and seen["active_requests"] == 3
    assert seen["stream_subs"] == 1 and seen["boot_ts"] == 123.0
    assert seen["sc_snapshot"] == "scs" and seen["token_values"] == "tmv"
    assert seen["trunc_stats"] == {"t": 1} and seen["ec_stats"] == {"e": 1}


def test_prometheus_text_defaults_on_errors():
    seen = {}

    def core(**kw):
        seen.update(kw)
        return "P"
    h = _hp(SESSIONS=None, _EC_STATS={}, _REQ_ACTIVE=None, _REQ_LOCK=threading.Lock(),
            _STREAM_LOCK=None, _STREAM_SUBS=None, _TRUNC_STATS={},
            _prometheus_text_core=core, _sc_counter_snapshot=None, _token_metrics_values=None)
    assert prom_fn(h) == "P"
    assert seen["sessions_len"] == 0 and seen["active_requests"] == 0 and seen["stream_subs"] == 0
    assert seen["boot_ts"] is None  # _BOOT_TS absent -> None via vars().get


def test_prometheus_text_bad_harness():
    with pytest.raises(AttributeError):
        prom_fn(NS())


def test_prometheus_text_real_harness(H):
    out = H._prometheus_text()
    assert isinstance(out, str) and out


# ---------------------------------------------------------------- _policy_action
def _pol_h(pol=None, full=False, owner=False, sa=False, rules=None, with_rules=True):
    pol = pol if pol is not None else {}
    kw = dict(
        _CUR_SID_V=CV("s"), _CUR_TOKEN_V=CV("tok"),
        _is_owner_token=lambda t: owner, _policy_load=lambda: pol,
        _policy_match=lambda rule, t, txt: rule in txt or rule == t,
        _policy_text=lambda a: str(a or ""),
        _profile_full=lambda: full, _re=re, _superadmin=lambda s: sa)
    if with_rules:
        kw["_policy_rules_action"] = lambda t, a: rules
    return NS(**kw)


def test_policy_action_default_allow():
    assert policy_fn(_pol_h(), "bash") == {"action": "allow", "rule": "", "tool": "bash"}
    assert policy_fn(_pol_h(), None)["tool"] == ""


def test_policy_action_full_profile_owner_superadmin():
    for kw in ({"full": True}, {"owner": True}, {"sa": True}):
        r = policy_fn(_pol_h({"deny": ["bash"]}, **kw), "bash")
        assert r == {"action": "allow", "rule": "policy:full-profile", "tool": "bash"}


def test_policy_action_full_check_exception_falls_through():
    h = _pol_h({"deny": ["bash"]})
    h._profile_full = lambda: 1 / 0
    assert policy_fn(h, "bash")["action"] == "deny"


def test_policy_action_deny_over_allow_read():
    h = _pol_h({"deny": ["rm -rf"], "allow_read": True, "read_tools": ["bash"]})
    r = policy_fn(h, "bash", {"cmd": "RM   -RF /"})  # whitespace+case normalised
    assert r == {"action": "deny", "rule": "rm -rf", "tool": "bash"}


def test_policy_action_rules_override_and_absent():
    rr = {"action": "ask", "rule": "R"}
    assert policy_fn(_pol_h({}, rules=rr), "t") == rr
    # harness without _policy_rules_action: skipped (no AttributeError from vars-guard)
    h = _pol_h({}, with_rules=False)
    h._policy_rules_action = lambda t, a: rr  # attr read eagerly, but guard checks vars
    assert policy_fn(h, "t")["action"] in ("ask", "allow")


def test_policy_action_missing_rules_attr_is_eager_error():
    with pytest.raises(AttributeError):
        policy_fn(_pol_h({}, with_rules=False), "t")


def test_policy_action_read_and_ask():
    h = _pol_h({"allow_read": True, "read_tools": ["cat"], "ask": ["cat"]})
    assert policy_fn(h, "cat") == {"action": "allow", "rule": "read", "tool": "cat", "read": True}
    h = _pol_h({"ask": ["deploy"]})
    assert policy_fn(h, "deploy") == {"action": "ask", "rule": "deploy", "tool": "deploy",
                                      "needs_approval": True}
    assert policy_fn(h, "other")["action"] == "allow"


def test_policy_action_bad_harness():
    with pytest.raises(AttributeError):
        policy_fn(NS(), "t")


# ---------------------------------------------------------------- _mm_vision_fallback
@pytest.fixture
def fake_mm(monkeypatch):
    mm = types.ModuleType("gama_multimodal")
    state = {}

    def fallback_describe(items, descr, ocr=None, prompt=""):
        state["called"] = (items, prompt)
        if state.get("raise"):
            raise RuntimeError("mm boom")
        state["descr"] = descr
        state["ocr"] = ocr
        return state.get("ret", ("", []))
    mm.fallback_describe = fallback_describe
    mm.build_fallback_block = lambda d: "\n[DESC:%s]" % d
    monkeypatch.setitem(sys.modules, "gama_multimodal", mm)
    return state


def _mm_h(**kw):
    logs = []
    base = dict(_describe_image_file=lambda p, pr: "D(%s,%s)" % (p, pr),
                log=lambda *a: logs.append(a))
    base.update(kw)
    h = NS(**base)
    h._logs = logs
    return h


def test_mm_fallback_no_desc(fake_mm):
    h = _mm_h()
    assert mm_fn(h, ["i"], "pr", "txt") == ("txt", [])


def test_mm_fallback_success(fake_mm):
    fake_mm["ret"] = ("desc", ["vision", "ocr"])
    h = _mm_h(_tool_dispatch=lambda n, a: {"text": "OCRED"})
    text, vias = mm_fn(h, ["i1", "i2"], "pr", "base")
    assert text == "base\n[DESC:desc]" and vias == ["vision", "ocr"]
    assert "MULTIMODAL_FALLBACK_V1" in h._logs[0][0] and "2 slika" in h._logs[0][0]
    assert fake_mm["descr"]("p", "q") == "D(p,q)"
    assert fake_mm["ocr"]("img") == "OCRED"
    assert fake_mm["called"] == (["i1", "i2"], "pr")


def test_mm_fallback_none_text(fake_mm):
    fake_mm["ret"] = ("d", ["v"])
    text, _ = mm_fn(_mm_h(), [1], "p", None)
    assert text == "\n[DESC:d]"


def test_mm_fallback_ocr_variants(fake_mm):
    fake_mm["ret"] = ("d", ["v"])
    # _tool_dispatch defined on harness (in vars) returning a non-dict / dict / raising
    h = _mm_h(_tool_dispatch=lambda n, a: "plain")
    mm_fn(h, [1], "p", "t")
    assert fake_mm["ocr"]("x") == "plain"
    h = _mm_h(_tool_dispatch=lambda n, a: {"say": "S"})
    mm_fn(h, [1], "p", "t")
    assert fake_mm["ocr"]("x") == "S"
    h = _mm_h(_tool_dispatch=lambda n, a: None)
    mm_fn(h, [1], "p", "t")
    assert fake_mm["ocr"]("x") == ""

    def boom(n, a):
        raise RuntimeError
    h = _mm_h(_tool_dispatch=boom)
    mm_fn(h, [1], "p", "t")
    assert fake_mm["ocr"]("x") == ""
    # no _tool_dispatch at all
    h = _mm_h()
    mm_fn(h, [1], "p", "t")
    assert fake_mm["ocr"]("x") == ""


def test_mm_fallback_exception_logs_warn(fake_mm):
    fake_mm["raise"] = True
    h = _mm_h()
    assert mm_fn(h, [1], "p", "keep") == ("keep", [])
    assert h._logs[-1][1] == "warn" and "greska" in h._logs[-1][0]


def test_mm_fallback_import_failure(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_multimodal", None)
    h = _mm_h()
    assert mm_fn(h, [1], "p", "t") == ("t", [])
    assert h._logs and h._logs[0][1] == "warn"


def test_mm_fallback_bad_harness():
    with pytest.raises(AttributeError):
        mm_fn(NS(), [], "", "")
    with pytest.raises(AttributeError):
        mm_fn(NS(_describe_image_file=lambda *a: ""), [], "", "")  # missing log


# ---------------------------------------------------------------- _llm_chat_stream_core (huge)
def test_stream_core_requests_missing():
    h = MagicMock()
    h.requests = None
    h._SGEN_TLS = threading.local()
    h._CUR_SID_V = CV("s")
    h._stop_gen_get = lambda sid: 0
    h._model_override_get = lambda: "ov"
    r = stream_fn(h, [{"role": "user", "content": "x"}])
    assert r == {"ok": False, "err": "requests is not installed"}


def test_stream_core_model_override_failure_tolerated():
    h = MagicMock()
    h.requests = None
    h._SGEN_TLS = threading.local()
    h._CUR_SID_V = CV("s")

    def bad():
        raise RuntimeError("x")
    h._model_override_get = bad
    h._stop_gen_get = lambda sid: (_ for _ in ()).throw(RuntimeError("y"))
    assert stream_fn(h, [])["ok"] is False


def test_stream_core_bad_harness_eager():
    with pytest.raises(AttributeError):
        stream_fn(NS(), [])
    h = MagicMock(spec=["DEAD_UNTIL"])
    with pytest.raises(AttributeError):
        stream_fn(h, [])


# ---------------------------------------------------------------- _lg_dispatch (huge)
def test_lg_dispatch_bad_harness_eager():
    with pytest.raises(AttributeError):
        lg_fn(NS(), "bash", {})
    with pytest.raises(AttributeError):
        lg_fn(MagicMock(spec=["CONFIG", "DATA_DIR"]), "bash", {})


def test_lg_dispatch_prelude_binds_many_names():
    src = inspect.getsource(lg_fn)
    binds = re.findall(r"^    (\w+) = _h_ctx\.(\w+)$", src, flags=re.M)
    assert len(binds) > 100
    assert all(a == b for a, b in binds)  # local name == harness attr
    assert "def _lg_dispatch(harness, name, args):" in src
    assert "globals()" not in src


def test_lg_dispatch_unknown_tool_does_not_hang():
    """Smoke: MagicMock harness, unknown tool; must return or raise promptly, never hang."""
    h = MagicMock()
    done = {}

    def run():
        try:
            done["r"] = lg_fn(h, "definitely_not_a_tool_zz", {})
        except BaseException as e:  # noqa: BLE001 - stubs may legitimately fail deep inside
            done["e"] = e
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(15)
    assert not t.is_alive(), "lg_dispatch hung with stubbed harness"
    assert "r" in done or "e" in done
    if "e" in done:
        assert isinstance(done["e"], Exception)
