"""Offline characterization tests for gama_failstreak_fallback.failstreak_fallback and harness wrapper."""
import re
import types

import pytest

import gama_failstreak_fallback as m


def _ns(recall=None, chat=None, dsml=None):
    calls = {"recall": [], "chat": []}

    def _recall(q, k=3):
        calls["recall"].append((q, k))
        return recall(q, k) if callable(recall) else (recall or "")

    def _chat(msgs, timeout=None):
        calls["chat"].append((msgs, timeout))
        if isinstance(chat, Exception):
            raise chat
        return chat(msgs, timeout) if callable(chat) else chat

    ns = types.SimpleNamespace(
        _brain_recall=_recall,
        _has_dsml=dsml or (lambda s: "<DSML" in s),
        _re=re,
        llm_chat=_chat,
    )
    ns.calls = calls
    return ns


def _reply(s):
    return {"message": {"content": s}}


def test_best_effort_success_with_traj_and_memory():
    ns = _ns(recall="mem fact", chat=_reply("  odgovor  "))
    traj = [
        {"tool": "a", "ok": True, "out_tail": "line1\nline2"},
        {"name": "b", "ok": False, "err": "boom"},
    ]
    r = m.failstreak_fallback(ns, "pitanje", traj, "sid")
    assert r == {"ok": False, "say": "odgovor", "steps": 2, "trajectory": traj,
                 "engine": "failstreak_best_effort", "verified": False, "partial": True}
    assert ns.calls["recall"] == [("pitanje", 3)]
    msgs, timeout = ns.calls["chat"][0]
    assert timeout == 40
    user = msgs[1]["content"]
    assert user.startswith("PITANJE: pitanje")
    assert "- a: line1 line2" in user
    assert "MEMORIJA:\nmem fact" in user
    assert "PALO:\n- b: boom" in user


def test_ok_result_sources_and_truncation():
    ns = _ns(chat=_reply("x"))
    traj = [
        {"tool": "t1", "ok": True, "result": {"out": "O"}},
        {"tool": "t2", "ok": True, "result": {"content": "C"}},
        {"tool": "t3", "ok": True, "result": {"text": "T"}},
        {"tool": "t4", "ok": True, "result": {"say": "S"}},
        {"tool": "t5", "ok": True, "out": "O5"},
        {"tool": "t6", "ok": True, "say": "S6"},
        {"tool": "t7", "ok": True, "result": "notdict", "out": "fallback"},
        {"tool": "empty", "ok": True},
        {"tool": "long", "ok": True, "out": "z" * 900},
    ]
    m.failstreak_fallback(ns, "q", traj)
    user = ns.calls["chat"][0][0][1]["content"]
    for frag in ("- t1: O", "- t2: C", "- t3: T", "- t4: S", "- t5: O5", "- t6: S6",
                 "- t7: fallback"):
        pass
    # only the last 4 non-empty ok bits are kept: t5, t6, t7, long
    assert "- t5: O5" in user and "- t6: S6" in user and "- t7: fallback" in user
    assert "- t4:" not in user and "- t1:" not in user and "- empty" not in user
    # long entry: contributes ok bit at most 500 chars
    assert ("z" * 500) in user and ("z" * 501) not in user


def test_only_last_12_traj_considered():
    ns = _ns(chat=_reply("x"))
    traj = [{"tool": "old", "ok": False, "err": "e"}] + [{"tool": "n%d" % i, "ok": True, "out": "v"} for i in range(12)]
    r = m.failstreak_fallback(ns, "q", traj)
    assert r["steps"] == 13
    assert "old" not in ns.calls["chat"][0][0][1]["content"]


def test_bad_bits_last_five_and_err_truncated():
    ns = _ns(chat=_reply("x"))
    traj = [{"tool": "f%d" % i, "ok": False, "err": "E" * 300 if i == 6 else "e"} for i in range(7)]
    m.failstreak_fallback(ns, "q", traj)
    user = ns.calls["chat"][0][0][1]["content"]
    assert "f0" not in user and "f1" not in user
    assert "- f6: " + "E" * 120 in user and "E" * 121 not in user


