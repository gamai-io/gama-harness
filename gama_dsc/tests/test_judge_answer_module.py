"""Offline characterization tests for gama_judge_answer.judge_answer and harness wrapper g._judge_answer."""
import io
import json as _json
import os as _os
import re as _real_re
import types

import pytest

import gama_judge_answer as mod
import gama_harness as g

LONG = "Napravio sam izvještaj za 12345 stavki i sve je u redu. " * 3  # >80 chars, 3+ digits


class FakeResp:
    def __init__(self, payload):
        self._b = payload if isinstance(payload, bytes) else _json.dumps(payload).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Env:
    """Fake harness namespace holding all 10 deps."""

    def __init__(self, avail=True, resp=None, exc=None, environ=None):
        self.logs = []
        self.ok = 0
        self.fails = []
        self.requests = []
        self.urlopen_calls = []
        self.avail = avail
        self.resp = resp
        self.exc = exc
        self.now = [100.0]
        env = types.SimpleNamespace(environ=dict(environ or {}))
        outer = self

        def urlopen(r, timeout=None):
            outer.urlopen_calls.append((r, timeout))
            if outer.exc is not None:
                raise outer.exc
            outer.now[0] += 0.25
            return FakeResp(outer.resp)

        def Request(url, data=None, headers=None):
            rq = types.SimpleNamespace(url=url, data=data, headers=headers)
            outer.requests.append(rq)
            return rq

        self._dec_available = lambda: self.avail
        self._dec_note_ok = lambda: setattr(self, "ok", self.ok + 1)
        self._dec_note_fail = lambda m: self.fails.append(m)
        self._decision_url = lambda: "http://dec.test:1"
        self._re = _real_re
        self.json = _json
        self.log = lambda m, lvl="info": self.logs.append((m, lvl))
        self.os = env
        self.time = types.SimpleNamespace(time=lambda: self.now[0])
        self.urllib = types.SimpleNamespace(request=types.SimpleNamespace(Request=Request, urlopen=urlopen))


def out0(**kw):
    d = {"say": LONG}
    d.update(kw)
    return d


def test_non_dict_and_empty_say_passthrough():
    e = Env()
    assert mod.judge_answer(e, "q", "str") == "str"
    o = {"say": "   "}
    assert mod.judge_answer(e, "q", o) is o
    assert e.urlopen_calls == []


@pytest.mark.parametrize("v", ["0", "false", "OFF", " no "])
def test_env_disabled(v):
    e = Env(environ={"GAMA_JUDGE": v}, resp={"ok": True, "score": 1})
    o = out0()
    assert mod.judge_answer(e, "q", o) is o
    assert "judge" not in o and e.urlopen_calls == []


@pytest.mark.parametrize("eng", ["math", "pct", "sql_count", "db", "file_io", "doc", "web", "memory", "deterministic", "vision"])
def test_skip_deterministic_engines(eng):
    e = Env(resp={"ok": True, "score": 1})
    assert "judge" not in mod.judge_answer(e, "q", out0(engine=eng))
    assert "judge" not in mod.judge_answer(e, "q", out0(fastpath=eng))
    assert e.urlopen_calls == []


def test_short_say_skipped():
    e = Env(resp={"ok": True, "score": 1})
    o = {"say": "Napravio 12345"}
    assert mod.judge_answer(e, "q", o) is o and e.urlopen_calls == []


def test_no_claim_skipped():
    e = Env(resp={"ok": True, "score": 1})
    o = {"say": "Ovo je dugacak odgovor bez ikakvih tvrdnji ili brojeva osim 12 i 99, samo opis stvari koje se desavaju." * 1}
    assert mod.judge_answer(e, "q", o) is o and e.urlopen_calls == []


def test_marker_word_triggers():
    e = Env(resp={"ok": True, "score": 9, "verdict": "ok"})
    o = {"say": "Ovo je dugacak odgovor bez brojeva ali sam sve to uspjesno provjereno i potvrdjeno na kraju rada, hvala." + " x" * 5}
    # 'provjereno' marker
    mod.judge_answer(e, "q", o)
    assert len(e.urlopen_calls) == 1
    e2 = Env(resp={"ok": True, "score": 9})
    o2 = {"say": "Dugacak odgovor: zadatak je izvršio korisnik na serveru, a mi samo komentarisemo ovdje bez ikakvih brojeva."}
    mod.judge_answer(e2, "q", o2)
    assert len(e2.urlopen_calls) == 1


