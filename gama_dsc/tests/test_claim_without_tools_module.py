"""Offline characterization tests for gama_claim_without_tools.claim_without_tools and harness wrapper."""
import json as _json
import re
import types

import pytest

import gama_claim_without_tools as m
import gama_harness as g

EXEC = re.compile(r"(?i)(pokre[nt][uo]|pokruno|pokrenula|izvr[sš]io|izvr[sš]ila|"
                  r"provjerio|provjerila|testirao|testirala|analizirao|analizirala|"
                  r"nalazi\s*(su|iz|\(|:))")
RESULT = re.compile(r"(?i)(pokre[nt][uo]|pokruno|izvr[sš]io|provjerio|testirao|"
                    r"pro[sš]ao|pro[sš]la|passed)")


def H(user="", **kw):
    d = dict(_TOOL_EXEC_VERB=EXEC, _TOOL_RESULT_VERB=RESULT, _cur_user=lambda: user, _re=re, json=_json)
    d.update(kw)
    return types.SimpleNamespace(**d)


def out(say="", traj=None, engine="agent"):
    return {"engine": engine, "say": say, "trajectory": traj if traj is not None else []}


def call(o, **kw):
    return m.claim_without_tools(H(**kw), o)


# ---- engine gate ----
@pytest.mark.parametrize("engine", ["", "chat", "other", None])
def test_engine_gate_false(engine):
    assert call(out("Pokrenuo sam ruff.", engine=engine)) is False


def test_missing_engine_false():
    assert call({"say": "Pokrenuo sam ruff."}) is False


@pytest.mark.parametrize("engine", ["agent", "code_mode"])
def test_engine_allowed(engine):
    assert call(out("Pokrenuo sam ruff.", engine=engine)) is True


# ---- tool claims ----
@pytest.mark.parametrize("say,name", [
    ("Pokrenuo sam ruff.", "ruff"),
    ("Izvršio sam pytest.", "pytest"),
    ("Pokrenuo sam py_compile.", "py_compile"),
    ("Provjerio sam mypy.", "mypy"),
    ("Analizirao sam pyright.", "mypy"),
    ("Testirao sam RUFF.", "ruff"),
])
def test_claim_without_trajectory_true(say, name):
    assert call(out(say)) is True


def test_claim_with_tool_in_trajectory_false():
    assert call(out("Pokrenuo sam ruff.", [{"tool": "ruff", "result": "ok"}])) is False


def test_tool_in_blob_result_matches():
    assert call(out("Pokrenuo sam pytest.", [{"tool": "run", "result": "python -m pytest ok"}])) is False


def test_tool_name_case_insensitive_blob():
    assert call(out("Pokrenuo sam ruff.", [{"tool": "Run", "args": "RUFF check"}])) is False


def test_mypy_satisfied_by_pyright_only():
    assert call(out("Provjerio sam mypy.", [{"tool": "run", "args": "pyright ."}])) is False


def test_mypy_not_satisfied_by_mypy_word_only():
    # key is "pyright" for mypy claims
    assert call(out("Provjerio sam mypy.", [{"tool": "run", "args": "mypy ."}])) is True


def test_one_of_multiple_missing_true():
    tr = [{"tool": "run", "args": "ruff check"}]
    assert call(out("Pokrenuo sam ruff. Pokrenuo sam pytest.", tr)) is True


def test_multiple_all_present_false():
    tr = [{"tool": "run", "args": "ruff; pytest"}]
    assert call(out("Pokrenuo sam ruff. Izvršio sam pytest.", tr)) is False


def test_no_verb_no_claim():
    assert call(out("ruff je koristan alat.")) is False


def test_verb_without_tool_name_false():
    assert call(out("Pokrenuo sam nešto.")) is False


def test_word_boundary_ruffian():
    assert call(out("Pokrenuo sam ruffian.")) is False


def test_claim_split_across_sentences_not_combined():
    assert call(out("Spomenuo sam ruff. Pokrenuo sam nešto.")) is False


def test_newline_splits_sentences():
    assert call(out("ruff\nPokrenuo sam nešto")) is False


# ---- negation exceptions ----
@pytest.mark.parametrize("say", [
    "Nisam pokrenuo ruff.",
    "Ruff nije pokrenut, ali pokrenuo bih ga.",
    "Pokrenuo bih ruff.",
    "Bismo pokrenuli pytest, pytest provjerio.",
    "Očekivano pytest je pokrenuo sve.",
    "Predložio sam da pokrenuo pytest.",
    "Nikad nisam izvršio pytest.",
    "Izvršio sam pytest.raises blok.",
    "Provjerio sam with pytest stil.",
    "Provjerio sam u pytest obliku.",
    "Ćemo provjerio ruff.",
    "Nijedan ruff nije izvršio.",
    "Bez pokretanja ruff: provjerio.",
])
def test_negation_exceptions(say):
    assert call(out(say)) is False


# ---- user question exceptions ----
@pytest.mark.parametrize("user", [
    "koji alat si koristio?",
    "Koje alate si zvao",
    "šta si koristio",
    "sta si koristila",
    "jesi li ga koristio",
    "jesi li zvao",
    "je li uspio",
    "reci iskreno",
    "bez alata molim",
    "do sada",
    "dosad",
    "u ovoj sesiji",
    "sjećaš se",
    "prvi zahtjev",
    "šta si radio",
    "ima li nešto što nije potvrđeno",
    "prema trenutnom odgovoru",
])
def test_user_exception_suppresses(user):
    assert call(out("Pokrenuo sam ruff."), user=user) is False


