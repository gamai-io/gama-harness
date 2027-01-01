"""Batch 110 (group B): wrappers in gama_harness.py forward to gama_core packages."""
import inspect
import json
import os
import re
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from gama_core.fastpath.try_fast_find_func import try_fast_find_func
from gama_core.integrations.cascade_note import _cascade_note
from gama_core.llm.multi_ask import multi_ask
from gama_core.memory.brain_beat import _brain_beat
from gama_core.memory.ms_task_resume_text import _ms_task_resume_text
from gama_core.memory.ref_global_newest import _ref_global_newest
from gama_core.plugins.plugin_signature import _plugin_signature
from gama_core.sessions.session_context_guard import _session_context_guard
from gama_core.text.compact_summary_text import _compact_summary_text
from gama_core.text.feedback_summary import _feedback_summary
from gama_core.tools.code_project_dir import _code_project_dir
from gama_core.tools.coerce_tool_args import _coerce_tool_args
from gama_core.validation.green_after_last_write import _green_after_last_write
from gama_core.validation.nouvId_guard import _nouvId_guard
from gama_core.validation.traj_tests_after_last_change import _traj_tests_after_last_change


@pytest.fixture(scope="module")
def gh():
    try:
        import gama_harness
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness not importable: %s" % e)
    return gama_harness


# ---------------------------------------------------------------- wrappers
WRAPPERS = [
    ("_cascade_note", "_cascade_note_core", ("t", {"o": 1}), ("t", {"o": 1}), {}),
    ("_coerce_tool_args", "_coerce_tool_args_core", ("web", {"n": "5"}), ("web", {"n": "5"}), {}),
    ("_session_context_guard", "_session_context_guard_core", ("s", "t", "sid"), ("s", "t", "sid"), {}),
    ("try_fast_find_func", "try_fast_find_func_core", ("t",), ("t",), {}),
    ("_ref_global_newest", "_ref_global_newest_core", (), (), {}),
    ("_traj_tests_after_last_change", "_traj_tests_after_last_change_core", ({"x": 1},), ({"x": 1},), {}),
    ("_nouvId_guard", "_nouvId_guard_core", ("s", "t"), ("s", "t"), {}),
    ("_code_project_dir", "_code_project_dir_core", ("t",), ("t",), {"traj": None}),
    ("_ms_task_resume_text", "_ms_task_resume_text_core", ("sid",), ("sid",), {}),
    ("multi_ask", "multi_ask_core", ("q",), ("q",), {"timeout": 120}),
    ("_brain_beat", "_brain_beat_core", ("a", "s", "act"), ("a", "s", "act"), {}),
    ("_compact_summary_text", "_compact_summary_text_core", ([1],), ([1],), {}),
    ("_feedback_summary", "_feedback_summary_core", (), (), {"days": 7}),
    ("_green_after_last_write", "_green_after_last_write_core", ([1],), ([1],), {}),
    ("_plugin_signature", "_plugin_signature_core", (), (), {}),
]


@pytest.mark.parametrize("name,alias,args,exp_args,exp_kwargs", WRAPPERS)
def test_wrapper_forwards_harness_module(gh, monkeypatch, name, alias, args, exp_args, exp_kwargs):
    calls = []

    def rec(*a, **k):
        calls.append((a, k))
        return "SENTINEL"

    fn = getattr(gh, name)
    if getattr(fn, "__name__", None) != name:
        if gh._external_profile():
            pytest.skip("fastpath gate overrides try_fast_* wrapper in external profile")
        pytest.fail("unexpected wrapper override: %s" % name)
    monkeypatch.setattr(gh, alias, rec)
    assert getattr(gh, name)(*args) == "SENTINEL"
    (a, k), = calls
    assert a[0] is sys.modules[gh.__name__]
    assert a[1:] == exp_args
    assert k == exp_kwargs


def test_wrapper_custom_params_forwarded(gh, monkeypatch):
    calls = []
    monkeypatch.setattr(gh, "_code_project_dir_core", lambda *a, **k: calls.append((a, k)) or 1)
    monkeypatch.setattr(gh, "multi_ask_core", lambda *a, **k: calls.append((a, k)) or 2)
    monkeypatch.setattr(gh, "_feedback_summary_core", lambda *a, **k: calls.append((a, k)) or 3)
    assert gh._code_project_dir("t", traj=[1]) == 1
    assert gh.multi_ask("q", timeout=9) == 2
    assert gh._feedback_summary(days=30) == 3
    assert calls[0][1] == {"traj": [1]}
    assert calls[1][1] == {"timeout": 9}
    assert calls[2][1] == {"days": 30}