def test_dec_unavailable_returns_out_no_network():
    e = Env(avail=False, resp={"ok": True, "score": 0})
    o = out0()
    assert mod.judge_answer(e, "q", o) is o
    assert e.urlopen_calls == [] and e.requests == [] and "judge" not in o


def test_success_shape_and_request():
    e = Env(resp={"ok": True, "score": 8, "verdict": "ok", "razlog": "r" * 300})
    o = out0(trajectory=[{"tool": "t%d" % i, "out_tail": "o" * 300} for i in range(7)] + ["junk", {"tool": "x", "err": "bad"}])
    r = mod.judge_answer(e, "pitanje" * 500, o, timeout=20)
    assert r is o
    j = o["judge"]
    assert j == {"score": 8, "verdict": "ok", "razlog": "r" * 160, "ms": 250, "model": "mujo-9b"}
    assert "verified" not in o and o["say"] == LONG
    assert e.ok == 1 and e.fails == []
    rq = e.requests[0]
    assert rq.url == "http://dec.test:1/judge"
    assert rq.headers == {"Content-Type": "application/json"}
    body = _json.loads(rq.data.decode())
    assert len(body["question"]) == 1200 and body["answer"] == LONG[:2000]
    lines = body["context"].split("\n") if body["context"] else []
    assert body["context"] == body["context"][:1200]
    assert "x -> bad" in body["context"] and "t0 ->" not in body["context"]
    assert any(m.startswith("JUDGE_V1 score=8 verdict=ok eng=") for m, _ in e.logs)


def test_context_bad_trajectory_is_empty():
    e = Env(resp={"ok": True, "score": 8})
    mod.judge_answer(e, "q", out0(trajectory=5))
    assert _json.loads(e.requests[0].data)["context"] == ""


@pytest.mark.parametrize("timeout,exp", [(20, 4.0), (2, 2.0), (0, 4.0), (None, 4.0), ("3.5", 3.5), (0.5, 0.5)])
def test_timeout_clamping(timeout, exp):
    e = Env(resp={"ok": True, "score": 9})
    mod.judge_answer(e, "q", out0(), timeout=timeout)
    assert e.urlopen_calls[0][1] == exp


def test_default_timeout_is_20_clamped_to_4():
    e = Env(resp={"ok": True, "score": 9})
    mod.judge_answer(e, "q", out0())
    assert e.urlopen_calls[0][1] == 4.0


def test_bad_timeout_value_swallowed_by_outer_except():
    e = Env(resp={"ok": True, "score": 1})
    o = out0()
    # float("abc") raises inside the inner try -> treated as network failure
    assert mod.judge_answer(e, "q", o, timeout="abc") is o
    assert len(e.fails) == 1 and "judge: " in e.fails[0]
    assert "judge" not in o


def test_urlopen_failure_notes_fail_and_logs():
    e = Env(exc=TimeoutError("timed out"))
    o = out0()
    assert mod.judge_answer(e, "q", o) is o
    assert e.fails == ["judge: timed out"] and e.ok == 0
    assert ("JUDGE_V1 skip: timed out", "warn") in e.logs
    assert "judge" not in o


def test_failure_message_truncated():
    e = Env(exc=OSError("e" * 200))
    mod.judge_answer(e, "q", out0())
    assert e.fails == ["judge: " + "e" * 60]
    assert e.logs[0][0] == "JUDGE_V1 skip: " + "e" * 100


def test_bad_json_counts_as_failure():
    e = Env(resp=b"not json{")
    o = out0()
    assert mod.judge_answer(e, "q", o) is o
    assert len(e.fails) == 1 and e.fails[0].startswith("judge: ") and e.ok == 0
    assert "judge" not in o


