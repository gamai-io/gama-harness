"""Offline characterization tests for gama_evidence_postprocess.evidence_postprocess + harness wrapper."""
import contextvars
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_evidence_postprocess as M  # noqa: E402


class FakeEvidence(types.ModuleType):
    def __init__(self, bundle=None, final=None, raises=None):
        super().__init__("gama_evidence")
        self.bundle = bundle
        self.final = final
        self.raises = raises
        self.calls = []

    def get(self, sid):
        self.calls.append(("get", sid))
        return self.bundle

    def new_turn(self, sid, text):
        self.calls.append(("new_turn", sid, text))
        return {"text": text, "intent": None}

    def finalize(self, sid, text, say, trajectory=None, intent=None):
        self.calls.append(("finalize", sid, text, say, trajectory, intent))
        if self.raises:
            raise self.raises
        if self.final is not None:
            return self.final
        return say, {"edits": [1, 2], "tests": {"ran": True}}, ["v"]

    def compact(self, b):
        self.calls.append(("compact", b))
        return {"compact": True}


class Env:
    def __init__(self, monkeypatch, ev=None, user="CURUSER", intent_kind="question", intent="INT"):
        self.logs = []
        self.perf = []
        self.saves = []
        self.save_ret = {"goal": "G" * 100}
        self.save_exc = None
        self.perf_exc = None
        self.cv = contextvars.ContextVar("sid", default="")
        self.ev = ev or FakeEvidence(bundle={"intent": "question", "text": "x"})
        monkeypatch.setitem(sys.modules, "gama_evidence", self.ev)

        def perf(name, sid):
            if self.perf_exc:
                raise self.perf_exc
            self.perf.append((name, sid))

        def save(sid, text, status, traj):
            if self.save_exc:
                raise self.save_exc
            self.saves.append((sid, text, status, traj))
            return self.save_ret

        self.h = types.SimpleNamespace(
            _CUR_SID_V=self.cv,
            _clean_answer_meta=lambda s: "CLEAN(" + s + ")",
            _cur_user=lambda: user,
            _intent_get=lambda sid: intent,
            _intent_kind=lambda sid: intent_kind,
            _perf_mark=perf,
            _task_state_save=save,
            log=lambda m: self.logs.append(m),
        )

    def run(self, out, **kw):
        return M.evidence_postprocess(self.h, out, **kw)


@pytest.fixture
def env(monkeypatch):
    return Env(monkeypatch)


@pytest.mark.parametrize("val", [None, "str", [1], 5])
def test_non_dict_returned_untouched(env, val):
    assert env.run(val) is val
    assert env.perf == [] and env.logs == [] and env.ev.calls == []


def test_say_cleaned_and_bundle(env):
    out = {"say": "hi", "ok": True, "trajectory": [1]}
    r = env.run(out, sid="S1", text="T1")
    assert r is out
    assert out["say"] == out["answer"] == "CLEAN(hi)"
    assert out["evidence_bundle"] == {"compact": True}
    assert ("finalize", "S1", "T1", "hi", [1], "INT") in env.ev.calls
    assert env.perf == [("postprocess", "S1")]
    assert env.logs[0] == "EVIDENCE_POSTPROCESS_V1 edits=2 tests=True violations=1 sid=S1"


def test_answer_fallback_when_no_say(env):
    out = {"answer": "ans"}
    env.run(out, sid="S")
    assert out["say"] == out["answer"] == "CLEAN(ans)"


def test_say_none_and_answer_none_skips_finalize(env):
    out = {"ok": True}
    env.run(out, sid="S", text="t")
    assert not any(c[0] == "finalize" for c in env.ev.calls)
    assert "evidence_bundle" not in out


def test_empty_say_from_finalize_not_overwritten(monkeypatch):
    e = Env(monkeypatch, ev=FakeEvidence(bundle={"intent": "x"}, final=("   ", {}, None)))
    out = {"say": "orig"}
    e.run(out, sid="S")
    assert out["say"] == "orig" and "answer" not in out
    assert out["evidence_bundle"] == {"compact": True}
    assert e.logs[0] == "EVIDENCE_POSTPROCESS_V1 edits=0 tests=False violations=0 sid=S"


def test_non_str_say_from_finalize(monkeypatch):
    e = Env(monkeypatch, ev=FakeEvidence(bundle={"intent": "x"}, final=(None, None, None)))
    out = {"say": "orig"}
    e.run(out, sid="S")
    assert out["say"] == "orig"
    assert "edits=0" in e.logs[0]


def test_say_coerced_to_str(env):
    out = {"say": 123}
    env.run(out, sid="S")
    assert ("finalize", "S", "CURUSER", "123", None, "INT") in env.ev.calls


def test_sid_from_contextvar_and_text_from_cur_user(env):
    env.cv.set("CTXSID")
    env.run({"say": "a"})
    assert env.perf == [("postprocess", "CTXSID")]
    assert ("finalize", "CTXSID", "CURUSER", "a", None, "INT") in env.ev.calls


