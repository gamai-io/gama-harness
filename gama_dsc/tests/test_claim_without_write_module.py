"""Offline characterization tests for gama_claim_without_write.claim_without_write and harness wrapper g._claim_without_write."""
import re
import sys
import types

import pytest

import gama_claim_without_write as m
import gama_harness as g

CLAIM = "Popravio sam bug u fajlu."


def make_harness(user="", sid_v="", sid_attr=None, wrote=False, intent=None, **over):
    cur_sid = types.SimpleNamespace()
    if sid_attr is not None:
        cur_sid.v = sid_attr
    ns = types.SimpleNamespace(
        _CUR_SID=cur_sid,
        _CUR_SID_V=types.SimpleNamespace(get=lambda: sid_v),
        _cur_user=lambda: user,
        _intent_get=lambda sid: intent,
        _re=re,
        _shell_wrote=lambda traj: wrote,
    )
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


def out(say=CLAIM, engine="agent", traj=None, **extra):
    d = {"say": say, "engine": engine, "trajectory": traj or []}
    d.update(extra)
    return d


def stub_turnplan(monkeypatch, plan=None, raises=False, calls=None):
    mod = types.ModuleType("gama_turnplan")

    def classify(text, sid=None):
        if calls is not None:
            calls.append((text, sid))
        if raises:
            raise RuntimeError("boom")
        return plan

    mod.classify = classify
    monkeypatch.setitem(sys.modules, "gama_turnplan", mod)
    return mod


# ---------- basic claim / write tools ----------

def test_claim_without_write_true():
    assert m.claim_without_write(make_harness(), out()) is True


def test_code_mode_engine_true():
    assert m.claim_without_write(make_harness(), out(engine="code_mode")) is True


@pytest.mark.parametrize("engine", ["", "chat", "brain", None])
def test_engine_filtered(engine):
    assert m.claim_without_write(make_harness(), out(engine=engine)) is False


def test_missing_engine_false():
    assert m.claim_without_write(make_harness(), {"say": CLAIM}) is False


@pytest.mark.parametrize("tool", ["fs_write", "fs_edit", "multi_file_edit", "apply_patch",
                                  "file_put", "write_file", "memory_write"])
def test_ok_write_tool_suppresses(tool):
    o = out(traj=[{"tool": tool, "ok": True}])
    assert m.claim_without_write(make_harness(), o) is False


def test_failed_write_tool_does_not_suppress():
    o = out(traj=[{"tool": "fs_write", "ok": False}])
    assert m.claim_without_write(make_harness(), o) is True


def test_non_write_tool_does_not_suppress():
    o = out(traj=[{"tool": "fs_read", "ok": True}])
    assert m.claim_without_write(make_harness(), o) is True


def test_non_dict_trajectory_entries_ignored():
    o = out(traj=["x", None, 3, {"tool": "fs_write", "ok": True}])
    assert m.claim_without_write(make_harness(), o) is False
    o = out(traj=["x", None, 3])
    assert m.claim_without_write(make_harness(), o) is True


def test_shell_wrote_suppresses_and_receives_dict_traj():
    seen = []

    def sw(traj):
        seen.append(traj)
        return True

    t = [{"tool": "shell", "ok": True}, "junk"]
    assert m.claim_without_write(make_harness(_shell_wrote=sw), out(traj=t)) is False
    assert seen == [[{"tool": "shell", "ok": True}]]


def test_shell_wrote_not_called_when_write_tool_ok():
    def sw(traj):
        raise AssertionError("should not be called")

    o = out(traj=[{"tool": "fs_edit", "ok": True}])
    assert m.claim_without_write(make_harness(_shell_wrote=sw), o) is False


def test_shell_wrote_raises_returns_false():
    def sw(traj):
        raise RuntimeError("x")

    assert m.claim_without_write(make_harness(_shell_wrote=sw), out()) is False


# ---------- None / empty outputs ----------

@pytest.mark.parametrize("o", [None, {}, {"say": None, "engine": "agent"}, {"say": "", "engine": "agent"}])
def test_none_or_empty_output_false(o):
    assert m.claim_without_write(make_harness(), o) is False


def test_trajectory_none():
    assert m.claim_without_write(make_harness(), {"say": CLAIM, "engine": "agent", "trajectory": None}) is True


# ---------- claim regex ----------

@pytest.mark.parametrize("say", [
    "Popravio sam bug.",
    "Ispravio sam gresku.",
    "Zapisao sam rezultat.",
    "Sačuvao sam fajl.",
    "Sacuvano.",
    "Ažurirano je.",
    "Izmijenio sam kod.",
    "Dodao sam funkciju.",
    "Implementirao sam to.",
    "Napravio sam aplikaciju.",
    "Kreirao sam fajl.",
    "Generisao sam izvjestaj.",
    "Riješeno.",
    "Testovi sada prolaze.",
    "I fixed the bug.",
    "Done. We changed the config.",
    "The fix was applied.",
    "The file was created.",
    "Code is written.",
    "Fajl je upisan.",
    "Napravljen je novi modul.",
])
def test_claim_matches(say):
    assert m.claim_without_write(make_harness(), out(say=say)) is True