@pytest.mark.parametrize("traj", [None, []])
def test_empty_traj_best_effort(traj):
    ns = _ns(chat=_reply("ok"))
    r = m.failstreak_fallback(ns, "q", traj)
    assert r["steps"] == 0 and r["trajectory"] == [] and r["engine"] == "failstreak_best_effort"
    assert "PODACI:\n" in ns.calls["chat"][0][0][1]["content"]


def test_memory_failure_swallowed():
    def boom(q, k):
        raise RuntimeError("down")
    ns = _ns(recall=boom, chat=_reply("ans"))
    r = m.failstreak_fallback(ns, "q", [])
    assert r["say"] == "ans"
    assert "MEMORIJA" not in ns.calls["chat"][0][0][1]["content"]


def test_memory_none_or_empty_omitted():
    ns = _ns(recall=lambda q, k: None, chat=_reply("ans"))
    assert m.failstreak_fallback(ns, "q", [])["say"] == "ans"
    assert "MEMORIJA" not in ns.calls["chat"][0][0][1]["content"]


def test_text_none_and_nonstring():
    ns = _ns(chat=_reply("ans"))
    m.failstreak_fallback(ns, None)
    assert ns.calls["recall"][0][0] == "None"
    m.failstreak_fallback(ns, 123)
    assert ns.calls["recall"][1][0] == "123"
    ns2 = _ns(chat=_reply("ans"))
    m.failstreak_fallback(ns2, "x" * 2000)
    assert "PITANJE: " + "x" * 800 + "\n" in ns2.calls["chat"][0][0][1]["content"]
    assert "x" * 801 not in ns2.calls["chat"][0][0][1]["content"]


def test_context_capped_2500():
    ns = _ns(recall="m" * 5000, chat=_reply("a"))
    m.failstreak_fallback(ns, "q", [])
    user = ns.calls["chat"][0][0][1]["content"]
    assert len(user.split("PODACI:\n", 1)[1]) == 2500


@pytest.mark.parametrize("text", ["napravi pdf", "  Napiši izvještaj", "KREIRAJ x", "deploy app", "izbrisi sve"])
def test_action_guard_short_circuits(text):
    ns = _ns(chat=_reply("should not be used"))
    traj = [{"tool": "a", "ok": False, "err": "e1"}, {"tool": "b", "ok": False, "err": "e2"}]
    r = m.failstreak_fallback(ns, text, traj)
    assert ns.calls["chat"] == []
    assert r["ok"] is False and r["verified"] is False
    assert r["failstreak"] is True and r["engine"] == "failstreak_action"
    assert r["steps"] == 2 and r["trajectory"] is traj
    assert "Failed: a: e1; b: e2." in r["say"]


def test_action_guard_no_failures():
    ns = _ns(chat=_reply("x"))
    r = m.failstreak_fallback(ns, "napravi nesto", None)
    assert "Failed: no tool succeeded." in r["say"]
    assert r["steps"] == 0 and r["trajectory"] == []


def test_action_guard_last_three_only():
    ns = _ns()
    traj = [{"tool": "t%d" % i, "ok": False, "err": "e%d" % i} for i in range(5)]
    r = m.failstreak_fallback(ns, "pokreni", traj)
    assert "t0" not in r["say"] and "t1" not in r["say"] and "t2: e2; t3: e3; t4: e4" in r["say"]


def test_non_action_not_guarded():
    ns = _ns(chat=_reply("ans"))
    r = m.failstreak_fallback(ns, "sta je ovo napravi", [])
    assert r["engine"] == "failstreak_best_effort"


@pytest.mark.parametrize("chat", [None, {}, {"message": None}, {"message": {}},
                                  _reply(""), _reply("   "), _reply(None)])
