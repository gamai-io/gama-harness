"""Offline characterization tests for gama_logic_verify and the gama_harness logic wrappers."""
from types import SimpleNamespace

import pytest

import gama_logic_verify as lv
import gama_harness as g


H = SimpleNamespace(_folda=g._folda, _re=g._re)
H._logic_who = lambda tok, cast: lv.logic_who(H, tok, cast)
H._logic_parse = lambda text: lv.logic_parse(H, text)
H._logic_ok = lambda seq, cons: lv.logic_ok(H, seq, cons)
H._orig_disp = lambda orig, w: lv.orig_disp(H, orig, w)

CAST4 = "Ana, Boris, Cene i Dario sjede u redu. "
TEXT = CAST4 + "Ana je prva. Boris sjedi odmah desno od Ana. Dario je zadnji."
ORDER = ["ana", "boris", "cene", "dario"]


# ---------- (1) _logic_who ----------
def test_who_exact_and_case_accent():
    cast = ["ana", "dario", "boris"]
    assert lv.logic_who(H, "ANA", cast) == "ana"
    assert g._logic_who("Boris", cast) == "boris"
    assert lv.logic_who(H, "Čene", ["cene", "ana", "boris"]) == "cene"


def test_who_ana_ane_and_dario_dariu():
    cast = ["ana", "dario", "boris"]
    assert lv.logic_who(H, "Ane", cast) == "ana"
    assert lv.logic_who(H, "dariu", cast) == "dario"


def test_who_ambiguous_prefix_none():
    assert lv.logic_who(H, "mar", ["marko", "marta", "ana"]) is None


def test_who_short_tokens_none():
    assert lv.logic_who(H, "an", ["ana", "boris"]) is None
    assert lv.logic_who(H, "", ["ana"]) is None
    assert lv.logic_who(H, None, ["ana"]) is None


def test_who_no_match_none():
    assert lv.logic_who(H, "zzz", ["ana", "boris"]) is None


def test_who_exception_none():
    assert lv.logic_who(H, "ana", None) is None


# ---------- (2) _logic_parse ----------
def test_parse_none_without_seating_keyword():
    assert lv.logic_parse(H, "Ana, Boris i Cene su prijatelji. Ana je prva. Cene je zadnji.") is None


def test_parse_cast_orig_and_constraints():
    cast, orig, cons = lv.logic_parse(H, TEXT)
    assert cast == ORDER
    assert orig == {"ana": "Ana", "boris": "Boris", "cene": "Cene", "dario": "Dario"}
    assert cons == [("first", "ana", None), ("right_of", "boris", "ana"), ("last", "dario", None)]


def test_parse_cast_only_from_first_sentence():
    t = "Ana, Boris i Cene sjede u redu. Ana je prva. Cene je zadnji. Dario ne sjedi."
    cast, orig, cons = lv.logic_parse(H, t)
    assert cast == ["ana", "boris", "cene"]
    assert "dario" not in orig


def test_parse_orig_keeps_first_original_case():
    t = "Ana, ANA? Ana"  # sanity: regex needs Capitalized+lowercase only
    t = "Ana, Boris, Cene i Čene sjede u redu. Ana je prva. Cene je zadnji."
    cast, orig, cons = lv.logic_parse(H, t)
    assert cast == ["ana", "boris", "cene"] and orig["cene"] == "Cene"


def test_parse_cast_size_limits():
    assert lv.logic_parse(H, "Ana i Boris sjede. Ana je prva. Boris je zadnji.") is None
    nine = "Aaa, Bbb, Ccc, Ddd, Eee, Fff, Ggg, Hhh i Iii sjede u redu. Aaa je prva. Iii je zadnji."
    assert lv.logic_parse(H, nine) is None
    eight = "Aaa, Bbb, Ccc, Ddd, Eee, Fff, Ggg i Hhh sjede u redu. Aaa je prva. Hhh je zadnji."
    assert lv.logic_parse(H, eight)[0] == ["aaa", "bbb", "ccc", "ddd", "eee", "fff", "ggg", "hhh"]


@pytest.mark.parametrize("sentence,expected", [
    ("Ana je prva.", ("first", "ana", None)),
    ("Ana je prvi.", ("first", "ana", None)),
    ("Cene je zadnji.", ("last", "cene", None)),
    ("Cene je posljednja.", ("last", "cene", None)),
    ("Boris nije prvi ni zadnji.", ("mid", "boris", None)),
    ("Boris sjedi odmah desno od Ana.", ("right_of", "boris", "ana")),
    ("Boris sjedi odmah lijevo od Cene.", ("left_of", "boris", "cene")),
    ("Ana nije susjed Cene.", ("not_adj", "ana", "cene")),
    ("Ana nisu susjedi Cene.", ("not_adj", "ana", "cene")),
])
def test_parse_each_constraint(sentence, expected):
    t = "Ana, Boris i Cene sjede u redu. " + sentence + " Dario nema veze. Ana je prva."
    r = lv.logic_parse(H, t)
    assert r is not None
    assert expected in r[2]