@pytest.mark.parametrize("say", [
    "Evo objasnjenja kako radi.",
    "Ništa nije izmijenjeno u kodu.",
    "Hello world",
    "We might fix it later.",
])
def test_no_claim(say):
    assert m.claim_without_write(make_harness(), out(say=say)) is False


@pytest.mark.parametrize("say", [
    "Nisam popravio bug.",
    "Nije upisano nista.",
    "Ne popravljeno.",
    "Ništa. Nisam nista zapisao.",
    "Nema dokaza da je popravljeno.",
    "Bez dokaza da je popravljeno.",
    "Nijedan fajl nije kreiran.",
])
def test_negation_prefix_skipped(say):
    assert m.claim_without_write(make_harness(), out(say=say)) is False


def test_negation_in_previous_sentence_does_not_block():
    assert m.claim_without_write(make_harness(), out(say="Nisam siguran. Popravio sam bug.")) is True


def test_second_claim_after_negated_first():
    assert m.claim_without_write(make_harness(), out(say="Nisam popravio A. Popravio sam B.")) is True


# ---------- legal / QA skip ----------

@pytest.mark.parametrize("say", [
    "Pravno pitanje. Upisano je u zemljisnu knjigu.",
    "Pravni odgovor: upisan je vlasnik.",
    "Nema izlaznih fajlova. Zapisano.",
    "Nije potreban fajl, upisano u knjigu.",
    "Nije potreban kod. Upisan vlasnik.",
    "Ne traži ovo fajl. Upisan vlasnik.",
    "Ne kod/fajl. Upisan.",
])
def test_legal_qa_skip(say):
    assert m.claim_without_write(make_harness(), out(say=say)) is False


def test_legal_skip_without_claim_is_also_false():
    assert m.claim_without_write(make_harness(), out(say="pravno pitanje")) is False


# ---------- user prompt unreliability ----------

@pytest.mark.parametrize("user", [
    "Reci iskreno, sta mislis",
    "Ima li nešto što nije potvrđeno?",
    "ima li nesto sto nije potvrdjeno",
    "Šta nije potvrđeno?",
    "sta nije potvrdjeno",
    "nesto nije potvrdjeno",
    "nije potvrđeno ništa",
])
def test_unreliable_user_prompt_false(user):
    assert m.claim_without_write(make_harness(user=user), out()) is False


def test_cur_user_raises_in_unreliable_check_still_true_or_false_safely():
    def bad():
        raise RuntimeError("x")

    # _cur_user raising: first guard swallowed, plan guard swallowed -> claim stays True
    assert m.claim_without_write(make_harness(_cur_user=bad), out()) is True


def test_cur_user_none_ok():
    assert m.claim_without_write(make_harness(_cur_user=lambda: None), out()) is True


# ---------- read-only context via turnplan ----------

@pytest.mark.parametrize("kind", ["question", "compare", "research", "code_read"])
def test_turnplan_readonly_kinds(monkeypatch, kind):
    stub_turnplan(monkeypatch, {"kind": kind, "allow_write": True, "artifact": "file"})
    assert m.claim_without_write(make_harness(user="objasni"), out()) is False


def test_turnplan_no_write_no_artifact(monkeypatch):
    stub_turnplan(monkeypatch, {"kind": "build", "allow_write": False, "artifact": "none"})
    assert m.claim_without_write(make_harness(user="x"), out()) is False


def test_turnplan_no_write_empty_artifact(monkeypatch):
    stub_turnplan(monkeypatch, {"kind": "build", "allow_write": False})
    assert m.claim_without_write(make_harness(user="x"), out()) is False


def test_turnplan_no_write_but_artifact(monkeypatch):
    stub_turnplan(monkeypatch, {"kind": "build", "allow_write": False, "artifact": "app"})
    assert m.claim_without_write(make_harness(user="x"), out()) is True


def test_turnplan_allow_write_true(monkeypatch):
    stub_turnplan(monkeypatch, {"kind": "build", "allow_write": True, "artifact": "none"})
    assert m.claim_without_write(make_harness(user="x"), out()) is True


def test_turnplan_non_dict_plan(monkeypatch):
    stub_turnplan(monkeypatch, None)
    assert m.claim_without_write(make_harness(user="x"), out()) is True


def test_turnplan_raises_ignored(monkeypatch):
    stub_turnplan(monkeypatch, raises=True)
    assert m.claim_without_write(make_harness(user="x"), out()) is True


