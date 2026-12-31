"""Offline characterization tests for gama_try_fast_ponuda_compare.try_fast_ponuda_compare and the harness wrapper."""
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_ponuda_compare import try_fast_ponuda_compare  # noqa: E402

NO_QUOTES_SAY = ("I don't have two saved quotes to compare (history is being populated from now on; "
                 "older quotes are not in it). Nothing was changed.")


def rec(num, items=(), naziv="ACME", konto="2001", net=100, pdv=17, gross=117, **kw):
    d = {"num": num, "items": list(items), "kupac": {"naziv": naziv, "konto": konto},
         "net": net, "pdv": pdv, "gross": gross}
    d.update(kw)
    return d


def it(code, qty=1, vpc=10.0, naziv="Item"):
    return {"code": code, "qty": qty, "vpc": vpc, "naziv": naziv}


def make_h(db=None, recent=None, business=True, req=True, **over):
    logs = []
    db = db or {}
    recent = recent or []
    calls = {"find": [], "recent": []}

    def find(tk):
        calls["find"].append(tk)
        return db.get(re.sub(r"\s+", "", tk))

    def rc(n):
        calls["recent"].append(n)
        return list(recent)

    h = types.SimpleNamespace(
        _business_signal=lambda t: business,
        _f2=lambda v: "%.2f" % v,
        _folda=lambda s: s,
        _ponuda_compare_req=lambda t: req,
        _ponuda_hist_find_token=find,
        _ponuda_hist_key=lambda r: r.get("num"),
        _ponuda_hist_recent=rc,
        _re=re,
        log=lambda m, lv="info": logs.append((m, lv)),
    )
    for k, v in over.items():
        setattr(h, k, v)
    h.logs, h.calls = logs, calls
    return h


def test_business_gate_none():
    h = make_h(business=False)
    assert try_fast_ponuda_compare(h, "uporedi ponude 123 456") is None
    assert h.calls["find"] == []


def test_compare_gate_none():
    h = make_h(req=False)
    assert try_fast_ponuda_compare(h, "x 123") is None
    assert h.calls["find"] == [] and h.calls["recent"] == []


def test_two_found_tokens_full_output():
    a = rec("123/2024", [it("A1", 2, 10), it("B1", 1, 5), it("ONLY", 3, 1, "Za")], net=100, pdv=17, gross=117)
    b = rec("456/2024", [it("a1", 5, 12.5), it("B1", 1, 5), it("NEW", 4, 2, "Nova")], naziv="OTHER", konto="3001",
            net=90, pdv=15.3, gross=105.3)
    h = make_h(db={"123/2024": a, "456/2024": b})
    r = try_fast_ponuda_compare(h, "Uporedi 123 / 2024 i 456/2024")
    assert h.calls["find"] == ["123 / 2024", "456/2024"]
    assert r["ok"] and r["steps"] == 1 and r["fastpath"] == "ponuda_compare" and r["read_only"]
    assert r["ponude"] == ["123/2024", "456/2024"]
    assert r["trajectory"] == [{"tool": "ponuda_compare", "args": {"a": "123/2024", "b": "456/2024"}, "ok": True}]
    s = r["say"]
    assert s.startswith("**Poredjenje ponuda: 123/2024 vs 456/2024**")
    assert "- Kupac: ACME (konto 2001) vs OTHER (konto 3001)" in s
    assert "- Samo u 123/2024: ONLY (Za x3)" in s
    assert "- Samo u 456/2024: NEW (Nova x4)" in s
    assert "- A1 kolicina: 2 -> 5" in s
    assert "- A1 cijena: 10.00 -> 12.50" in s
    assert "B1" not in s
    assert "- Ukupno bez PDV: 100.00 vs 90.00 (razlika -10.00)" in s
    assert "- Ukupno PDV: 17.00 vs 15.30 (razlika -1.70)" in s
    assert "- Ukupno sa PDV: 117.00 vs 105.30 (razlika -11.70)" in s
    assert h.calls["recent"] == []


def test_identical_quotes_no_difference_and_same_customer():
    a = rec("1", [it("A", 1, 10)])
    b = rec("2", [it("A", 1, 10.003)])
    h = make_h(db={"111": a, "222": b})
    r = try_fast_ponuda_compare(h, "111 222")
    assert "- Kupac: isti - ACME (konto 2001)" in r["say"]
    assert "- Stavke i kolicine: bez razlike" in r["say"]
    assert "(razlika 0.00)" in r["say"]


def test_positive_difference_no_minus():
    a = rec("1", net=10)
    b = rec("2", net=25)
    r = try_fast_ponuda_compare(make_h(db={"111": a, "222": b}), "111 222")
    assert "- Ukupno bez PDV: 10.00 vs 25.00 (razlika 15.00)" in r["say"]


def test_key_dedup_same_record_twice_uses_recent_fallback():
    a = rec("1", [it("A")])
    other = rec("2", [it("B")])
    third = rec("3", [it("C")])
    h = make_h(db={"111": a, "112": a}, recent=[other, third])
    r = try_fast_ponuda_compare(h, "111 112")
    assert h.calls["find"] == ["111", "112"]
    assert h.calls["recent"] == [10]
    assert r["ponude"] == ["1", "3"]  # last of the rest


