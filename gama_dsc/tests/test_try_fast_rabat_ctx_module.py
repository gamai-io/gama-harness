"""Offline characterization tests for gama_try_fast_rabat_ctx.try_fast_rabat_ctx and the harness wrapper."""
import re
import sys
import types
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_rabat_ctx import try_fast_rabat_ctx  # noqa: E402


def fake_num(x):
    s = str(x).strip().replace(" ", "")
    if not s or s == "None":
        return Decimal("0")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    return Decimal(s)


def make_h(rows=None, last=None, sql_exc=None, sid="S1"):
    logs, sqls, lasts = [], [], []

    def sql(q):
        sqls.append(q)
        if sql_exc:
            raise sql_exc
        return rows if rows is not None else []

    def last_get(sid_):
        lasts.append(sid_)
        return last

    h = types.SimpleNamespace(
        _cur_sid_now=lambda: sid,
        _f2=lambda x: "%.2f" % float(x),
        _folda=lambda s: s,
        _ponuda_last_get=last_get,
        _ponuda_num=fake_num,
        _ponuda_sql=sql,
        _re=re,
        log=lambda msg, *a, **k: logs.append(msg),
    )
    h.logs, h.sqls, h.lasts = logs, sqls, lasts
    return h


HIST = [{"role": "assistant", "content": "ABC123 - Kabl 5 x 10,00 = 50,00 KM"}]


def run(text, hist=HIST, **kw):
    h = make_h(rows=kw.pop("rows", [("ABC123", "Kabl", "10,00")]), **kw)
    return try_fast_rabat_ctx(h, text, hist), h


def rate_lines(say):
    return [l for l in say.split("\n") if l.startswith("- Rabat ")]


# ---------- gate ----------

@pytest.mark.parametrize("text", [
    "", None, "koliko je 10 komada", "rabat za nesto", "10 kom bez kljucne rijeci",
])
def test_gate_returns_none(text):
    h = make_h()
    assert try_fast_rabat_ctx(h, text, HIST) is None
    assert h.sqls == []


@pytest.mark.parametrize("word", ["rabat", "popust", "skonto", "Rabat", "POPUST"])
def test_gate_keywords_accepted(word):
    h = make_h(rows=[("ABC123", "Kabl", "10,00")])
    r = try_fast_rabat_ctx(h, "%s ako uzmem 10 kom" % word, HIST)
    assert r and r["ok"]


def test_gate_word_boundary():
    assert try_fast_rabat_ctx(make_h(), "rabatni 10 kom", HIST) is None


# ---------- qty ----------

@pytest.mark.parametrize("qty", ["0", "1001", "000"])
def test_qty_out_of_range(qty):
    h = make_h(rows=[("ABC123", "Kabl", "10")])
    assert try_fast_rabat_ctx(h, "rabat %s kom" % qty, HIST) is None


@pytest.mark.parametrize("unit", ["kom", "komada", "kos", "pcs"])
def test_qty_units(unit):
    r, _ = run("rabat 7 %s" % unit)
    assert "Rabat za 7 × ABC123" in r["say"]


@pytest.mark.parametrize("q", [1, 999])
def test_qty_boundaries(q):
    r, _ = run("popust %d kom" % q)
    assert "Rabat za %d × " % q in r["say"]


def test_qty_missing():
    assert try_fast_rabat_ctx(make_h(), "rabat 10%", HIST) is None


# ---------- rate ----------

def test_rate_after_keyword():
    r, _ = run("rabat 12% za 10 kom")
    assert len(rate_lines(r["say"])) == 1 and "Rabat 12.00%" in r["say"]


def test_rate_before_keyword():
    r, _ = run("ako uzmem 10 kom a 8 % rabat")
    assert "Rabat 8.00%" in r["say"]


def test_rate_bare_percent():
    r, _ = run("ako uzmem 10 kom, rabat neka bude 6% odmah")
    assert "Rabat 6.00%" in r["say"] and len(rate_lines(r["say"])) == 1


def test_rate_comma_decimal():
    r, _ = run("rabat 2,5% na 10 kom")
    assert "Rabat 2.50%" in r["say"]


def test_rate_dot_decimal():
    r, _ = run("rabat 7.5% na 10 kom")
    assert "Rabat 7.50%" in r["say"]


def test_rate_default_three_when_missing():
    r, _ = run("koliki rabat za 10 kom")
    assert [l.split()[2] for l in rate_lines(r["say"])] == ["5.00%", "10.00%", "15.00%"]


def test_rate_zero_defaults():
    r, _ = run("rabat 0% za 10 kom")
    assert len(rate_lines(r["say"])) == 3


# ---------- hist ----------