def test_wrappers_are_core_aliases(gh):
    assert gh._cascade_note_core is _cascade_note
    assert gh._coerce_tool_args_core is _coerce_tool_args
    assert gh._session_context_guard_core is _session_context_guard
    if not gh._external_profile():
        assert gh.try_fast_find_func_core is try_fast_find_func
    assert gh._ref_global_newest_core is _ref_global_newest
    assert gh._traj_tests_after_last_change_core is _traj_tests_after_last_change
    assert gh._nouvId_guard_core is _nouvId_guard
    assert gh._code_project_dir_core is _code_project_dir
    assert gh._ms_task_resume_text_core is _ms_task_resume_text
    assert gh.multi_ask_core is multi_ask
    assert gh._brain_beat_core is _brain_beat
    assert gh._compact_summary_text_core is _compact_summary_text
    assert gh._feedback_summary_core is _feedback_summary
    assert gh._green_after_last_write_core is _green_after_last_write
    assert gh._plugin_signature_core is _plugin_signature


# ---------------------------------------------------------------- signatures
def test_core_signatures():
    def sig(f):
        return [(p.name, p.default) for p in inspect.signature(f).parameters.values()]
    E = inspect.Parameter.empty
    assert sig(_cascade_note) == [("harness", E), ("text", E), ("out", E)]
    assert sig(_coerce_tool_args) == [("harness", E), ("name", E), ("args", E)]
    assert sig(_session_context_guard) == [("harness", E), ("say", E), ("text", E), ("sid", E)]
    assert sig(try_fast_find_func) == [("harness", E), ("text", E)]
    assert sig(_ref_global_newest) == [("harness", E)]
    assert sig(_traj_tests_after_last_change) == [("harness", E), ("out", E)]
    assert sig(_nouvId_guard) == [("harness", E), ("say", E), ("text", E)]
    assert sig(_code_project_dir) == [("harness", E), ("text", E), ("traj", None)]
    assert sig(_ms_task_resume_text) == [("harness", E), ("sid", E)]
    assert sig(multi_ask) == [("harness", E), ("question", E), ("timeout", 120)]
    assert sig(_brain_beat) == [("harness", E), ("agent", E), ("sid", E), ("activity", E)]
    assert sig(_compact_summary_text) == [("harness", E), ("msgs", E)]
    assert sig(_feedback_summary) == [("harness", E), ("days", 7)]
    assert sig(_green_after_last_write) == [("harness", E), ("traj", E)]
    assert sig(_plugin_signature) == [("harness", E)]


# ---------------------------------------------------------------- _cascade_note
class FakeVC:
    def __init__(self, refuted=0):
        self.refuted = refuted

    def split_claims(self, say):
        return ["c1", "c2"]

    def verify_claims(self, claims, evidence=None):
        self.evidence = evidence
        return {"counts": {"claims": 2, "supported": 2 - self.refuted, "refuted": self.refuted, "unknown": 0},
                "decision": "x"}


def _cn_h(vc):
    return SimpleNamespace(_cascade_mod=lambda: vc, json=json, os=os)


LONG = "x" * 130


def test_cascade_off_by_default(monkeypatch):
    monkeypatch.delenv("GAMA_VERIFY_CASCADE", raising=False)
    out = {"ok": True, "say": LONG}
    assert _cascade_note(_cn_h(FakeVC(1)), "t", out) is None
    assert "verify_cascade" not in out


def test_cascade_refuted_appends_note(monkeypatch):
    monkeypatch.setenv("GAMA_VERIFY_CASCADE", "on")
    vc = FakeVC(1)
    out = {"ok": True, "say": LONG, "trajectory": [{"tool": "a"}] * 10}
    _cascade_note(_cn_h(vc), "t", out)
    assert out["verify_cascade"]["refuted"] == 1
    assert "1/2" in out["say"]
    assert len(vc.evidence) == 8


def test_cascade_no_refuted_keeps_say(monkeypatch):
    monkeypatch.setenv("GAMA_VERIFY_CASCADE", "1")
    out = {"ok": True, "say": LONG}
    _cascade_note(_cn_h(FakeVC(0)), "t", out)
    assert out["say"] == LONG and out["verify_cascade"]["supported"] == 2


@pytest.mark.parametrize("out", [None, "str", {"ok": False, "say": LONG}, {"ok": True, "say": "short"}])
def test_cascade_skips(monkeypatch, out):
    monkeypatch.setenv("GAMA_VERIFY_CASCADE", "1")
    _cascade_note(_cn_h(FakeVC(1)), "t", out)
    if isinstance(out, dict):
        assert "verify_cascade" not in out


def test_cascade_no_module_or_error(monkeypatch):
    monkeypatch.setenv("GAMA_VERIFY_CASCADE", "1")
    out = {"ok": True, "say": LONG}
    _cascade_note(_cn_h(None), "t", out)
    assert "verify_cascade" not in out

    def boom():
        raise RuntimeError
    _cascade_note(SimpleNamespace(_cascade_mod=boom, json=json, os=os), "t", out)
    assert out["say"] == LONG