def test_llm_empty_shapes_fall_to_default(chat):
    ns = _ns(chat=chat)
    traj = [{"tool": "x", "ok": False, "err": "e"}, {"name": "y", "ok": False}]
    r = m.failstreak_fallback(ns, "q", traj)
    assert r == {"ok": False,
                 "say": "Nisam dosao do odgovora — palo je: x, y. Reci drugaciji pristup ili pojasni cilj.",
                 "steps": 2, "trajectory": traj, "failstreak": True}


def test_llm_dsml_rejected():
    ns = _ns(chat=_reply("<DSML tool>"))
    r = m.failstreak_fallback(ns, "q", [])
    assert r["failstreak"] is True and "engine" not in r
    assert "nepoznato" in r["say"]


def test_llm_exception_falls_to_default():
    ns = _ns(chat=RuntimeError("net"))
    r = m.failstreak_fallback(ns, "q", None)
    assert r == {"ok": False,
                 "say": "Nisam dosao do odgovora — palo je: nepoznato. Reci drugaciji pristup ili pojasni cilj.",
                 "steps": 0, "trajectory": [], "failstreak": True}


def test_llm_non_dict_result_falls_to_default():
    ns = _ns(chat="string result")
    r = m.failstreak_fallback(ns, "q", [])
    assert r["failstreak"] is True


def test_has_dsml_exception_falls_to_default():
    def bad(s):
        raise ValueError("x")
    ns = _ns(chat=_reply("ans"), dsml=bad)
    assert m.failstreak_fallback(ns, "q", [])["failstreak"] is True


def test_default_names_dedup_sorted_last_five_failures_only():
    ns = _ns(chat=None)
    traj = [{"tool": "old", "ok": False}] * 3 + [
        {"tool": "b", "ok": False}, {"tool": "a", "ok": False}, {"tool": "b", "ok": False},
        {"tool": "good", "ok": True}, {"tool": "", "ok": False}]
    r = m.failstreak_fallback(ns, "q", traj)
    # last 5: b, b(dup?) -> window = [a? ...]; compute expected from window
    window = traj[-5:]
    names = sorted({str(t.get("tool") or t.get("name") or "?") for t in window if not t.get("ok")})
    assert "palo je: %s." % ", ".join(names) in r["say"]
    assert "good" not in r["say"] and "old" not in r["say"]
    assert "?" in names


def test_traj_with_non_dict_entry_falls_to_default_nepoznato():
    ns = _ns(chat=_reply("ans"))
    r = m.failstreak_fallback(ns, "q", ["bad"])
    assert r["failstreak"] is True and "nepoznato" in r["say"]
    assert r["steps"] == 1 and r["trajectory"] == ["bad"]


def test_traj_dict_not_list_falls_to_default():
    # a dict traj iterates keys (strings) -> .get fails -> default path
    r = m.failstreak_fallback(_ns(chat=_reply("a")), "q", {"a": 1})
    assert r["failstreak"] is True


# ---- harness wrapper ----

def test_wrapper_defaults_and_forwarding(monkeypatch):
    import sys
    import gama_harness as g
    seen = {}

    def fake(h, text, traj=None, sid=None):
        seen.update(h=h, text=text, traj=traj, sid=sid)
        return "sentinel"

    monkeypatch.setattr(g, "_failstreak_fallback_core", fake)
    assert g._failstreak_fallback("t") == "sentinel"
    assert seen == {"h": sys.modules[g.__name__], "text": "t", "traj": None, "sid": None}
    g._failstreak_fallback("t2", [1], "s")
    assert seen["traj"] == [1] and seen["sid"] == "s" and seen["text"] == "t2"
    g._failstreak_fallback("t3", traj=[2], sid="k")
    assert seen["traj"] == [2] and seen["sid"] == "k"


def test_wrapper_live_with_stubbed_deps(monkeypatch):
    import gama_harness as g
    monkeypatch.setattr(g, "_brain_recall", lambda q, k=3: "")
    monkeypatch.setattr(g, "llm_chat", lambda msgs, timeout=None: _reply("zivo"))
    r = g._failstreak_fallback("pitanje", [{"tool": "a", "ok": False}])
    assert r["say"] == "zivo" and r["engine"] == "failstreak_best_effort"