def test_not_ok_response_ignored_but_noted_ok():
    e = Env(resp={"ok": False, "score": 0})
    o = out0()
    assert mod.judge_answer(e, "q", o) is o
    assert e.ok == 1 and "judge" not in o and "verified" not in o


def test_non_dict_json_goes_to_outer_except():
    e = Env(resp=[1, 2])
    o = out0()
    assert mod.judge_answer(e, "q", o) is o
    assert e.ok == 1 and "judge" not in o
    assert e.logs and e.logs[-1][0].startswith("JUDGE_V1 skip:")


def test_score_3_sets_unverified_no_say_change():
    e = Env(resp={"ok": True, "score": 3, "verdict": "sumnjivo", "razlog": "nema dokaza"})
    o = out0()
    mod.judge_answer(e, "q", o)
    assert o["verified"] is False
    assert o["verify"] == {"judge": {"score": 3, "verdict": "sumnjivo", "razlog": "nema dokaza"}}
    assert o["say"] == LONG


def test_score_3_keeps_existing_verify_dict_and_replaces_non_dict():
    e = Env(resp={"ok": True, "score": 3})
    o = out0(verify={"a": 1})
    mod.judge_answer(e, "q", o)
    assert o["verify"]["a"] == 1 and o["verify"]["judge"]["score"] == 3
    e = Env(resp={"ok": True, "score": 3})
    o = out0(verify="str")
    mod.judge_answer(e, "q", o)
    assert list(o["verify"]) == ["judge"]


def test_score_2_appends_warning():
    e = Env(resp={"ok": True, "score": 2, "verdict": "lose", "razlog": "lazno"})
    o = out0()
    mod.judge_answer(e, "q", o)
    assert o["verified"] is False
    assert o["say"] == LONG.rstrip() + "\n\n⚠️ Sudija (mujo-9b): lazno (ocjena 2/10)."


def test_score_low_without_razlog_default_text():
    e = Env(resp={"ok": True, "score": 0.5})
    o = out0()
    mod.judge_answer(e, "q", o)
    assert "nepotvrdjeno (ocjena 0.5/10)." in o["say"]
    assert o["judge"]["razlog"] == ""


def test_score_high_and_nonnumeric_no_penalty():
    for sc in (4, 10, "2", None):
        e = Env(resp={"ok": True, "score": sc})
        o = out0()
        mod.judge_answer(e, "q", o)
        assert "verified" not in o and o["say"] == LONG
        assert o["judge"]["score"] == sc


def test_log_failure_inside_success_is_swallowed():
    e = Env(resp={"ok": True, "score": 9})
    calls = []

    def log(m, lvl="info"):
        calls.append(m)
        raise RuntimeError("log broken")

    e.log = log
    o = out0()
    assert mod.judge_answer(e, "q", o) is o
    assert o["judge"]["score"] == 9


def test_missing_dep_swallowed_attribute_error_at_preamble_is_not():
    e = Env()
    del e._dec_available
    with pytest.raises(AttributeError):
        mod.judge_answer(e, "q", out0())


# ---- harness wrapper ----

def test_wrapper_default_timeout_forwarding(monkeypatch):
    seen = {}

    def fake(h, text, out, timeout=None):
        seen.update(h=h, text=text, out=out, timeout=timeout)
        return "R"

    monkeypatch.setattr(g, "_judge_answer_core", fake)
    o = {}
    assert g._judge_answer("t", o) == "R"
    assert seen["h"] is g and seen["text"] == "t" and seen["out"] is o and seen["timeout"] == 20


def test_wrapper_keyword_and_positional_timeout(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_judge_answer_core", lambda h, t, o, timeout=None: seen.append(timeout) or o)
    g._judge_answer("t", {}, timeout=7)
    g._judge_answer("t", {}, 9)
    assert seen == [7, 9]


def test_wrapper_live_offline_no_network(monkeypatch):
    # unavailable decision service => no network, out returned unchanged
    monkeypatch.setattr(g, "_dec_available", lambda: False)

    def boom(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(g.urllib.request, "urlopen", boom)
    monkeypatch.delenv("GAMA_JUDGE", raising=False)
    o = out0()
    assert g._judge_answer("q", o) is o
    assert "judge" not in o