def test_sid_empty_everywhere(monkeypatch):
    e = Env(monkeypatch, user=None)
    e.run({"say": "a"})
    assert e.perf == [("postprocess", "")]
    assert ("finalize", "", "", "a", None, "INT") in e.ev.calls


def test_new_turn_when_no_bundle(monkeypatch):
    e = Env(monkeypatch, ev=FakeEvidence(bundle=None))
    e.run({"say": "a"}, sid="S", text="TT")
    assert ("new_turn", "S", "TT") in e.ev.calls


def test_log_sid_truncated_40(env):
    env.run({"say": "a"}, sid="s" * 60)
    assert env.logs[0].endswith("sid=" + "s" * 40)


@pytest.mark.parametrize("out,status", [
    ({"stopped": True, "ok": True, "partial": True}, "stopped"),
    ({"partial": True, "ok": True}, "partial"),
    ({"timeout": True}, "partial"),
    ({"ok": True}, "completed"),
    ({}, "failed"),
])
def test_task_state_status(env, out, status):
    out = dict(out, trajectory=[1])
    env.run(out, sid="S", text="T")
    assert env.saves == [("S", "T", status, [1])]
    assert env.logs[-1] == "TASK_STATE_SAVED_V1 status=%s goal=%s sid=S" % (status, "G" * 60)


def test_task_state_skipped_for_short_text_no_traj(env):
    env.run({"ok": True}, sid="S", text="short")
    assert env.saves == []


def test_task_state_long_text_triggers(env):
    env.run({"ok": True}, sid="S", text="x" * 31)
    # bundle text is "x" (len 1) -> bundle text wins when truthy
    assert env.saves == []
    env.ev.bundle = {"intent": "question", "text": ""}
    env.run({"ok": True}, sid="S", text="x" * 31)
    assert len(env.saves) == 1


@pytest.mark.parametrize("kind,expect", [
    ("code_fix", True), ("action", True), ("code_read", False),
    ("research", False), ("chat", False), ("", False)])
def test_task_state_intent_gating(monkeypatch, kind, expect):
    e = Env(monkeypatch, ev=FakeEvidence(bundle={"intent": kind, "text": ""}))
    e.run({"ok": True}, sid="S", text="t")
    assert bool(e.saves) is expect


def test_intent_kind_fallback_when_bundle_intent_missing(monkeypatch):
    e = Env(monkeypatch, ev=FakeEvidence(bundle={"text": ""}), intent_kind="action")
    e.run({"ok": True}, sid="S", text="t")
    assert len(e.saves) == 1


def test_task_state_save_none_no_log(env):
    env.save_ret = None
    env.run({"ok": True, "trajectory": [1]}, sid="S", text="t")
    assert env.saves and not any("TASK_STATE" in m for m in env.logs)


def test_task_state_save_error_swallowed(env):
    env.save_exc = RuntimeError("boom")
    out = {"say": "a", "trajectory": [1]}
    assert env.run(out, sid="S") is out
    assert out["say"] == "CLEAN(a)"
    assert not any("skip" in m for m in env.logs)


def test_perf_mark_error_logs_skip_and_returns_out(env):
    env.perf_exc = ValueError("perf bad")
    out = {"say": "a"}
    assert env.run(out, sid="S") is out
    assert env.logs == ["EVIDENCE_POSTPROCESS_V1 skip: perf bad"]
    assert out["say"] == "a"


def test_finalize_error_logs_skip(monkeypatch):
    e = Env(monkeypatch, ev=FakeEvidence(bundle={"intent": "x"}, raises=RuntimeError("E" * 200)))
    out = {"say": "a"}
    assert e.run(out, sid="S") is out
    assert e.logs == ["EVIDENCE_POSTPROCESS_V1 skip: " + "E" * 90]


def test_log_failure_in_skip_swallowed(env):
    env.perf_exc = ValueError("x")
    env.h.log = lambda m: (_ for _ in ()).throw(OSError("nolog"))
    out = {"say": "a"}
    assert env.run(out, sid="S") is out


def test_missing_harness_attr_raises_attributeerror(monkeypatch):
    h = types.SimpleNamespace()
    with pytest.raises(AttributeError):
        M.evidence_postprocess(h, {"say": "a"})


# ---- harness wrapper ----
def test_wrapper_defaults_and_kw_forwarding(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    calls = []

    def fake(h, out, sid=None, text=None):
        calls.append((h, out, sid, text))
        return "R"

    monkeypatch.setattr(gh, "_evidence_postprocess_core", fake)
    o = {"a": 1}
    assert gh._evidence_postprocess(o) == "R"
    assert gh._evidence_postprocess(o, "S", "T") == "R"
    assert gh._evidence_postprocess(o, text="T2", sid="S2") == "R"
    mod = sys.modules[gh.__name__]
    assert calls == [(mod, o, None, None), (mod, o, "S", "T"), (mod, o, "S2", "T2")]