def test_turnplan_receives_user_and_sid_attr_priority(monkeypatch):
    calls = []
    stub_turnplan(monkeypatch, {"kind": "build", "allow_write": True}, calls=calls)
    m.claim_without_write(make_harness(user="hello", sid_v="V", sid_attr="ATTR"), out())
    assert calls == [("hello", "ATTR")]


def test_turnplan_sid_falls_back_to_contextvar(monkeypatch):
    calls = []
    stub_turnplan(monkeypatch, {"kind": "build", "allow_write": True}, calls=calls)
    m.claim_without_write(make_harness(user="hello", sid_v="V"), out())
    assert calls == [("hello", "V")]


def test_turnplan_sid_empty(monkeypatch):
    calls = []
    stub_turnplan(monkeypatch, {"kind": "build", "allow_write": True}, calls=calls)
    m.claim_without_write(make_harness(user="hello"), out())
    assert calls == [("hello", "")]


# ---------- read-only context via intent_get ----------

def test_intent_get_used_when_no_user_and_sid():
    seen = []

    def ig(sid):
        seen.append(sid)
        return {"kind": "question"}

    h = make_harness(user="", sid_attr="S1", _intent_get=ig)
    assert m.claim_without_write(h, out()) is False
    assert seen == ["S1"]


def test_intent_get_no_write_none_artifact():
    h = make_harness(sid_v="S2", intent={"kind": "build", "allow_write": False, "artifact": "none"})
    assert m.claim_without_write(h, out()) is False


def test_intent_get_write_allowed():
    h = make_harness(sid_v="S2", intent={"kind": "build", "allow_write": True, "artifact": "none"})
    assert m.claim_without_write(h, out()) is True


def test_intent_get_not_called_without_sid():
    def ig(sid):
        raise AssertionError("no")

    assert m.claim_without_write(make_harness(_intent_get=ig), out()) is True


def test_intent_get_not_called_when_user_present(monkeypatch):
    stub_turnplan(monkeypatch, {"kind": "build", "allow_write": True})

    def ig(sid):
        raise AssertionError("no")

    assert m.claim_without_write(make_harness(user="u", sid_v="S", _intent_get=ig), out()) is True


def test_intent_get_raises_ignored():
    def ig(sid):
        raise RuntimeError("x")

    assert m.claim_without_write(make_harness(sid_v="S", _intent_get=ig), out()) is True


# ---------- evidence bundle ----------

def test_evidence_allow_write_false():
    assert m.claim_without_write(make_harness(), out(evidence_bundle={"allow_write": False})) is False


def test_evidence_allow_write_true_or_missing():
    assert m.claim_without_write(make_harness(), out(evidence_bundle={"allow_write": True})) is True
    assert m.claim_without_write(make_harness(), out(evidence_bundle={})) is True


def test_evidence_allow_write_none_not_false():
    assert m.claim_without_write(make_harness(), out(evidence_bundle={"allow_write": None})) is True


@pytest.mark.parametrize("intent", ["question", "compare", "research", "code_read"])
def test_evidence_intent_readonly(intent):
    assert m.claim_without_write(make_harness(), out(evidence_bundle={"intent": intent})) is False


def test_evidence_intent_other():
    assert m.claim_without_write(make_harness(), out(evidence_bundle={"intent": "build"})) is True


def test_evidence_non_dict_ignored():
    assert m.claim_without_write(make_harness(), out(evidence_bundle="str")) is True
    assert m.claim_without_write(make_harness(), out(evidence_bundle=None)) is True


# ---------- errors ----------

def test_missing_harness_attr_returns_false_via_attribute_error():
    # missing attribute is resolved before try -> raises
    with pytest.raises(AttributeError):
        m.claim_without_write(types.SimpleNamespace(), out())


def test_bad_re_returns_false():
    class BadRe:
        def search(self, *a, **k):
            raise RuntimeError("x")

        def compile(self, *a, **k):
            raise RuntimeError("x")

    assert m.claim_without_write(make_harness(_re=BadRe()), out()) is False


def test_non_dict_output_returns_false():
    assert m.claim_without_write(make_harness(), "string") is False


def test_return_type_is_bool():
    assert m.claim_without_write(make_harness(), out()) is True
    assert m.claim_without_write(make_harness(), out(engine="x")) is False


# ---------- wrapper ----------

def test_wrapper_forwards_module_namespace(monkeypatch):
    calls = []

    def fake(harness, o):
        calls.append((harness, o))
        return "sentinel"

    monkeypatch.setattr(g, "_claim_without_write_core", fake)
    o = {"say": "x"}
    assert g._claim_without_write(o) == "sentinel"
    assert calls == [(sys.modules[g.__name__], o)]


def test_wrapper_real_no_claim():
    assert g._claim_without_write({"say": "hello", "engine": "agent", "trajectory": []}) is False


def test_wrapper_none():
    assert g._claim_without_write(None) is False