def test_one_found_recent_excludes_found_key():
    a = rec("1")
    r2 = rec("2")
    h = make_h(db={"111": a}, recent=[a, r2])
    r = try_fast_ponuda_compare(h, "uporedi 111")
    assert r["ponude"] == ["1", "2"]


def test_one_found_rest_empty_falls_to_last2():
    a = rec("1")
    b = rec("2")
    h = make_h(db={"111": a}, recent=[a])
    r = try_fast_ponuda_compare(h, "111")
    assert h.calls["recent"] == [10, 2]
    assert r["say"] == NO_QUOTES_SAY
    h2 = make_h(db={"111": a}, recent=[a])
    h2._ponuda_hist_recent = lambda n: [a] if n == 10 else [a, b]
    r2 = try_fast_ponuda_compare(h2, "111")
    assert r2["ponude"] == ["1", "2"]


def test_no_tokens_uses_last_two():
    a, b = rec("1"), rec("2")
    h = make_h(recent=[a, b])
    r = try_fast_ponuda_compare(h, "uporedi zadnje dvije")
    assert h.calls["find"] == [] and h.calls["recent"] == [2]
    assert r["ponude"] == ["1", "2"]


def test_unknown_tokens_not_found_then_last_two():
    h = make_h(db={}, recent=[rec("1"), rec("2")])
    r = try_fast_ponuda_compare(h, "999 888")
    assert h.calls["find"] == ["999", "888"]
    assert r["ponude"] == ["1", "2"]


def test_not_enough_history_message():
    h = make_h(recent=[rec("1")])
    r = try_fast_ponuda_compare(h, "uporedi")
    assert r == {"ok": True, "steps": 0, "fastpath": "ponuda_compare", "read_only": True,
                 "say": NO_QUOTES_SAY, "trajectory": []}


def test_two_digit_numbers_not_tokens_and_text_none():
    h = make_h(recent=[])
    r = try_fast_ponuda_compare(h, None)
    assert h.calls["find"] == []
    assert r["steps"] == 0
    try_fast_ponuda_compare(h, "12 99")
    assert h.calls["find"] == []


def test_name_fallback_pdf_and_dash():
    a = {"pdf": "x.pdf", "items": []}
    b = {"items": []}
    h = make_h(recent=[a, b], _ponuda_hist_key=lambda r: id(r))
    r = try_fast_ponuda_compare(h, "uporedi")
    assert r["ponude"] == ["x.pdf", "-"]
    assert "- Kupac: isti - - (konto -)" in r["say"]


def test_item_parsing_robustness():
    a = rec("1", [{"code": "", "qty": 5}, {"code": "x", "qty": "bad", "vpc": "bad"},
                  {"code": "y", "qty": "3", "vpc": "2"}])
    b = rec("2", [{"code": "X", "qty": 0, "vpc": 0}, {"code": "Y", "qty": 3, "vpc": 2.0}])
    r = try_fast_ponuda_compare(make_h(recent=[a, b]), "q")
    assert "bez razlike" in r["say"]
    a2 = rec("1")
    a2["items"] = None
    r2 = try_fast_ponuda_compare(make_h(recent=[a2, b]), "q")
    assert "- Samo u 2: X (" in r2["say"]


def test_totals_missing_none_and_bad():
    a = rec("1", net=None, pdv="bad", gross=5)
    b = rec("2", net=3, pdv=1, gross=7)
    r = try_fast_ponuda_compare(make_h(recent=[a, b]), "q")
    assert "- Ukupno bez PDV: 0.00 vs 3.00 (razlika 3.00)" in r["say"]
    assert "Ukupno PDV" not in r["say"]
    assert "- Ukupno sa PDV: 5.00 vs 7.00 (razlika 2.00)" in r["say"]


def test_error_logs_warn_and_returns_none():
    def boom(t):
        raise RuntimeError("kaboom")
    h = make_h(_ponuda_compare_req=boom)
    assert try_fast_ponuda_compare(h, "x") is None
    assert h.logs and h.logs[0][1] == "warn" and "PONUDA_COMPARE_V1 greska: kaboom" in h.logs[0][0]


def test_error_message_truncated():
    def boom(n):
        raise ValueError("x" * 300)
    h = make_h(_ponuda_hist_recent=boom)
    assert try_fast_ponuda_compare(h, "q") is None
    assert len(h.logs[0][0]) < 200


def test_business_signal_exception_propagates():
    def boom(t):
        raise RuntimeError("biz")
    h = make_h(_business_signal=boom)
    try:
        try_fast_ponuda_compare(h, "x")
        assert False
    except RuntimeError:
        pass


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_ponuda_compare import try_fast_ponuda_compare as try_fast_ponuda_compare_core" in src
    assert ("def try_fast_ponuda_compare(text):\n"
            "    return try_fast_ponuda_compare_core(sys.modules[__name__], text)") in src


def test_wrapper_forwarding_behaviour():
    mod = types.ModuleType("fake_harness_pc")
    h = make_h(recent=[rec("1"), rec("2")])
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_ponuda_compare_core = try_fast_ponuda_compare
    exec("def try_fast_ponuda_compare(text):\n    return try_fast_ponuda_compare_core(sys.modules[__name__], text)\n",
         mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        assert mod.try_fast_ponuda_compare("q")["ponude"] == ["1", "2"]
        mod._business_signal = lambda t: False
        assert mod.try_fast_ponuda_compare("q") is None
    finally:
        sys.modules.pop(mod.__name__, None)