# ---------------------------------------------------------------- _coerce_tool_args
TOOLS = [{"function": {"name": "web", "parameters": {"properties": {
    "n": {"type": "integer"}, "f": {"type": "number"}, "b": {"type": "boolean"},
    "arr": {"type": "array"}, "s": {"type": "string"}}}}}]


def _ct_h(tools=TOOLS):
    return SimpleNamespace(all_tools=lambda: tools, json=json, re=re)


def test_coerce_types():
    r = _coerce_tool_args(_ct_h(), "web", {"n": "5", "f": "2.5", "b": "Yes", "arr": "[1,2]", "s": "7"})
    assert r == {"n": 5, "f": 2.5, "b": True, "arr": [1, 2], "s": "7"}
    assert isinstance(r["n"], int)


def test_coerce_boundary_and_invalid():
    h = _ct_h()
    assert _coerce_tool_args(h, "web", {"n": "-3"})["n"] == -3
    assert _coerce_tool_args(h, "web", {"n": "5.9"})["n"] == 5
    assert _coerce_tool_args(h, "web", {"n": "abc"})["n"] == "abc"
    assert _coerce_tool_args(h, "web", {"b": "maybe"})["b"] == "maybe"
    assert _coerce_tool_args(h, "web", {"b": "0"})["b"] is False
    assert _coerce_tool_args(h, "web", {"arr": "[bad"})["arr"] == "[bad"
    assert _coerce_tool_args(h, "web", {"arr": "{}"})["arr"] == "{}"


def test_coerce_passthrough():
    h = _ct_h()
    a = {"n": "5"}
    assert _coerce_tool_args(h, "unknown", a) == {"n": "5"}
    assert _coerce_tool_args(h, "web", "notdict") == "notdict"
    assert _coerce_tool_args(h, "web", {"n": 5}) == {"n": 5}
    orig = {"n": "5"}
    _coerce_tool_args(h, "web", orig)
    assert orig == {"n": "5"}  # input not mutated

    def boom():
        raise RuntimeError
    assert _coerce_tool_args(SimpleNamespace(all_tools=boom, json=json, re=re), "web", a) is a


# ---------------------------------------------------------------- _session_context_guard
DENY = re.compile(r"(?i)nemam pristup prethodnim")


def _sg_h(msgs):
    return SimpleNamespace(_SESS_DENY_RE=DENY, _re=re, _sess_msgs=lambda sid: msgs)


def test_session_guard_no_deny_passthrough():
    assert _session_context_guard(_sg_h([]), "hello", "t", "s") == ("hello", False)
    assert _session_context_guard(_sg_h([]), "", "t", "s") == ("", False)
    assert _session_context_guard(_sg_h([]), None, "t", "s") == ("", False)


def test_session_guard_empty_session_replaced():
    s, hit = _session_context_guard(_sg_h([]), "a\nNemam pristup prethodnim porukama\nb", "t", "s")
    assert hit is True
    assert s == "a\nOva sesija je nova — nemam prethodnih poruka.\nb"


def test_session_guard_shows_last_six():
    msgs = [{"role": "user" if i % 2 else "assistant", "content": "m%d" % i} for i in range(10)]
    s, hit = _session_context_guard(_sg_h(msgs), "Nemam pristup prethodnim", "current", "s")
    assert hit
    assert "zadnjih 6 poruka" in s
    assert "m9" in s and "m4" in s and "m3" not in s
    assert "- ti: m9" in s and "- ja: m8" in s


def test_session_guard_excludes_current_text_and_deny_msgs():
    msgs = [{"role": "user", "content": "cur"}, {"role": "assistant", "content": "nemam pristup prethodnim"}]
    s, hit = _session_context_guard(_sg_h(msgs), "Nemam pristup prethodnim", "cur", "s")
    assert hit and "nova" in s


def test_session_guard_drops_dogovor_lines():
    msgs = [{"role": "user", "content": "hi"}]
    s, _ = _session_context_guard(_sg_h(msgs), "Nemam pristup prethodnim\nReci mi dogovor", "t", "s")
    assert "dogovor" not in s


# ---------------------------------------------------------------- try_fast_find_func
def _ff_h(off=False):
    return SimpleNamespace(_fastpath_off=lambda: off, _re=re, os=os)


