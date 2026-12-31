# -*- coding: utf-8 -*-
"""Offline characterization tests for extracted gama_ponuda_last_say.ponuda_last_say."""
import copy
from decimal import Decimal as D, ROUND_HALF_UP
from types import SimpleNamespace

import pytest

import gama_harness as g
import gama_ponuda_last_say as m


def _dec(x):
    s = str(x).strip().replace(",", ".")
    return D(s) if s else D("0")


def _f2(x):
    return str(D(str(x)).quantize(D("0.01"), rounding=ROUND_HALF_UP))


def _h(dec=_dec):
    return SimpleNamespace(_f2=_f2, _ponuda_dec=dec)


def _say(rec, note="", h=None):
    return m.ponuda_last_say(h or _h(), rec, note=note)


def test_empty_record_shapes():
    out = _say({})
    assert out.split("\n") == [
        "**Zadnja ponuda — ? (konto ?)**",
        "Stavke:",
        "- (nema stavki)",
        "Ukupno bez PDV: **0.00 KM**",
        "PDV 17%: **0.00 KM**",
        "Ukupno sa PDV: **0.00 KM**",
    ]


@pytest.mark.parametrize("rec", [{"kupac": None, "items": None}, {"kupac": "", "items": []}])
def test_none_and_empty_falsy_values(rec):
    out = _say(rec)
    assert "(konto ?)" in out and "- (nema stavki)" in out


def test_full_record_with_items_and_rabat():
    rec = {
        "kupac": {"naziv": "Šećerana d.o.o.", "konto": "2020"},
        "num": "P-7",
        "rabat": "10",
        "items": [
            {"code": "A1", "naziv": "Čaj", "qty": 2, "vpc": "100,00"},
            {"code": "B2", "naziv": "Kafa", "qty": "3", "vpc": 50},
        ],
    }
    lines = _say(rec).split("\n")
    assert lines[0] == "**Zadnja ponuda P-7 — Šećerana d.o.o. (konto 2020)**"
    assert lines[1] == "Stavke:"
    assert lines[2] == "- A1 — Čaj — 2 × 90.00 = 180.00 KM (bez PDV)"
    assert lines[3] == "- B2 — Kafa — 3 × 45.00 = 135.00 KM (bez PDV)"
    assert lines[4] == "Ukupno bez PDV: **315.00 KM**"
    assert lines[5] == "PDV 17%: **53.55 KM**"
    assert lines[6] == "Ukupno sa PDV: **368.55 KM**"
    assert len(lines) == 7


def test_explicit_totals_override_computed():
    rec = {"items": [{"code": "x", "naziv": "y", "qty": 1, "vpc": 100}],
           "net": "200,00", "pdv": "34", "gross": "234"}
    out = _say(rec)
    assert "Ukupno bez PDV: **200.00 KM**" in out
    assert "PDV 17%: **34.00 KM**" in out
    assert "Ukupno sa PDV: **234.00 KM**" in out


def test_partial_totals_computed_from_net():
    out = _say({"net": "100"})
    # net given but no items: pdv/gross derive from computed net (0), not given net
    assert "Ukupno bez PDV: **100.00 KM**" in out
    assert "PDV 17%: **0.00 KM**" in out
    assert "Ukupno sa PDV: **0.00 KM**" in out
    assert "Ukupno sa PDV: **5.00 KM**" in _say({"gross": 5})
    assert "Ukupno bez PDV: **0.00 KM**" in _say({"net": 0, "items": [{"qty": 1, "vpc": 10}]})


def test_pdv_rounding_half_up():
    out = _say({"items": [{"code": "c", "naziv": "n", "qty": 1, "vpc": "0.50"}]})
    assert "PDV 17%: **0.09 KM**" in out
    assert "Ukupno sa PDV: **0.59 KM**" in out


def test_fallback_when_total_conversion_raises():
    def bad(x):
        if isinstance(x, str) and x == "bad":
            raise ValueError("nope")
        return _dec(x)
    rec = {"items": [{"code": "c", "naziv": "n", "qty": 2, "vpc": 100}], "net": "bad", "pdv": 1, "gross": 2}
    out = _say(rec, h=_h(bad))
    assert "Ukupno bez PDV: **200.00 KM**" in out
    assert "PDV 17%: **34.00 KM**" in out
    assert "Ukupno sa PDV: **200.00 KM**" in out