def test_parse_right_of_variant_deduped():
    t = ("Ana, Boris i Cene sjede u redu. Boris sjedi odmah desno od Ana. "
         "Boris je odmah desno od Ana. Cene je zadnji.")
    cons = lv.logic_parse(H, t)[2]
    assert cons.count(("right_of", "boris", "ana")) == 1


def test_parse_right_of_variant_alone():
    t = "Ana, Boris i Cene sjede u redu. Boris se nalazi odmah desno od Ana. Cene je zadnji."
    assert ("right_of", "boris", "ana") in lv.logic_parse(H, t)[2]


def test_parse_fewer_than_two_constraints_none():
    assert lv.logic_parse(H, "Ana, Boris i Cene sjede u redu. Ana je prva.") is None


def test_parse_malformed_exception_none(monkeypatch):
    h = SimpleNamespace(_folda=None, _re=g._re, _logic_who=H._logic_who)
    assert lv.logic_parse(h, TEXT) is None
    assert lv.logic_parse(H, None) is None


# ---------- (3) _logic_ok ----------
@pytest.mark.parametrize("seq,cons,ok", [
    (["a", "b", "c"], [("first", "a", None)], True),
    (["b", "a", "c"], [("first", "a", None)], False),
    (["a", "b", "c"], [("last", "c", None)], True),
    (["a", "c", "b"], [("last", "c", None)], False),
    (["a", "b", "c"], [("mid", "b", None)], True),
    (["b", "a", "c"], [("mid", "b", None)], False),
    (["a", "c", "b"], [("mid", "b", None)], False),
    (["a", "b", "c"], [("right_of", "b", "a")], True),
    (["b", "a", "c"], [("right_of", "b", "a")], False),
    (["a", "b", "c"], [("left_of", "a", "b")], True),
    (["b", "a", "c"], [("left_of", "a", "b")], False),
    (["a", "b", "c"], [("not_adj", "a", "c")], True),
    (["a", "b", "c"], [("not_adj", "a", "b")], False),
    (["a", "b", "c"], [], True),
])
def test_ok_each_type(seq, cons, ok):
    assert lv.logic_ok(H, seq, cons) is ok
    assert g._logic_ok(seq, cons) is ok


# ---------- (4) _logic_solve ----------
def test_solve_unique_original_case():
    assert lv.logic_solve(g, TEXT) == ["Ana", "Boris", "Cene", "Dario"]
    # g._logic_solve is masked to _pub_none under the external profile; core is exercised directly


def test_solve_ambiguous_none():
    t = "Ana, Boris, Cene i Dario sjede u redu. Ana je prva. Dario je zadnji."
    assert lv.logic_solve(g, t) is None


def test_solve_no_solution_none():
    t = "Ana, Boris i Cene sjede u redu. Ana je prva. Boris je prvi."
    assert lv.logic_solve(g, t) is None


def test_solve_unparseable_none():
    assert lv.logic_solve(g, "bez ičega") is None


# ---------- (5) _orig_disp ----------
def test_orig_disp_mapping_fallback_exception():
    assert lv.orig_disp(H, {"ana": "ANA"}, "ana") == "ANA"
    assert lv.orig_disp(H, {}, "boris") == "Boris"
    assert lv.orig_disp(H, None, "boris") == "boris"
    assert g._orig_disp({"x": "Y"}, "x") == "Y"


# ---------- (6) _logic_det_verify ----------
def _dv(text, say):
    return lv.logic_det_verify(g, text, say)


def test_det_none_no_keyword():
    assert _dv("Ana, Boris i Cene su tu. Ana je prva. Cene je zadnji.", "Ana Boris Cene") is None


def test_det_none_cast_size():
    assert _dv("Ana i Boris sjede. Ana je prva. Boris je zadnji.", "Ana Boris") is None
    nine = "Aaa, Bbb, Ccc, Ddd, Eee, Fff, Ggg, Hhh i Iii sjede u redu. Aaa je prva. Iii je zadnji."
    assert _dv(nine, "Aaa Bbb") is None


def test_det_none_few_constraints():
    assert _dv("Ana, Boris i Cene sjede u redu. Ana je prva.", "Ana Boris Cene") is None