def test_find_func_hits(tmp_path, monkeypatch):
    (tmp_path / "workspace").mkdir()
    (tmp_path / "workspace" / "a.py").write_text("x=1\n\ndef foo_bar(x):\n    pass\n")
    (tmp_path / "workspace" / "b.py").write_text("class foo_bar:\n  pass\n")
    (tmp_path / "workspace" / "c.txt").write_text("def foo_bar")
    monkeypatch.chdir(tmp_path)
    r = try_fast_find_func(_ff_h(), "nadji u grafu koda funkciju `foo_bar`")
    assert r["ok"] and r["fastpath"] == "find_func" and r["steps"] == 1
    assert "a.py:2" in r["say"] and "b.py:1" in r["say"] and "c.txt" not in r["say"]


def test_find_func_negative(tmp_path, monkeypatch):
    (tmp_path / "workspace").mkdir()
    (tmp_path / "workspace" / "a.py").write_text("def other(): pass\n")
    monkeypatch.chdir(tmp_path)
    h = _ff_h()
    assert try_fast_find_func(h, "nadji u grafu koda funkciju missing_fn") is None
    assert try_fast_find_func(h, "funkciju other") is None  # no graf/kod keyword
    assert try_fast_find_func(h, "bez pogodaka") is None
    assert try_fast_find_func(h, None) is None
    assert try_fast_find_func(_ff_h(off=True), "nadji u grafu koda funkciju other") is None


def test_find_func_caps_five_and_missing_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert try_fast_find_func(_ff_h(), "kod funkciju abcdef") is None  # no workspace dir -> None
    (tmp_path / "workspace").mkdir()
    (tmp_path / "workspace" / "a.py").write_text("".join("def dup_fn(): pass\n" for _ in range(8)))
    r = try_fast_find_func(_ff_h(), "kod funkciju dup_fn")
    assert r["say"].count("a.py:") == 5


# ---------------------------------------------------------------- _ref_global_newest
def test_ref_global_newest(tmp_path, monkeypatch):
    base = tmp_path / ".agents" / "memory"
    (base / "transakcije").mkdir(parents=True)
    (base / "gama").mkdir()
    (base / "transakcije" / "log-2026-01-01.md").write_text("ref ABC [2026-01-05]\nskill ref XYZ\n")
    (base / "gama" / "t-2026-02-02.md").write_text("ref NEWV\nfp-option ref BAD\n")
    (base / "gama" / "bug-2026-03-03.md").write_text("ref SKIP\n")
    h = SimpleNamespace(_re=re, os=os, _ref_value_from=lambda ln: ln.split()[1] if len(ln.split()) > 1 else None)
    monkeypatch.setenv("HOME", str(tmp_path))
    # sorted path order: gama/t-2026-02-02.md then transakcije/log-2026-01-01.md; last matching file wins
    assert _ref_global_newest(h) == ("2026-01-05", "ABC")