def test_hist_explicit_eq_form():
    r, _ = run("rabat 2 kom", hist=[{"content": "XY-77 ... 3 x 100,00 = 300,00 KM"}], rows=[])
    assert "Rabat za 2 × XY-77 (XY-77)" in r["say"]
    assert "100.00 KM/kom" in r["say"]


def test_hist_no_eq_form():
    r, _ = run("rabat 2 kom", hist=[{"content": "QQ55 2 x 20,00 KM"}], rows=[])
    assert "QQ55" in r["say"] and "20.00 KM/kom" in r["say"]


def test_hist_dash_form():
    r, _ = run("rabat 2 kom", hist=[{"content": "ZZ99 x 4 - 15,50 KM"}], rows=[])
    assert "ZZ99" in r["say"] and "15.50 KM/kom" in r["say"]


def test_hist_best_by_total_value():
    c = "AAA11 1 x 5,00 = 5,00 KM\nBBB22 10 x 5,00 = 50,00 KM"
    r, _ = run("rabat 2 kom", hist=[{"content": c}], rows=[])
    assert "BBB22" in r["say"]


def test_hist_latest_message_wins():
    hist = [{"content": "OLD11 1 x 9,00 = 9,00 KM"}, {"content": "NEW22 1 x 8,00 = 8,00 KM"}]
    r, _ = run("rabat 2 kom", hist=hist, rows=[])
    assert "NEW22" in r["say"]


def test_hist_only_last_10():
    hist = [{"content": "OLD11 1 x 9,00 = 9,00 KM"}] + [{"content": "nema"}] * 10
    r, h = run("rabat 2 kom", hist=hist)
    assert r is None and h.lasts == ["S1"]


def test_hist_sifra_fallback():
    r, _ = run("rabat 2 kom", hist=[{"content": "Sifra: AB-12\nCijena 1.234,50 KM"}], rows=[])
    assert "AB-12" in r["say"] and "1234.50 KM/kom" in r["say"]


def test_hist_dash_prefix_fallback():
    r, _ = run("rabat 2 kom", hist=[{"content": "- CD34 — Kabl 12,00 KM"}], rows=[])
    assert "CD34" in r["say"] and "12.00 KM/kom" in r["say"]


def test_hist_none_entries_tolerated():
    r, _ = run("rabat 2 kom", hist=[None, {"content": None}, {}], last=None)
    assert r is None


def test_last_quote_fallback_picks_max_value():
    last = {"items": [{"code": "A1", "vpc": "10", "qty": 1}, {"code": "B2", "vpc": "5", "qty": 10}]}
    r, h = run("rabat 3 kom", hist=None, last=last, rows=[])
    assert "B2" in r["say"] and "5.00 KM/kom" in r["say"]
    assert h.lasts == ["S1"]


def test_last_quote_bad_qty_value_zero():
    last = {"items": [{"code": "A1", "vpc": "10", "qty": "x"}, {"code": "B2", "vpc": "1", "qty": 2}]}
    r, _ = run("rabat 3 kom", hist=None, last=last, rows=[])
    assert "B2" in r["say"]


def test_last_quote_not_used_when_hist_explicit():
    h = make_h(rows=[])
    try_fast_rabat_ctx(h, "rabat 2 kom", HIST)
    assert h.lasts == []


def test_last_quote_empty_items_none():
    r, _ = run("rabat 3 kom", hist=None, last={"items": []})
    assert r is None


def test_last_quote_zero_price_none():
    r, _ = run("rabat 3 kom", hist=None, last={"items": [{"code": "A1", "vpc": "0"}]})
    assert r is None


def test_no_code_none_and_no_sql():
    r, h = run("rabat 3 kom", hist=[])
    assert r is None and h.sqls == []


# ---------- SQL ----------

def test_sql_success_name_and_vpc():
    r, h = run("rabat 10% 10 kom", rows=[("ABC123", "Kabl Pro", "12,00")])
    assert "Rabat za 10 × ABC123 (Kabl Pro)" in r["say"]
    assert "ne prikazujem maržu" in r["say"]
    assert len(h.sqls) == 1 and "= 'ABC123'" in h.sqls[0] and "FROM mat" in h.sqls[0]


def test_sql_no_rows_uses_code():
    r, _ = run("rabat 10% 10 kom", rows=[])
    assert "(ABC123)" in r["say"]
    assert "marža se ne može izračunati" in r["say"]


def test_sql_vpc_zero_no_margin():
    r, _ = run("rabat 10% 10 kom", rows=[("ABC123", "Kabl", "0")])
    assert "marža se ne može izračunati" in r["say"]


def test_sql_quote_escaped():
    last = {"items": [{"code": "O'N", "vpc": "10", "qty": 1}]}
    _, h = run("rabat 3 kom", hist=None, last=last, rows=[])
    assert "'O''N'" in h.sqls[0]