def test_det_correct_order():
    assert _dv(TEXT, "Ana, Boris, Cene, Dario") == (True, "")


def test_det_unique_answer_ignores_extra_words():
    assert _dv(TEXT, "Redoslijed je: Ana pa Boris pa Cene pa Dario. Hvala!") == (True, "")
    assert _dv(TEXT, "Ana Ana Boris Cene Dario Dario") == (True, "")


def test_det_none_when_answer_incomplete():
    assert _dv(TEXT, "Ana Boris") is None


def test_det_wrong_first():
    ok, why = _dv(TEXT, "Boris Ana Cene Dario")
    assert ok is False and "prvi" in why and "ana" in why


def test_det_wrong_last():
    t = "Ana, Boris i Cene sjede u redu. Cene je zadnji. Boris je prvi."
    ok, why = _dv(t, "Boris Cene Ana")
    assert ok is False and "zadnji" in why and "cene" in why


def test_det_wrong_mid():
    t = "Ana, Boris i Cene sjede u redu. Boris nije prvi ni zadnji. Ana je prva."
    ok, why = _dv(t, "Boris Ana Cene")
    assert ok is False and "ne smije biti prvi ni zadnji" in why


def test_det_wrong_right_of():
    t = "Ana, Boris i Cene sjede u redu. Boris sjedi odmah desno od Cene. Ana je prva."
    ok, why = _dv(t, "Ana Boris Cene")
    assert ok is False and "desno od cene" in why


def test_det_wrong_left_of():
    t = "Ana, Boris i Cene sjede u redu. Boris sjedi odmah lijevo od Cene. Ana je prva."
    ok, why = _dv(t, "Ana Cene Boris")
    assert ok is False and "lijevo od cene" in why


def test_det_wrong_not_adj():
    t = "Ana, Boris i Cene sjede u redu. Ana nije susjed Boris. Cene je zadnji."
    ok, why = _dv(t, "Ana Boris Cene")
    assert ok is False and "susjed" in why and "1 i 2" in why


def test_det_exception_none():
    h = SimpleNamespace(_folda=None, _re=g._re, _logic_who=H._logic_who)
    assert lv.logic_det_verify(h, TEXT, "Ana Boris Cene Dario") is None


# ---------- (7) wrappers & live seams ----------
def test_wrappers_delegate_to_core(monkeypatch):
    calls = []
    # _logic_solve wrapper is masked to _pub_none in external profile, so it is excluded here
    for name, core in [("_logic_who_core", "who"), ("_logic_parse_core", "parse"), ("_logic_ok_core", "ok"),
                       ("_orig_disp_core", "disp"),
                       ("_logic_det_verify_core", "det")]:
        monkeypatch.setattr(g, name, lambda h, *a, _c=core: (calls.append((_c, h, a)) or _c))
    assert g._logic_who("a", ["b"]) == "who"
    assert g._logic_parse("t") == "parse"
    assert g._logic_ok(["a"], []) == "ok"
    assert g._orig_disp({}, "w") == "disp"
    assert g._logic_det_verify("t", "s") == "det"
    assert all(h is g for _, h, _ in calls) and len(calls) == 5


def test_seam_folda_honored(monkeypatch):
    monkeypatch.setattr(g, "_folda", lambda s: "ana")
    assert g._logic_who("whatever", ["ana", "boris"]) == "ana"


def test_seam_logic_who_honored_in_parse(monkeypatch):
    monkeypatch.setattr(g, "_logic_who", lambda tok, cast: None)
    assert g._logic_parse(TEXT) is None


def test_seam_logic_parse_honored_in_solve(monkeypatch):
    monkeypatch.setattr(g, "_logic_parse", lambda text: (["a", "b"], {"a": "A!", "b": "B!"}, [("first", "a", None)]))
    assert lv.logic_solve(g, "x") == ["A!", "B!"]


def test_seam_logic_ok_and_orig_disp_honored_in_solve(monkeypatch):
    monkeypatch.setattr(g, "_logic_parse", lambda text: (["a", "b"], {}, []))
    monkeypatch.setattr(g, "_logic_ok", lambda seq, cons: seq == ("b", "a"))
    monkeypatch.setattr(g, "_orig_disp", lambda orig, w: w.upper())
    assert lv.logic_solve(g, "x") == ["B", "A"]


def test_seam_logic_who_honored_in_det_verify(monkeypatch):
    monkeypatch.setattr(g, "_logic_who", lambda tok, cast: None)
    assert g._logic_det_verify(TEXT, "Ana Boris Cene Dario") is None