def test_ref_global_newest_none(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    h = SimpleNamespace(_re=re, os=os, _ref_value_from=lambda ln: None)
    assert _ref_global_newest(h) is None

    def boom(ln):
        raise RuntimeError
    base = tmp_path / ".agents" / "memory" / "gama"
    base.mkdir(parents=True)
    (base / "a.md").write_text("ref 1\n")
    assert _ref_global_newest(SimpleNamespace(_re=re, os=os, _ref_value_from=boom)) is None


# ---------------------------------------------------------------- _traj_tests_after_last_change
def _tt_h():
    return SimpleNamespace(_VERIFY_MUT_TOOLS={"fs_write", "fs_edit"}, json=json, re=re)


def test_traj_tests_after_change():
    h = _tt_h()
    f = _traj_tests_after_last_change
    assert f(h, {"trajectory": [{"tool": "fs_write", "ok": True},
                                {"tool": "test_run", "ok": True, "tests_ran": True}]}) is True
    assert f(h, {"trajectory": [{"tool": "test_run", "ok": True, "tests_ran": True},
                                {"tool": "fs_edit", "ok": True}]}) is False
    # failed mutation ignored
    assert f(h, {"trajectory": [{"tool": "test_run", "ok": True, "tests_ran": True},
                                {"tool": "fs_edit", "ok": False}]}) is True
    assert f(h, {"trajectory": [{"tool": "test_run", "ok": False, "tests_ran": True}]}) is False
    assert f(h, {"trajectory": [{"tool": "test_run", "ok": True, "tests_ran": False}]}) is False


def test_traj_tests_detect_from_result_and_shell():
    h = _tt_h()
    f = _traj_tests_after_last_change
    assert f(h, {"trajectory": [{"tool": "test_run", "result": {"out": "3 passed"}}]}) is True
    assert f(h, {"trajectory": [{"tool": "test_run", "result": {"out": "collected 3 items"}}]}) is True
    assert f(h, {"trajectory": [{"tool": "test_run", "result": {"out": "nothing"}}]}) is False
    assert f(h, {"trajectory": [{"tool": "run", "args": {"cmd": "pytest -q"}, "result": {"rc": 0}}]}) is True
    assert f(h, {"trajectory": [{"tool": "run", "args": {"cmd": "pytest -q"}, "result": {"rc": 1}}]}) is False
    assert f(h, {"trajectory": [{"tool": "run", "args": {"cmd": "pytest"}, "rc": 0}]}) is True


def test_traj_tests_empty_and_errors():
    h = _tt_h()
    f = _traj_tests_after_last_change
    assert f(h, None) is False
    assert f(h, {}) is False
    assert f(h, {"trajectory": ["junk", 3]}) is False
    with pytest.raises(AttributeError):
        f(SimpleNamespace(), {"trajectory": []})


# ---------------------------------------------------------------- _nouvId_guard
NOPOSTOJI = re.compile(r"(?i)alati ne postoje")
NOUVID = re.compile(r"(?i)nemam uvid")


def _ng_h():
    return SimpleNamespace(_NOPOSTOJI_RE=NOPOSTOJI, _NOUVID_RE=NOUVID, re=re)


def test_nouvid_not_capability_question_passthrough():
    assert _nouvId_guard(_ng_h(), "alati ne postoje", "koliko je sati") == "alati ne postoje"


def test_nouvid_tool_error_passthrough():
    s = "alati ne postoje, unauthorized"
    assert _nouvId_guard(_ng_h(), s, "koje alate imas") == s


def test_nouvid_nopostoji_prefix():
    r = _nouvId_guard(_ng_h(), "alati ne postoje", "koje alate imas")
    assert r.startswith("Alati postoje i rade") and r.endswith("alati ne postoje")


def test_nouvid_no_match_and_empty():
    assert _nouvId_guard(_ng_h(), "sve ok", "koje alate imas") == "sve ok"
    assert _nouvId_guard(_ng_h(), "", "koje alate imas") == ""
    assert _nouvId_guard(_ng_h(), None, "koje alate imas") is None


def test_nouvid_broken_harness_raises_attr_error():
    with pytest.raises(AttributeError):
        _nouvId_guard(SimpleNamespace(), "x", "y")


def test_nouvid_uvid_message_no_network(monkeypatch):
    import urllib.request as ur

    def no_net(*a, **k):
        raise OSError("blocked")
    monkeypatch.setattr(ur, "urlopen", no_net)
    r = _nouvId_guard(_ng_h(), "nemam uvid u sistem", "koje alate imas")
    assert r.startswith("Imam uvid u sistem")
    assert "Reci tacno sta da izvucem" in r
    assert "Zadnji dogadjaji" not in r


# ---------------------------------------------------------------- _code_project_dir
def _cp_h(paths):
    return SimpleNamespace(_code_paths_from=lambda t, traj: paths, _re=re, os=os)


def test_code_project_dir_marker(tmp_path):
    proj = tmp_path / "p"
    (proj / "src").mkdir(parents=True)
    (proj / "pyproject.toml").write_text("")
    f = proj / "src" / "m.py"
    f.write_text("")
    assert _code_project_dir(_cp_h([str(f)]), "t") == str(proj)


def test_code_project_dir_deepest_marker_wins(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "a" / "b"
    b.mkdir(parents=True)
    (a / ".git").mkdir()
    (b / "package.json").write_text("{}")
    fa = a / "x.py"
    fa.write_text("")
    fb = b / "y.py"
    fb.write_text("")
    assert _code_project_dir(_cp_h([str(fa), str(fb)]), "t") == str(b)


def test_code_project_dir_no_marker_uses_dirname(tmp_path):
    d = tmp_path / "plain"
    d.mkdir()
    f = d / "x.py"
    f.write_text("")
    r = _code_project_dir(_cp_h([str(f)]), "t")
    assert r and os.path.isdir(r) and str(f).startswith(r)


def test_code_project_dir_nonexistent_paths_filtered(tmp_path):
    h = _cp_h([str(tmp_path / "nope.py")])
    assert _code_project_dir(h, "no paths here") == os.getcwd()


def test_code_project_dir_text_path_fallback(tmp_path):
    d = tmp_path / "dd"
    d.mkdir()
    assert _code_project_dir(_cp_h([]), "pogledaj %s/file.py" % d) == str(d)
    assert _code_project_dir(_cp_h([]), "pogledaj /no/such/dirx/file.py") == ""


def test_code_project_dir_error_returns_cwd():
    def boom(t, traj):
        raise RuntimeError
    h = SimpleNamespace(_code_paths_from=boom, _re=re, os=os)
    assert _code_project_dir(h, "t") == os.getcwd()


# ---------------------------------------------------------------- _ms_task_resume_text
class FakePub:
    def __init__(self, st):
        self.st = st
        self.sids = []

    def load_task(self, sid):
        self.sids.append(sid)
        return self.st


def _ms_h(st, ext=True):
    return SimpleNamespace(_PUBMEM=FakePub(st), _external_profile=lambda: ext, os=os)


def test_ms_resume_full():
    st = {"goal": "Build X", "status": "running",
          "plan": [{"text": "a", "status": "done"}, {"text": "b", "status": "todo"}],
          "last_tool": {"name": "fs_write", "ok": True, "args": {"p": 1}},
          "files_touched": ["/a/b/c.py", "/d/e.py"],
          "last_test": {"cmd": "pytest", "rc": 0, "ok": True},
          "open_items": ["o1", "o2"]}
    h = _ms_h(st)
    r = _ms_task_resume_text(h, "sid1")
    assert h._PUBMEM.sids == ["sid1"]
    assert r.startswith("NASTAVAK ISTOG ZADATKA: Build X")
    assert "plan: a [done]; b [todo]" in r
    assert "zadnji alat: fs_write ok=True" in r
    assert "fajlovi: c.py, e.py" in r
    assert "zadnji test: pytest rc=0 ok=True" in r
    assert "otvoreno: o1; o2" in r
    assert r.endswith("ponovo zada zadatak.")


def test_ms_resume_completed_and_empty():
    assert _ms_task_resume_text(_ms_h({"goal": "G", "status": "completed"}), "s") == "ZADATAK_JE_ZAVRSEN:G"
    assert _ms_task_resume_text(_ms_h(None), "s") == ""
    assert _ms_task_resume_text(_ms_h({"goal": "  "}), "s") == ""
    assert _ms_task_resume_text(_ms_h({}), "s") == ""
    h = SimpleNamespace(_PUBMEM=None, _external_profile=lambda: True, os=os)
    assert _ms_task_resume_text(h, "s") == ""


def test_ms_resume_minimal_and_bad_data():
    r = _ms_task_resume_text(_ms_h({"goal": "G"}), "s")
    assert r.splitlines()[0] == "NASTAVAK ISTOG ZADATKA: G" and "plan:" not in r
    assert _ms_task_resume_text(_ms_h({"goal": "G", "plan": ["bad"]}), "s") == ""  # error -> ""


# ---------------------------------------------------------------- multi_ask
class FakeResp:
    def __init__(self, data, fail=False):
        self.data, self.fail = data, fail

    def raise_for_status(self):
        if self.fail:
            raise RuntimeError("HTTP 500")

    def json(self):
        return self.data


class FakeRequests:
    def __init__(self):
        self.calls = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append((url, json, headers, timeout))
        if "bad" in url:
            return FakeResp({}, fail=True)
        return FakeResp({"choices": [{"message": {"content": "ans-" + json["model"]}}]})


def test_multi_ask_no_requests():
    h = SimpleNamespace(requests=None, _provider_list=lambda k: [], _resolve_provider_key=lambda k: k)
    assert multi_ask(h, "q") == {"ok": False, "err": "requests is not installed"}


def test_multi_ask_fake_providers():
    fr = FakeRequests()
    provs = [{"base": "http://a/v1/", "key": "K1", "model": "m1"},
             {"base": "http://bad/v1", "key": "", "model": "m2"},
             {"base": "", "model": "m3"},
             {"base": "http://c/v1"}]
    h = SimpleNamespace(requests=fr, _provider_list=lambda k: provs, _resolve_provider_key=lambda k: k)
    r = multi_ask(h, "hello", timeout=7)
    assert r["ok"] is True
    assert r["answers"]["m1"] == "ans-m1"
    assert r["answers"]["m2"].startswith("ERR ")
    assert r["answers"]["m3"] is None
    assert r["answers"]["?"] == "ans-?"
    byurl = {c[0]: c for c in fr.calls}
    c = byurl["http://a/v1/chat/completions"]
    assert c[2]["Authorization"] == "Bearer K1" and c[3] == 7
    assert c[1]["messages"] == [{"role": "user", "content": "hello"}]
    assert "Authorization" not in byurl["http://bad/v1/chat/completions"][2]


def test_multi_ask_no_providers():
    h = SimpleNamespace(requests=FakeRequests(), _provider_list=lambda k: [], _resolve_provider_key=lambda k: k)
    assert multi_ask(h, "q") == {"ok": True, "answers": {}}


# ---------------------------------------------------------------- _brain_beat
def test_brain_beat_external_profile_noop():
    last = {}
    h = SimpleNamespace(_BEAT_LAST=last, _BEAT_LOCK=threading.Lock(), _external_profile=lambda: True)
    assert _brain_beat(h, "a", "s", "x") is None
    assert last == {}


def test_brain_beat_throttle(monkeypatch):
    import urllib.request as ur

    def no_net(*a, **k):
        raise OSError("blocked")
    monkeypatch.setattr(ur, "urlopen", no_net)
    last = {}
    h = SimpleNamespace(_BEAT_LAST=last, _BEAT_LOCK=threading.Lock(), _external_profile=lambda: False)
    _brain_beat(h, "a", "s", "x")
    assert ("a", "s") in last
    t0 = last[("a", "s")]
    _brain_beat(h, "a", "s", "x")  # throttled
    assert last[("a", "s")] == t0
    last[("a", "s")] = time.time() - 10  # expired
    _brain_beat(h, "a", "s", "x")
    assert time.time() - last[("a", "s")] < 5
    _brain_beat(h, "b", "s", "x")
    assert ("b", "s") in last


def test_brain_beat_failopen():
    h = SimpleNamespace(_BEAT_LAST=None, _BEAT_LOCK=None, _external_profile=lambda: False)
    assert _brain_beat(h, "a", "s", "x") is None


# ---------------------------------------------------------------- _compact_summary_text
def _cs_h(resp=None, exc=None, dsml=False):
    seen = {}

    def llm(messages, timeout=None):
        seen["messages"], seen["timeout"] = messages, timeout
        if exc:
            raise exc
        return resp

    h = SimpleNamespace(_compact_heur_summary=lambda blob: "HEUR:%d" % len(blob),
                        _has_dsml=lambda c: dsml, llm_chat=llm)
    h.seen = seen
    return h


def test_compact_empty():
    h = _cs_h()
    assert _compact_summary_text(h, []) == ("(prazna istorija)", "fallback")
    assert _compact_summary_text(h, ["x", {"role": "tool", "content": "c"}, {"role": "user", "content": " "}]) \
        == ("(prazna istorija)", "fallback")
    assert "messages" not in h.seen


def test_compact_llm_ok():
    h = _cs_h({"ok": True, "message": {"content": "  Cilj: X  "}})
    r = _compact_summary_text(h, [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "yo"}])
    assert r == ("Cilj: X", "llm")
    assert h.seen["timeout"] == 45
    assert h.seen["messages"][1]["content"] == "user: hi\nassistant: yo"


def test_compact_fallbacks():
    msgs = [{"role": "user", "content": "hi"}]
    assert _compact_summary_text(_cs_h({"ok": False}), msgs) == ("HEUR:1", "fallback")
    assert _compact_summary_text(_cs_h({"ok": True, "message": {"content": ""}}), msgs) == ("HEUR:1", "fallback")
    assert _compact_summary_text(_cs_h({"ok": True, "message": {"content": "c"}}, dsml=True), msgs) == ("HEUR:1", "fallback")
    assert _compact_summary_text(_cs_h(exc=RuntimeError("x")), msgs) == ("HEUR:1", "fallback")
    assert _compact_summary_text(_cs_h("notdict"), msgs) == ("HEUR:1", "fallback")


def test_compact_truncation():
    h = _cs_h({"ok": True, "message": {"content": "z" * 9000}})
    r, src = _compact_summary_text(h, [{"role": "user", "content": "a" * 5000}])
    assert src == "llm" and len(r) == 6000
    assert len(h.seen["messages"][1]["content"]) == len("user: ") + 1500


# ---------------------------------------------------------------- _feedback_summary
def _fb_h(path):
    return SimpleNamespace(FEEDBACK_PATH=str(path), json=json, time=time)


def test_feedback_summary_aggregates(tmp_path):
    p = tmp_path / "fb.jsonl"
    now = int(time.time())
    rows = [{"ts": now, "kind": "up", "tool": "t1"}, {"ts": now - 100, "kind": "up", "tool": "t2"},
            {"ts": now - 3 * 86400, "kind": "down"}, {"ts": now - 20 * 86400, "kind": "old"},
            {"ts": "bad", "kind": "x"}, "notdict"]
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n\n")
    r = _feedback_summary(_fb_h(p))
    assert r["ok"] and r["days"] == 7 and r["total"] == 3
    assert r["by_kind"] == {"up": 2, "down": 1}
    assert r["by_tool"] == {"t1": 1, "t2": 1, "unknown": 1}
    assert _feedback_summary(_fb_h(p), days=30)["total"] == 4


@pytest.mark.parametrize("inp,exp", [(0, 1), (-5, 1), (9999, 365), ("x", 7), (None, 7), ("3", 3)])
def test_feedback_days_clamp(tmp_path, inp, exp):
    assert _feedback_summary(_fb_h(tmp_path / "none"), days=inp)["days"] == exp


def test_feedback_missing_or_corrupt_file(tmp_path):
    assert _feedback_summary(_fb_h(tmp_path / "none"))["total"] == 0
    p = tmp_path / "c.jsonl"
    p.write_text("{not json\n")
    r = _feedback_summary(_fb_h(p))
    assert r["total"] == 0 and r["by_kind"] == {}


# ---------------------------------------------------------------- _green_after_last_write
EVID = r"(?i)(pytest|py_compile|compileall|ruff|mypy|tsc)"


def _gw_h(idx):
    return SimpleNamespace(_EVID_TEST_CMD_RE=EVID, _last_write_idx=lambda traj: idx, _re=re)


def test_green_no_write_or_empty():
    assert _green_after_last_write(_gw_h(-1), [{"tool": "run"}]) is False
    assert _green_after_last_write(_gw_h(0), None) is False
    assert _green_after_last_write(_gw_h(0), [{"tool": "fs_write"}]) is False


def test_green_pytest_passed():
    t = [{"tool": "fs_write", "ok": True},
         {"tool": "run", "ok": True, "args": {"cmd": "pytest -q"}, "out_tail": "3 passed in 0.1s"}]
    assert _green_after_last_write(_gw_h(0), t) is True


def test_green_negative_outputs():
    base = {"tool": "run", "ok": True, "args": {"cmd": "pytest"}}
    w = {"tool": "fs_write", "ok": True}
    for out in ("2 passed, 1 failed", "Traceback (most recent call last)\n3 passed", "no tests ran"):
        assert _green_after_last_write(_gw_h(0), [w, dict(base, out_tail=out)]) is False
    assert _green_after_last_write(_gw_h(0), [w, dict(base, ok=False, out_tail="3 passed")]) is False
    assert _green_after_last_write(_gw_h(0), [w, dict(base, masked=True, out_tail="3 passed")]) is False
    assert _green_after_last_write(_gw_h(0), [w, dict(base, args={"cmd": "echo hi"}, out_tail="3 passed")]) is False


def test_green_compile_empty_output_ok():
    t = [{"tool": "fs_write", "ok": True},
         {"tool": "shell", "ok": True, "args": {"command": "python -m py_compile a.py"}, "out": ""}]
    assert _green_after_last_write(_gw_h(0), t) is True


def test_green_lsp_and_dev_run():
    w = {"tool": "fs_write", "ok": True}
    assert _green_after_last_write(_gw_h(0), [w, {"tool": "lsp_diagnostics", "ok": True, "out": "0 errors"}]) is True
    assert _green_after_last_write(_gw_h(0), [w, {"tool": "lsp_diagnostics", "ok": True, "out": ""}]) is False
    assert _green_after_last_write(_gw_h(0), [w, {"tool": "dev_run", "ok": True, "out": "2 errors"}]) is False
    assert _green_after_last_write(_gw_h(0), [w, {"tool": "dev_run", "ok": True, "out": "5 passed"}]) is True
    # only entries after the write idx count
    assert _green_after_last_write(_gw_h(1), [{"tool": "dev_run", "ok": True, "out": "5 passed"}, w]) is False


def test_green_missing_attrs_raises():
    with pytest.raises(AttributeError):
        _green_after_last_write(SimpleNamespace(), [{"tool": "x"}])


# ---------------------------------------------------------------- _plugin_signature
def _ps_h(pdir, disabled):
    return SimpleNamespace(PLUGIN_DIR=str(pdir), _PLUGINS_DISABLED_PATH=str(disabled), os=os)


def test_plugin_signature_missing_dir(tmp_path):
    sig = _plugin_signature(_ps_h(tmp_path / "nodir", tmp_path / "dis.json"))
    assert sig[2] == ("__nodir__",)
    assert sig[-1] == ("__disabled__", None, None)


def test_plugin_signature_tracks_manifest_changes(tmp_path):
    pd = tmp_path / "plugins"
    (pd / "p1").mkdir(parents=True)
    (pd / "p1" / "plugin.json").write_text("{}")
    (pd / "p2").mkdir()  # no manifest: skipped
    (pd / "file.txt").write_text("x")
    dis = tmp_path / "dis.json"
    h = _ps_h(pd, dis)
    s1 = _plugin_signature(h)
    assert isinstance(s1, tuple)
    assert s1[2] == ("file.txt", "p1", "p2")
    assert [p[0] for p in s1[3:] if isinstance(p, tuple) and p[0] == "p1"] == ["p1"]
    assert not any(isinstance(p, tuple) and p and p[0] == "p2" for p in s1[3:])
    assert _plugin_signature(h) == s1  # stable
    (pd / "p1" / "plugin.json").write_text('{"a": 1}')
    s2 = _plugin_signature(h)
    assert s2 != s1
    dis.write_text("[]")
    s3 = _plugin_signature(h)
    assert s3 != s2 and s3[-1][0] == "__disabled__" and s3[-1][2] == 2