def test_sql_error_logged_and_none():
    h = make_h(sql_exc=RuntimeError("db down"))
    assert try_fast_rabat_ctx(h, "rabat 10% 10 kom", HIST) is None
    assert h.logs == ["try_fast_rabat_ctx greska: db down"]


def test_error_message_truncated():
    h = make_h(sql_exc=RuntimeError("e" * 400))
    try_fast_rabat_ctx(h, "rabat 10% 10 kom", HIST)
    assert h.logs[0] == "try_fast_rabat_ctx greska: " + "e" * 150


# ---------- calculations / shape ----------

def test_calc_vat_once_decimal():
    r, _ = run("rabat 10% 10 kom", rows=[])
    say = r["say"]
    assert "→ **100.00 KM**" in say
    assert "osnovica (bez PDV) **90.00 KM**, PDV 17% **15.30 KM**, sa PDV **105.30 KM**" in say
    assert "PDV je obračunat JEDNOM" in say


def test_calc_half_up_rounding():
    h = make_h(rows=[])
    r = try_fast_rabat_ctx(h, "rabat 10% 1 kom", [{"content": "ABC123 1 x 0,05 KM"}])
    assert "osnovica (bez PDV) **0.05 KM**, PDV 17% **0.01 KM**, sa PDV **0.06 KM**" in r["say"]


def test_calc_three_default_rates():
    r, _ = run("rabat za 10 kom")
    s = r["say"]
    assert "**95.00 KM**, PDV 17% **16.15 KM**, sa PDV **111.15 KM**" in s
    assert "**90.00 KM**, PDV 17% **15.30 KM**" in s
    assert "**85.00 KM**, PDV 17% **14.45 KM**, sa PDV **99.45 KM**" in s


def test_result_shape_and_lines():
    r, _ = run("rabat 10% 10 kom")
    assert set(r) == {"ok", "say", "steps", "engine", "fastpath"}
    assert (r["ok"], r["steps"], r["engine"], r["fastpath"]) == (True, 0, "math", "rabat")
    lines = r["say"].split("\n")
    assert lines[0] == "**Rabat za 10 × ABC123 (Kabl)**"
    assert lines[1].startswith("- Prodajna cijena bez PDV: 10.00 KM/kom")
    assert len(lines) == 5


def test_no_log_on_success():
    _, h = run("rabat 10% 10 kom")
    assert h.logs == []


def test_text_goes_through_folda():
    h = make_h(rows=[])
    h._folda = lambda s: s.replace("ž", "z").replace("rabatt", "rabat")
    assert try_fast_rabat_ctx(h, "RABATT 10 KOM", HIST)["ok"]


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_rabat_ctx import try_fast_rabat_ctx as try_fast_rabat_ctx_core" in src
    assert ("def try_fast_rabat_ctx(text, hist=None):\n"
            "    return try_fast_rabat_ctx_core(sys.modules[__name__], text, hist=hist)") in src


def _wrapper_mod(h, core):
    mod = types.ModuleType("fake_harness_rabat")
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_rabat_ctx_core = core
    exec("def try_fast_rabat_ctx(text, hist=None):\n"
         "    return try_fast_rabat_ctx_core(sys.modules[__name__], text, hist=hist)\n", mod.__dict__)
    sys.modules[mod.__name__] = mod
    return mod


def test_wrapper_forwarding_and_default_hist():
    h = make_h(rows=[], last={"items": [{"code": "Z1", "vpc": "4", "qty": 1}]})
    mod = _wrapper_mod(h, try_fast_rabat_ctx)
    try:
        r = mod.try_fast_rabat_ctx("rabat 10% 5 kom")  # default hist=None -> last quote
        assert r["fastpath"] == "rabat" and "Z1" in r["say"]
        r2 = mod.try_fast_rabat_ctx("rabat 10% 5 kom", HIST)
        assert "ABC123" in r2["say"]
        assert mod.try_fast_rabat_ctx("rabat 10% 5 kom", hist=HIST) == r2
    finally:
        sys.modules.pop(mod.__name__, None)


def test_wrapper_passes_module_and_keyword():
    seen = {}

    def core(harness, text, hist=None):
        seen.update(harness=harness, text=text, hist=hist)
        return "x"

    mod = _wrapper_mod(make_h(), core)
    try:
        assert mod.try_fast_rabat_ctx("t", [1]) == "x"
        assert seen == {"harness": mod, "text": "t", "hist": [1]}
        mod.try_fast_rabat_ctx("t")
        assert seen["hist"] is None
    finally:
        sys.modules.pop(mod.__name__, None)