def test_invalid_item_fields_fall_back_to_zero():
    def dec(x):
        if x == "xx":
            raise ValueError
        return _dec(x)
    rec = {"items": [
        {"code": "a", "naziv": "n", "qty": "abc", "vpc": 10},
        {"code": "b", "naziv": "n", "qty": 2, "vpc": "xx"},
        {"code": "c", "naziv": "n", "qty": None, "vpc": None},
        {"code": "d", "naziv": "n", "qty": 1.9, "vpc": "1,5"},
    ]}
    out = _say(rec, h=_h(dec))
    assert "- a — n — 0 × 10.00 = 0.00 KM (bez PDV)" in out
    assert "- b — n — 2 × 0.00 = 0.00 KM (bez PDV)" in out
    assert "- c — n — 0 × 0.00 = 0.00 KM (bez PDV)" in out
    assert "- d — n — 1 × 1.50 = 1.50 KM (bez PDV)" in out
    assert "Ukupno bez PDV: **1.50 KM**" in out


def test_missing_item_code_and_name_render_none():
    out = _say({"items": [{"qty": 1, "vpc": 1}]})
    assert "- None — None — 1 × 1.00 = 1.00 KM (bez PDV)" in out


def test_invalid_item_type_raises():
    with pytest.raises(AttributeError):
        _say({"items": ["not-a-dict"]})
    with pytest.raises(TypeError):
        _say({"items": 5})


def test_invalid_rabat_propagates():
    def dec(x):
        raise ValueError("bad")
    with pytest.raises(ValueError):
        _say({"rabat": "zzz"}, h=_h(dec))


def test_zero_rabat_means_no_discount():
    out = _say({"rabat": 0, "items": [{"code": "a", "naziv": "n", "qty": 1, "vpc": 10}]})
    assert "1 × 10.00 = 10.00" in out


def test_num_variants():
    assert _say({"num": 12}).startswith("**Zadnja ponuda 12 — ")
    assert _say({"num": 0}).startswith("**Zadnja ponuda — ")
    assert _say({"num": ""}).startswith("**Zadnja ponuda — ")
    assert _say({"num": "Ž-1"}).startswith("**Zadnja ponuda Ž-1 — ")


def test_customer_fallbacks():
    assert _say({"kupac": {"naziv": "", "konto": None}}).split("\n")[0] == "**Zadnja ponuda — ? (konto ?)**"
    assert _say({"kupac": {"naziv": "Đurđica"}}).split("\n")[0] == "**Zadnja ponuda — Đurđica (konto ?)**"


def test_pdf_sha_note_order():
    out = _say({"pdf": "/tmp/p.pdf", "sha256": "abc123"}, note="napomena ✓")
    assert out.split("\n")[-3:] == ["PDF: /tmp/p.pdf", "SHA256: abc123", "napomena ✓"]
    out2 = _say({"sha256": "abc"})
    assert out2.endswith("SHA256: abc") and "PDF:" not in out2
    out3 = _say({"pdf": "p"})
    assert out3.endswith("PDF: p") and "SHA256" not in out3
    assert "PDF:" not in _say({"pdf": ""})


def test_no_mutation_of_record():
    rec = {"items": [{"code": "a", "naziv": "n", "qty": 1, "vpc": 5}], "kupac": {"naziv": "K"}}
    before = copy.deepcopy(rec)
    _say(rec)
    assert rec == before


def test_wrapper_delegates_default_note(monkeypatch):
    assert m.ponuda_last_say is g._ponuda_last_say_core
    seen = []

    def fake(harness, rec, note=""):
        seen.append((harness, rec, note))
        return "R"
    monkeypatch.setattr(g, "_ponuda_last_say_core", fake)
    rec = {"num": "1"}
    assert g._ponuda_last_say(rec) == "R"
    assert g._ponuda_last_say(rec, note="n") == "R"
    assert g._ponuda_last_say(rec, "pos") == "R"
    assert seen == [(g, rec, ""), (g, rec, "n"), (g, rec, "pos")]


def test_wrapper_live_harness_smoke():
    out = g._ponuda_last_say({"num": "9", "kupac": {"naziv": "K", "konto": "1"}}, note="N")
    assert out.startswith("**Zadnja ponuda 9 — K (konto 1)**") and out.endswith("\nN")
