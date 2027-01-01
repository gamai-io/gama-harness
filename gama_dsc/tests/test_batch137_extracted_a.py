"""Batch 137 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import inspect
import json
import os
import re
import sys
import tarfile
import threading
import types
import zipfile
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_hk_emit": ("gama_core.hooks.hk_emit", [("event", NODEF), ("payload", NODEF)]),
    "_repo_context": ("gama_core.tools.repo_context", [("args", NODEF)]),
    "_models_tool": ("gama_core.tools.models_tool", [("args", NODEF)]),
    "_policy_match": ("gama_core.security.policy_match", [("rule", NODEF), ("tool", NODEF), ("text", NODEF)]),
    "_conv_mem_forget_sid": ("gama_core.memory.conv_mem_forget_sid", [("sid", NODEF)]),
    "_stub_unchanged": ("gama_core.validation.stub_unchanged", [("path", NODEF), ("sid", "")]),
    "_repeat_key": ("gama_core.runtime.repeat_key", [("text", NODEF), ("sid", NODEF)]),
    "_garbled": ("gama_core.text.garbled", [("t", NODEF)]),
    "try_fast_hajde_guard": ("gama_core.fastpath.try_fast_hajde_guard", [("text", NODEF), ("sid", None)]),
    "try_fast_resume_guard": ("gama_core.fastpath.try_fast_resume_guard", [("text", NODEF), ("sid", None)]),
    "_local_file_blocked": ("gama_core.security.local_file_blocked", [("p", NODEF)]),
    "_path_in_text": ("gama_core.text.path_in_text", [("text", NODEF), ("path", NODEF)]),
    "try_fast_hands": ("gama_core.fastpath.try_fast_hands", [("text", NODEF)]),
    "try_fast_crew": ("gama_core.fastpath.try_fast_crew", [("text", NODEF)]),
    "try_fast_web": ("gama_core.fastpath.try_fast_web", [("text", NODEF)]),
    "_business_signal": ("gama_core.business.business_signal", [("text", NODEF)]),
    "_stop_register_sid": ("gama_core.runtime.stop_register_sid", [("sid", NODEF), ("token", NODEF)]),
    "_export_scrub_deep": ("gama_core.integrations.export_scrub_deep", [("v", NODEF)]),
    "_read_mark": ("gama_core.validation.read_mark", [("sid", NODEF), ("path", NODEF)]),
    "_update_safe_extract_tar": ("gama_core.runtime.update_safe_extract_tar", [("tpath", NODEF), ("dest", NODEF)]),
    "_update_safe_extract_zip": ("gama_core.runtime.update_safe_extract_zip", [("zpath", NODEF), ("dest", NODEF)]),
    "_update_find_bundle": ("gama_core.runtime.update_find_bundle", [("extract_dir", NODEF)]),
    "_rewind_save": ("gama_core.storage.rewind_save", [("sid", NODEF), ("recs", NODEF)]),
    "_compact_tokens": ("gama_core.runtime.compact_tokens", [("sid", None)]),
}
NAMES = list(SPEC)


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def _wrapper(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError("wrapper not found: " + name)


def _core_alias(name):
    return name + "_core"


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
    assert call.func.id == _core_alias(name)
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    assert [a.arg for a in fn.args.args] == [p for p, _ in SPEC[name][1]]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_preserves_defaults(name):
    fn = _wrapper(name)
    defaults = [ast.literal_eval(d) for d in fn.args.defaults]
    assert defaults == [d for _, d in SPEC[name][1] if d is not NODEF]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_imports_core_from_package(name):
    mod = SPEC[name][0]
    found = any(isinstance(n, ast.ImportFrom) and n.module == mod
                and any(a.name == name and a.asname == _core_alias(name) for a in n.names)
                for n in ast.walk(HARNESS_TREE))
    assert found, mod


@pytest.mark.parametrize("name", NAMES)
def test_package_signature_and_defaults(name):
    params = list(inspect.signature(_core(name)).parameters.values())
    assert params[0].name == "harness"
    rest = params[1:]
    expected = SPEC[name][1]
    assert [p.name for p in rest] == [p for p, _ in expected]
    for p, (_, d) in zip(rest, expected):
        assert p.default == d


# ---------------------------------------------------------------- _hk_emit
def _hk_h(active=True, emit=None, log=None):
    HK = _H(emit=emit or (lambda ev, pl, plugins_root=None: ("emitted", ev, pl, plugins_root)))
    return _H(_HK=HK, _HK_ROOT="/root", _hk_active=lambda ev: active, log=log or (lambda *a: None))


def test_hk_emit_inactive_returns_none():
    assert _core("_hk_emit")(_hk_h(active=False), "ev", {}) is None


def test_hk_emit_forwards():
    assert _core("_hk_emit")(_hk_h(), "ev", {"a": 1}) == ("emitted", "ev", {"a": 1}, "/root")


def test_hk_emit_error_is_logged_not_raised():
    logs = []

    def boom(*a, **k):
        raise RuntimeError("x" * 500)
    r = _core("_hk_emit")(_hk_h(emit=boom, log=lambda *a: logs.append(a)), "ev", {})
    assert r is None
    assert logs and logs[0][1] == "warn" and len(logs[0][0]) < 200


def test_hk_emit_log_failure_swallowed():
    def boom(*a, **k):
        raise RuntimeError("x")

    def badlog(*a):
        raise OSError("log")
    assert _core("_hk_emit")(_hk_h(emit=boom, log=badlog), "ev", {}) is None


def test_hk_emit_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("_hk_emit")(_H(_HK=1), "ev", {})


# ---------------------------------------------------------------- _repo_context / _models_tool
def _fake_module(monkeypatch, name, **attrs):
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    monkeypatch.setitem(sys.modules, name, m)
    return m


def test_repo_context_basic(monkeypatch):
    seen = {}

    def bc(repo, max_files):
        seen.update(repo=repo, max_files=max_files)
        return {"ok": True}
    _fake_module(monkeypatch, "gama_repoctx", build_context=bc, to_markdown=lambda c: "MD")
    assert _core("_repo_context")(_H(), None) == {"ok": True}
    assert seen == {"repo": ".", "max_files": 200}


def test_repo_context_markdown_does_not_mutate(monkeypatch):
    base = {"ok": True}
    _fake_module(monkeypatch, "gama_repoctx", build_context=lambda r, max_files: base, to_markdown=lambda c: "MD")
    r = _core("_repo_context")(_H(), {"repo": "/x", "max_files": "5", "markdown": 1})
    assert r["markdown"] == "MD" and "markdown" not in base


def test_repo_context_error(monkeypatch):
    def bad(r, max_files):
        raise ValueError("z" * 500)
    _fake_module(monkeypatch, "gama_repoctx", build_context=bad, to_markdown=lambda c: "")
    r = _core("_repo_context")(_H(), {})
    assert r["ok"] is False and r["err"].startswith("repo_context: ") and len(r["err"]) <= 214


def test_repo_context_bad_max_files(monkeypatch):
    _fake_module(monkeypatch, "gama_repoctx", build_context=lambda r, max_files: {}, to_markdown=lambda c: "")
    r = _core("_repo_context")(_H(), {"max_files": "abc"})
    assert r["ok"] is False


def test_models_tool_list_default(monkeypatch):
    _fake_module(monkeypatch, "gama_models", catalog=lambda: {"c": 1}, search=lambda q, l: {"q": q, "l": l})
    assert _core("_models_tool")(_H(), None) == {"c": 1}
    assert _core("_models_tool")(_H(), {"action": "LIST"}) == {"c": 1}


def test_models_tool_search_defaults(monkeypatch):
    _fake_module(monkeypatch, "gama_models", catalog=lambda: {}, search=lambda q, l: {"q": q, "l": l})
    assert _core("_models_tool")(_H(), {"action": "search"}) == {"q": "", "l": 20}
    assert _core("_models_tool")(_H(), {"action": "search", "query": "gpt", "limit": "3"}) == {"q": "gpt", "l": 3}


def test_models_tool_unknown_and_error(monkeypatch):
    def bad(q, l):
        raise RuntimeError("no")
    _fake_module(monkeypatch, "gama_models", catalog=lambda: {}, search=bad)
    assert _core("_models_tool")(_H(), {"action": "zap"}) == {"ok": False, "err": "unknown action: zap"}
    r = _core("_models_tool")(_H(), {"action": "search"})
    assert r == {"ok": False, "err": "models: no"}


# ---------------------------------------------------------------- _policy_match
def _pm(rule, tool, text):
    return _core("_policy_match")(_H(_re=re), rule, tool, text)


@pytest.mark.parametrize("rule,tool,text,exp", [
    ("", "t", "x", False),
    (None, "t", "x", False),
    ("rm", "RM", "", True),
    ("rm", "other", "please rm it", True),
    ("rm", "other", "format it", False),
    ("rm", "other", "arm", False),
    ("rm", "other", "rm_rf", False),
    ("  DROP   table ", "t", "drop\n  table users", True),
    ("drop table", "t", "drop " + "x" * 200 + " table", False),
    ("drop table", "t", "xdrop table", False),
    ("drop table", "t", "drop x table", True),
])
def test_policy_match(rule, tool, text, exp):
    assert _pm(rule, tool, text) is exp


def test_policy_match_missing_re_eager():
    with pytest.raises(AttributeError):
        _core("_policy_match")(_H(), "a", "b", "c")


# ---------------------------------------------------------------- _conv_mem_forget_sid
def _cm_h(turns, ensure=None, rewrite=None):
    calls = []
    return _H(_CONV_MEM_LOCK=threading.Lock(), _CONV_MEM_TURNS=turns,
              _conv_mem_ensure=ensure or (lambda: calls.append("ensure")),
              _conv_mem_rewrite_locked=rewrite or (lambda: calls.append("rewrite"))), calls


def test_conv_mem_forget_removes_and_rewrites():
    turns = {1: {"sid": "a"}, 2: {"sid": "b"}, 3: {"sid": "a"}}
    h, calls = _cm_h(turns)
    _core("_conv_mem_forget_sid")(h, "a")
    assert turns == {2: {"sid": "b"}}
    assert calls == ["ensure", "rewrite"]


def test_conv_mem_forget_none_no_rewrite():
    turns = {1: {"sid": "b"}}
    h, calls = _cm_h(turns)
    _core("_conv_mem_forget_sid")(h, "zz")
    assert turns == {1: {"sid": "b"}} and calls == ["ensure"]


def test_conv_mem_forget_none_sid_matches_empty():
    turns = {1: {"sid": None}, 2: {"sid": "x"}}
    h, _ = _cm_h(turns)
    _core("_conv_mem_forget_sid")(h, None)
    assert turns == {2: {"sid": "x"}}


def test_conv_mem_forget_errors_swallowed():
    def boom():
        raise RuntimeError
    h, _ = _cm_h({}, ensure=boom)
    assert _core("_conv_mem_forget_sid")(h, "a") is None


def test_conv_mem_forget_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("_conv_mem_forget_sid")(_H(), "a")


# ---------------------------------------------------------------- _stub_unchanged
def test_stub_unchanged(tmp_path):
    p = tmp_path / "f.txt"
    p.write_text("hi")
    key = "s|%s" % os.path.realpath(str(p))
    base = {key: "H1"}
    h = _H(_STUB_BASE=base, _sha256_file=lambda q: "H1", os=os)
    f = _core("_stub_unchanged")
    assert f(h, str(p), "s") is True
    h2 = _H(_STUB_BASE=base, _sha256_file=lambda q: "H2", os=os)
    assert f(h2, str(p), "s") is False


def test_stub_unchanged_negative(tmp_path):
    p = tmp_path / "f.txt"
    h = _H(_STUB_BASE={}, _sha256_file=lambda q: "H", os=os)
    f = _core("_stub_unchanged")
    assert f(h, str(p)) is False  # no baseline
    key = "|%s" % os.path.realpath(str(p))
    h = _H(_STUB_BASE={key: "H"}, _sha256_file=lambda q: "H", os=os)
    assert f(h, str(p)) is False  # missing file
    p.write_text("x")
    assert f(h, str(p)) is True  # default sid ""


def test_stub_unchanged_hash_error_false(tmp_path):
    p = tmp_path / "f"
    p.write_text("x")

    def bad(q):
        raise OSError
    h = _H(_STUB_BASE={"|%s" % os.path.realpath(str(p)): "H"}, _sha256_file=bad, os=os)
    assert _core("_stub_unchanged")(h, str(p)) is False


# ---------------------------------------------------------------- _repeat_key
def _rk(text, sid, profile="code", user="u"):
    def prof():
        if isinstance(profile, Exception):
            raise profile
        return profile

    def usr():
        if isinstance(user, Exception):
            raise user
        return user
    return _core("_repeat_key")(_H(_cur_user=usr, _profile=prof, _re=re), text, sid)


def test_repeat_key_normalizes_whitespace_and_case():
    assert _rk("  Hello   World ", "s") == _rk("hello world", "s")
    assert re.fullmatch(r"[0-9a-f]{64}", _rk("a", "s"))


def test_repeat_key_differs_by_sid_profile_user():
    base = _rk("a", "s")
    assert base != _rk("a", "t")
    assert base != _rk("a", "s", profile="ext")
    assert base != _rk("a", "s", user="v")
    assert _rk(None, None) == _rk("", "")


def test_repeat_key_error_fallbacks():
    assert _rk("a", "s", profile=RuntimeError()) == _rk("a", "s", profile="code")
    assert _rk("a", "s", user=RuntimeError()) == _rk("a", "s", user="")
    assert _rk("a", "s", user=None) == _rk("a", "s", user="")


def test_repeat_key_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("_repeat_key")(_H(_re=re), "a", "s")


# ---------------------------------------------------------------- _garbled
@pytest.mark.parametrize("t,exp", [
    ("hello world", False),
    ("", False),
    (None, False),
    ("xyzzy", True),
    ("strengths", True),
    ("abcd", False),
    ("bcdfgh", True),
    ("normalan tekst ovdje", False),
    ("asdfghjkl", True),
])
def test_garbled(t, exp):
    assert _core("_garbled")(_H(_re=re), t) is exp


def test_garbled_error_returns_false():
    class BadRe:
        def findall(self, *a):
            raise RuntimeError
    assert _core("_garbled")(_H(_re=BadRe()), "xyzzy") is False


# ---------------------------------------------------------------- try_fast_hajde_guard / resume_guard
def test_hajde_guard_fires_without_prior():
    h = _H(_HAJDE_RE=re.compile(r"^\s*hajde\s*$", re.I), _prior_task_exists=lambda sid: False)
    r = _core("try_fast_hajde_guard")(h, "Hajde")
    assert r["ok"] is True and r["fastpath"] == "hajde_clarify" and r["engine"] == "clarify"
    assert r["steps"] == 0 and r["trajectory"] == []


def test_hajde_guard_prior_or_nomatch_none():
    seen = []
    h = _H(_HAJDE_RE=re.compile(r"^\s*hajde\s*$", re.I), _prior_task_exists=lambda sid: seen.append(sid) or True)
    f = _core("try_fast_hajde_guard")
    assert f(h, "hajde", sid="S") is None and seen == ["S"]
    assert f(h, "something else") is None and seen == ["S"]
    assert f(h, None) is None


def test_hajde_guard_regex_error_none():
    class R:
        def match(self, t):
            raise RuntimeError
    h = _H(_HAJDE_RE=R(), _prior_task_exists=lambda s: False)
    assert _core("try_fast_hajde_guard")(h, "hajde") is None


def test_resume_guard():
    h = _H(_RESUME_RE=re.compile(r"^\s*(continue|nastavi)\s*$", re.I), _prior_task_exists=lambda sid: sid == "has")
    f = _core("try_fast_resume_guard")
    r = f(h, "Nastavi")
    assert r["fastpath"] == "resume_none" and r["ok"] is True and r["say"].startswith("No previous task")
    assert f(h, "continue", sid="has") is None
    assert f(h, "hello") is None


def test_guards_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("try_fast_hajde_guard")(_H(), "x")
    with pytest.raises(AttributeError):
        _core("try_fast_resume_guard")(_H(_RESUME_RE=re.compile("x")), "x")


# ---------------------------------------------------------------- _local_file_blocked
@pytest.mark.parametrize("p,exp", [
    ("/tmp/.env", True),
    ("/tmp/.env.local", True),
    ("/tmp/a.KEY", True),
    ("/tmp/a.pem", True),
    ("/tmp/a.p12", True),
    ("/tmp/a.pfx", True),
    ("/home/u/.ssh/id_rsa", True),
    ("/home/u/.ssh", False),  # guard checks dirname; files inside .ssh are blocked
    ("/home/u/.gnupg/x", True),
    ("/tmp/readme.txt", False),
    ("/tmp/env", False),
    ("", False),
    (None, False),
])
def test_local_file_blocked(p, exp):
    assert _core("_local_file_blocked")(_H(os=os), p) is exp


def test_local_file_blocked_os_error_false():
    class BadOs:
        class path:
            @staticmethod
            def basename(p):
                raise RuntimeError
    assert _core("_local_file_blocked")(_H(os=BadOs), "/x/.env") is False


def test_local_file_blocked_missing_os_eager():
    with pytest.raises(AttributeError):
        _core("_local_file_blocked")(_H(), "/x")


# ---------------------------------------------------------------- _path_in_text
def _pit(text, path, norm=lambda t: str(t).lower()):
    return _core("_path_in_text")(_H(_norm_text=norm, os=os), text, path)


@pytest.mark.parametrize("text,path,exp", [
    ("saved to /tmp/Out.txt ok", "/tmp/out.txt", True),
    ("saved out.txt ok", "/tmp/out.txt", True),
    ("saved other.txt", "/tmp/out.txt", False),
    ("", "/tmp/out.txt", False),
    ("text", "", False),
    ("text", None, False),
    ("text", "  ", False),
    ("a/", "/x/", False),
])
def test_path_in_text(text, path, exp):
    assert _pit(text, path) is exp


def test_path_in_text_norm_error_false():
    def bad(t):
        raise RuntimeError
    assert _pit("a", "b", norm=bad) is False


# ---------------------------------------------------------------- try_fast_hands
@pytest.mark.parametrize("text,exp", [
    ("fanout who", ("who", None)),
    ("koristi fanout_smart: who", ("who", None)),
    ("Pokreni FANOUT-inventory", ("inventory", None)),
    ("izvrši fanout_smart size now", ("size", None)),
    ("fanout ping host", ("ping", None)),
    ("fanout df -h", ("df -h", None)),
    ("fanout", None),
    ("hello fanout who", None),
    ("nothing", None),
])
def test_try_fast_hands(text, exp):
    assert _core("try_fast_hands")(_H(_re=re), text) == exp


def test_try_fast_hands_non_str():
    assert _core("try_fast_hands")(_H(_re=re), 123) is None
    assert _core("try_fast_hands")(_H(_re=re), None) is None


# ---------------------------------------------------------------- try_fast_crew
def _crew_h(off=False, blocked=False):
    return _H(_CREW_META_RE=re.compile(r"\bmeta\b"),
              _CREW_RE=re.compile(r"^\s*(eksperti|strucnjaci|crew)\b", re.I),
              _CREW_STRIP_RE=re.compile(r"^\s*(eksperti|strucnjaci|crew)\s*[:\-]?\s*", re.I),
              _FASTPATH_STOP_Q={"sta", "ko"},
              _fastpath_blocked=lambda t, internal=True: blocked,
              _fastpath_off=lambda: off,
              _folda=lambda s: s)


def test_try_fast_crew_goal():
    assert _core("try_fast_crew")(_crew_h(), "Crew: napravi plan za web?") == "napravi plan za web"


@pytest.mark.parametrize("kw", [{"off": True}, {"blocked": True}])
def test_try_fast_crew_gated(kw):
    assert _core("try_fast_crew")(_crew_h(**kw), "crew napravi plan") is None


def test_try_fast_crew_blocked_called_with_internal_false():
    calls = []
    h = _crew_h()
    h._fastpath_blocked = lambda t, internal=True: calls.append(internal) or False
    _core("try_fast_crew")(h, "crew napravi plan")
    assert calls == [False]


@pytest.mark.parametrize("text", ["crew", "crew abc", "crew sta je ovo", "crew ko radi", "hello", "crew meta stuff", "", None])
def test_try_fast_crew_negative(text):
    assert _core("try_fast_crew")(_crew_h(), text) is None


# ---------------------------------------------------------------- try_fast_web
def _web_h(off=False):
    return _H(_WEB_RE=re.compile(r"^\s*(?:pretrazi web|googleaj)\s*[:\-]?\s*(.+)", re.I),
              _fastpath_off=lambda: off, _folda=lambda s: s)


@pytest.mark.parametrize("text,exp", [
    ("pretrazi web python asyncio?", "python asyncio"),
    ("googleaj: vrijeme sarajevo.", "vrijeme sarajevo"),
    ("pretrazi web napravi excel", None),
    ("pretrazi web pdf o nečemu", None),
    ("pretrazi web i pošalji", None),
    ("hello", None),
    ("", None),
    (None, None),
    ("pretrazi web ?", None),
])
def test_try_fast_web(text, exp):
    assert _core("try_fast_web")(_web_h(), text) == exp


def test_try_fast_web_off():
    assert _core("try_fast_web")(_web_h(off=True), "googleaj x") is None


# ---------------------------------------------------------------- _business_signal
@pytest.mark.parametrize("text,exp", [
    ("napravi fakturu za kupca", True),
    ("stanje zaliha", True),
    ("pdv za mjesec", True),
    ("PONUDA za kupca", True),
    ("daj sql upit", True),
    ("kako se piše riječ faktura", False),
    ("šta znači pojam kupac", False),
    ("hello world", False),
    ("", False),
    (None, False),
])
def test_business_signal(text, exp):
    h = _H(_re=re, _typo_fix=lambda t: t)
    assert _core("_business_signal")(h, text) is exp


def test_business_signal_uses_typo_fix_and_error():
    h = _H(_re=re, _typo_fix=lambda t: "faktura")
    assert _core("_business_signal")(h, "xx") is True

    def bad(t):
        raise RuntimeError
    assert _core("_business_signal")(_H(_re=re, _typo_fix=bad), "faktura") is False


# ---------------------------------------------------------------- _stop_register_sid
def _stop_h(maxn=3, key=lambda t: t):
    return _H(_STOP_SID_CLIENT={}, _STOP_SID_CLIENT_LOCK=threading.Lock(), _STOP_SID_CLIENT_MAX=maxn,
              _stop_client_key=key)


def test_stop_register_basic():
    h = _stop_h()
    _core("_stop_register_sid")(h, "s1", "tok")
    assert h._STOP_SID_CLIENT == {"s1": "tok"}


def test_stop_register_skips_empty():
    h = _stop_h()
    f = _core("_stop_register_sid")
    f(h, "", "tok")
    f(h, None, "tok")
    f(h, "s", "")
    f(h, "s", None)
    assert h._STOP_SID_CLIENT == {}


def test_stop_register_evicts_oldest():
    h = _stop_h(maxn=2)
    f = _core("_stop_register_sid")
    for i in range(4):
        f(h, "s%d" % i, "t")
    assert list(h._STOP_SID_CLIENT) == ["s2", "s3"]


def test_stop_register_sid_coerced_str():
    h = _stop_h()
    _core("_stop_register_sid")(h, 5, "t")
    assert "5" in h._STOP_SID_CLIENT


def test_stop_register_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("_stop_register_sid")(_H(), "s", "t")


# ---------------------------------------------------------------- _export_scrub_deep
def _scrub_h():
    h = _H(_secret_scrub=lambda s: s.replace("SECRET", "***"))
    h._export_scrub_deep = lambda v: _core("_export_scrub_deep")(h, v)
    return h


def test_export_scrub_deep_nested():
    h = _scrub_h()
    v = {"a": "SECRET x", "b": ["SECRET", {"c": "SECRET"}, 5, None], "d": 1.5}
    assert h._export_scrub_deep(v) == {"a": "*** x", "b": ["***", {"c": "***"}, 5, None], "d": 1.5}
    assert v["a"] == "SECRET x"


def test_export_scrub_deep_scalars_passthrough():
    h = _scrub_h()
    for v in (1, None, True, (1, 2)):
        assert h._export_scrub_deep(v) == v


def test_export_scrub_deep_scrub_error_keeps_string():
    def bad(s):
        raise RuntimeError
    h = _H(_secret_scrub=bad)
    h._export_scrub_deep = lambda v: _core("_export_scrub_deep")(h, v)
    assert h._export_scrub_deep(["abc"]) == ["abc"]


def test_export_scrub_deep_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("_export_scrub_deep")(_H(_secret_scrub=lambda s: s), "x")


# ---------------------------------------------------------------- _read_mark
def _rm_h():
    return _H(_READ_FILES={}, _READ_FILES_LOCK=threading.Lock(), os=os)


def test_read_mark_adds_abspath():
    h = _rm_h()
    _core("_read_mark")(h, "s", "rel/x.txt")
    assert h._READ_FILES == {"s": {os.path.abspath("rel/x.txt")}}


def test_read_mark_none_sid_empty_key():
    h = _rm_h()
    _core("_read_mark")(h, None, "/a")
    assert list(h._READ_FILES) == [""]


def test_read_mark_clears_large_set():
    h = _rm_h()
    h._READ_FILES["s"] = {"/p%d" % i for i in range(401)}
    _core("_read_mark")(h, "s", "/new")
    assert h._READ_FILES["s"] == {"/new"}


def test_read_mark_evicts_oldest_session():
    h = _rm_h()
    for i in range(301):
        h._READ_FILES["s%d" % i] = {"/x"}
    _core("_read_mark")(h, "new", "/y")
    assert "s0" not in h._READ_FILES and "new" in h._READ_FILES
    assert len(h._READ_FILES) == 301


def test_read_mark_errors_swallowed():
    h = _H(_READ_FILES=None, _READ_FILES_LOCK=threading.Lock(), os=os)
    assert _core("_read_mark")(h, "s", "/a") is None


# ---------------------------------------------------------------- update extract / bundle
def test_safe_extract_tar_ok(tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("hello")
    tp = tmp_path / "x.tar.gz"
    with tarfile.open(tp, "w:gz") as t:
        t.add(src, arcname="dir/a.txt")
    dest = tmp_path / "out"
    dest.mkdir()
    _core("_update_safe_extract_tar")(_H(os=os), str(tp), str(dest))
    assert (dest / "dir" / "a.txt").read_text() == "hello"


def test_safe_extract_tar_traversal_blocked(tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("evil")
    tp = tmp_path / "x.tar"
    with tarfile.open(tp, "w") as t:
        t.add(src, arcname="../escaped.txt")
    dest = tmp_path / "out"
    dest.mkdir()
    with pytest.raises(Exception):
        _core("_update_safe_extract_tar")(_H(os=os), str(tp), str(dest))
    assert not (tmp_path / "escaped.txt").exists()


def test_safe_extract_tar_missing_file(tmp_path):
    with pytest.raises(Exception):
        _core("_update_safe_extract_tar")(_H(os=os), str(tmp_path / "nope.tar"), str(tmp_path))


def test_safe_extract_zip_ok(tmp_path):
    zp = tmp_path / "x.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("d/a.txt", "hi")
    dest = tmp_path / "out"
    dest.mkdir()
    _core("_update_safe_extract_zip")(_H(os=os), str(zp), str(dest))
    assert (dest / "d" / "a.txt").read_text() == "hi"


@pytest.mark.parametrize("name", ["../evil.txt", "a/../../evil.txt", "/abs.txt", "\\abs.txt", "a\\..\\..\\evil"])
def test_safe_extract_zip_unsafe(tmp_path, name):
    zp = tmp_path / "x.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr(name, "x")
    dest = tmp_path / "out"
    dest.mkdir()
    with pytest.raises(ValueError, match="unsafe zip path"):
        _core("_update_safe_extract_zip")(_H(os=os), str(zp), str(dest))
    assert list(dest.iterdir()) == []


def test_safe_extract_zip_bad_file(tmp_path):
    p = tmp_path / "bad.zip"
    p.write_text("not a zip")
    with pytest.raises(zipfile.BadZipFile):
        _core("_update_safe_extract_zip")(_H(os=os), str(p), str(tmp_path))


def test_update_find_bundle_prefers_exe_dir(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "VERSION").write_text("1")
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "version").write_text("1")
    (tmp_path / "b" / "GamaCode.exe").write_text("")
    assert _core("_update_find_bundle")(_H(os=os), str(tmp_path)) == str(tmp_path / "b")


def test_update_find_bundle_fallback_version_only(tmp_path):
    (tmp_path / "z").mkdir()
    (tmp_path / "z" / "Version").write_text("1")
    assert _core("_update_find_bundle")(_H(os=os), str(tmp_path)) == str(tmp_path / "z")


def test_update_find_bundle_none(tmp_path):
    (tmp_path / "f.txt").write_text("")
    assert _core("_update_find_bundle")(_H(os=os), str(tmp_path)) == ""
    assert _core("_update_find_bundle")(_H(os=os), str(tmp_path / "missing")) == ""


def test_update_fns_missing_os_eager():
    for n, a in (("_update_safe_extract_tar", ("x", "y")), ("_update_safe_extract_zip", ("x", "y")),
                 ("_update_find_bundle", ("x",))):
        with pytest.raises(AttributeError):
            _core(n)(_H(), *a)


# ---------------------------------------------------------------- _rewind_save
def _rw_h(tmp_path, maxn=3):
    d = str(tmp_path / "rw")
    return _H(_REWIND_DIR=d, _REWIND_MAX=maxn, _rewind_path=lambda sid: os.path.join(d, "%s.jsonl" % sid),
              json=json, os=os, threading=threading), d


def test_rewind_save_writes_last_n(tmp_path):
    h, d = _rw_h(tmp_path)
    recs = [{"i": i, "t": "č"} for i in range(5)]
    assert _core("_rewind_save")(h, "s", recs) is True
    lines = Path(d, "s.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["i"] for x in lines] == [2, 3, 4]
    assert "č" in lines[0]
    assert [p.name for p in Path(d).iterdir()] == ["s.jsonl"]


def test_rewind_save_default_str_and_empty(tmp_path):
    h, d = _rw_h(tmp_path)
    f = _core("_rewind_save")
    assert f(h, "s", [{"p": Path("/x")}]) is True
    assert json.loads(Path(d, "s.jsonl").read_text()) == {"p": "/x"}
    assert f(h, "e", []) is True
    assert Path(d, "e.jsonl").read_text() == ""


def test_rewind_save_failure_false(tmp_path):
    h, d = _rw_h(tmp_path)
    assert _core("_rewind_save")(h, "s", None) is False
    (tmp_path / "file").write_text("x")
    h2 = _H(**dict(vars(h), _REWIND_DIR=str(tmp_path / "file")))
    assert _core("_rewind_save")(h2, "s", []) is False


def test_rewind_save_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("_rewind_save")(_H(), "s", [])


# ---------------------------------------------------------------- _compact_tokens
def _ct_h(model="m", thr=lambda m: 1234, cfg=None):
    return _H(CONFIG=cfg if cfg is not None else {"model": "cfgmodel"}, _compact_threshold=thr,
              _sess_model_get=lambda sid: model, os=os)


def test_compact_tokens_env_override(monkeypatch):
    monkeypatch.setenv("GAMA_COMPACT_TOKENS", "5000")
    assert _core("_compact_tokens")(_ct_h()) == 5000
    monkeypatch.setenv("GAMA_COMPACT_TOKENS", "10")
    assert _core("_compact_tokens")(_ct_h()) == 2000


def test_compact_tokens_bad_env_falls_through(monkeypatch):
    monkeypatch.setenv("GAMA_COMPACT_TOKENS", "abc")
    assert _core("_compact_tokens")(_ct_h()) == 1234


def test_compact_tokens_threshold_model_selection(monkeypatch):
    monkeypatch.delenv("GAMA_COMPACT_TOKENS", raising=False)
    seen = []
    h = _ct_h(model="sessmodel", thr=lambda m: seen.append(m) or 99)
    assert _core("_compact_tokens")(h, "sid") == 99
    h2 = _ct_h(model=None, thr=lambda m: seen.append(m) or 98)
    assert _core("_compact_tokens")(h2) == 98
    assert seen == ["sessmodel", "cfgmodel"]


def test_compact_tokens_error_default(monkeypatch):
    monkeypatch.delenv("GAMA_COMPACT_TOKENS", raising=False)

    def bad(m):
        raise RuntimeError
    assert _core("_compact_tokens")(_ct_h(thr=bad)) == 60000


def test_compact_tokens_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("_compact_tokens")(_H(CONFIG={}))