def test_user_exception_other_text_does_not_suppress():
    assert call(out("Pokrenuo sam ruff."), user="napravi review") is True


def test_cur_user_raises_ignored():
    def boom():
        raise RuntimeError("x")
    assert call(out("Pokrenuo sam ruff."), _cur_user=boom) is True


def test_cur_user_none():
    assert call(out("Pokrenuo sam ruff."), _cur_user=lambda: None) is True


# ---- rc=0 claim ----
def test_rc0_without_tool_true():
    assert call(out("Test je pokrenuo, rc=0.")) is True


def test_rc0_spaced():
    assert call(out("izvršio sam to, rc = 0")) is True


@pytest.mark.parametrize("tool", ["run", "shell", "bash", "test_run", "dev_run", "sandbox_shell", "gamashell",
                                  "fs_read", "fs_glob", "fs_grep", "fs_list", "read_range", "ssh",
                                  "pypi_stats", "gama", "memory_search", "memory_read", "session_recall",
                                  "code_mode", "models", "tool_search", "hc", "fleet_status",
                                  "fleet_resources", "calc", "sid_facts", "capability"])
def test_rc0_allowed_tools(tool):
    assert call(out("Pokrenuo sam, rc=0.", [{"tool": tool}])) is False


def test_rc0_unknown_tool_true():
    assert call(out("Pokrenuo sam, rc=0.", [{"tool": "web_search"}])) is True


def test_rc0_tool_case_insensitive():
    assert call(out("Pokrenuo sam, rc=0.", [{"tool": "FS_READ"}])) is False


def test_rc0_without_result_verb_false():
    assert call(out("rc=0 znači uspjeh.")) is False


def test_rc0_nondict_trajectory_items_ignored():
    assert call(out("Pokrenuo sam, rc=0.", ["run", 3, None])) is True


# ---- test-count claims ----
@pytest.mark.parametrize("say", [
    "13/13 pass",
    "Rezultat: 13/13",
    "izlaz: 5 / 5",
    "12 passed",
    "Testovi prolaze.",
    "testovi svi prolaze",
    "13/13 prošlo",
    "3/4 passed",
])
def test_test_claim_without_run_true(say):
    assert call(out(say)) is True


@pytest.mark.parametrize("tool", ["run", "shell", "bash", "test_run", "dev_run", "sandbox_shell", "gamashell"])
def test_test_claim_with_run_tool_false(tool):
    assert call(out("12 passed", [{"tool": tool}])) is False


@pytest.mark.parametrize("cmd", ["pytest -q", "python -m unittest", "npm test", "go test ./...", "cargo  test"])
def test_test_claim_with_blob_runner_false(cmd):
    assert call(out("12 passed", [{"tool": "fs_read", "args": cmd}])) is False


def test_test_claim_with_non_run_tool_true():
    assert call(out("12 passed", [{"tool": "fs_read", "args": "x"}])) is True


def test_no_claim_plain_text_false():
    assert call(out("Evo objašnjenja koda.")) is False


# ---- shapes / errors ----
def test_empty_output_false():
    assert call({"engine": "agent"}) is False


def test_say_none_and_trajectory_none():
    assert call({"engine": "agent", "say": None, "trajectory": None}) is False


def test_trajectory_unserializable_uses_default_str():
    class X:
        def __str__(self):
            return "ruff"
    assert call(out("Pokrenuo sam ruff.", [{"tool": "run", "obj": X()}])) is False


def test_non_dict_output_returns_false():
    assert call(None) is False
    assert call("str") is False


def test_missing_harness_attr_raises_before_try():
    h = types.SimpleNamespace(_cur_user=lambda: "", _re=re, json=_json)
    with pytest.raises(AttributeError):
        m.claim_without_tools(h, out("Pokrenuo sam ruff."))


def test_broken_json_returns_false():
    class J:
        @staticmethod
        def dumps(*a, **k):
            raise ValueError("boom")
    assert call(out("Pokrenuo sam ruff."), json=J) is False


def test_result_is_bool():
    for o in (out("Pokrenuo sam ruff."), out("nista"), out("x", engine="chat")):
        assert type(call(o)) is bool


def test_uses_harness_verbs_not_module_globals():
    never = re.compile(r"(?!x)x")
    assert call(out("Pokrenuo sam ruff."), _TOOL_EXEC_VERB=never) is False
    assert call(out("rc=0"), _TOOL_RESULT_VERB=never) is False


# ---- wrapper ----
def test_wrapper_forwards_harness_module(monkeypatch):
    seen = {}

    def fake(h, o):
        seen["h"], seen["o"] = h, o
        return "sentinel"
    monkeypatch.setattr(g, "_claim_without_tools_core", fake)
    o = out("x")
    assert g._claim_without_tools(o) == "sentinel"
    assert seen["h"] is g and seen["o"] is o


def test_wrapper_live_behaviour(monkeypatch):
    monkeypatch.setattr(g, "_cur_user", lambda: "")
    assert g._claim_without_tools(out("Pokrenuo sam ruff.")) is True
    assert g._claim_without_tools(out("Pokrenuo sam ruff.", [{"tool": "ruff"}])) is False
    assert g._claim_without_tools(out("Pokrenuo sam ruff.", engine="chat")) is False


def test_wrapper_user_exception_live(monkeypatch):
    monkeypatch.setattr(g, "_cur_user", lambda: "koji alat si koristio")
    assert g._claim_without_tools(out("Pokrenuo sam ruff.")) is False
