"""Offline characterization tests for gama_try_fast_freeapi and the harness wrapper."""
import json as _json
import re as _re
import sys
import types

import pytest

import gama_try_fast_freeapi as m


def _fmt(v, n=2):
    return ("%." + str(n) + "f") % float(v)


class Env:
    def __init__(self, responses=None, off=False, raises=None):
        self.calls = []
        self.logs = []
        self.responses = responses or {}
        self.off = off
        self.raises = raises

    def ns(self):
        def free_api(name, params):
            self.calls.append((name, params))
            if self.raises is not None:
                raise self.raises
            r = self.responses.get(name, {"ok": False})
            if isinstance(r, list):
                return r.pop(0)
            return r

        return types.SimpleNamespace(
            _fastpath_off=lambda: self.off,
            _fmt_bs_num=_fmt,
            _folda=lambda s: s,
            _re=_re,
            free_api=free_api,
            json=_json,
            log=self.logs.append,
        )

    def run(self, text):
        return m.try_fast_freeapi(self.ns(), text)


def test_off_returns_none_without_calls():
    e = Env(off=True)
    assert e.run("kurs EUR USD") is None
    assert e.calls == []


def test_empty_and_none_and_nonmatching():
    for t in (None, "", "   ", "dobar dan kako si"):
        e = Env()
        assert e.run(t) is None
        assert e.calls == []
        assert e.logs == []


def test_fx_frankfurter_success():
    e = Env({"frankfurter": {"ok": True, "data": [{"rate": 2.0, "date": "2024-01-02"}]}})
    r = e.run("kurs 10 EUR USD")
    assert r == {"ok": True, "say": "10.00 EUR = 20.0000 USD (kurs 2.0000, 2024-01-02)",
                 "engine": "freeapi", "fastpath": "kurs", "via": "frankfurter"}
    assert e.calls == [("frankfurter", {"base": "EUR", "quotes": "USD"})]


def test_fx_default_quote_bam_and_comma_amount():
    e = Env({"frankfurter": {"ok": True, "data": [{"rate": "2", "date": "d"}]}})
    r = e.run("konvertuj 5,5 EUR")
    assert e.calls[0] == ("frankfurter", {"base": "EUR", "quotes": "BAM"})
    assert r["say"].startswith("5.50 EUR = 11.0000 BAM")


def test_fx_fallback_erapi():
    e = Env({"frankfurter": {"ok": False},
             "erapi": {"ok": True, "data": {"rates": {"BAM": 1.95}}}})
    r = e.run("kurs EUR")
    assert r == {"ok": True, "say": "1.00 EUR = 1.9500 BAM", "engine": "freeapi", "via": "erapi"}
    assert [c[0] for c in e.calls] == ["frankfurter", "erapi"]


def test_fx_both_fail_falls_through_to_none():
    e = Env()
    assert e.run("kurs EUR USD") is None
    assert [c[0] for c in e.calls] == ["frankfurter", "erapi"]


def test_fx_db_context_skipped():
    e = Env()
    assert e.run("kurs za fakturu 100 EUR") is None
    assert e.calls == []


def test_fx_lowercase_currency_names_fallback():
    e = Env({"frankfurter": {"ok": True, "data": [{"rate": 1.0, "date": "x"}]}})
    e.run("kurs eur")
    assert e.calls[0][1]["base"] == "EUR"


def test_weather_success():
    e = Env({"nominatim": {"ok": True, "data": [{"lat": "1", "lon": "2"}]},
             "open_meteo": {"ok": True, "data": {"current_weather": {"temperature": 12, "windspeed": 5}}}})
    r = e.run("vrijeme Mostar")
    assert r == {"ok": True, "say": "Mostar: 12°C, vjetar 5 km/h", "engine": "freeapi", "via": "open-meteo"}
    assert e.calls == [("nominatim", {"q": "Mostar", "n": 1}), ("open_meteo", {"lat": "1", "lon": "2"})]


def test_weather_no_city_none():
    e = Env()
    assert e.run("vrijeme") is None
    assert e.calls == []


def test_weather_geocode_fail_none():
    e = Env({"nominatim": {"ok": False}})
    assert e.run("vrijeme u Mostar") is None
    assert [c[0] for c in e.calls] == ["nominatim"]


def test_weather_no_current_weather_none():
    e = Env({"nominatim": {"ok": True, "data": [{"lat": 1, "lon": 2}]},
             "open_meteo": {"ok": True, "data": {}}})
    assert e.run("vrijeme u Mostar") is None


def test_metali_full_format():
    data = {"price": {"kilogram": 9.5, "troy_ounce": 295.1}, "base": "EUR",
            "timestamp": "2024-05-06T10:00:00Z", "sources": 3}
    e = Env({"croncopia": {"ok": True, "data": data}})
    r = e.run("cijena bakra")
    assert r == {"ok": True,
                 "say": "Bakar: 9.50 EUR/kg (295.10 EUR/oz) — datum 2024-05-06, izvor croncopia.com (3 izvora)",
                 "engine": "freeapi", "fastpath": "metali", "via": "croncopia"}
    assert e.calls == [("croncopia", {"series": "copper"})]


def test_metali_minimal_kg_only_default_usd():
    e = Env({"croncopia": {"ok": True, "data": {"price": {"kilogram": 1}}}})
    r = e.run("cijena zlata")
    assert r["say"] == "Zlato: 1.00 USD/kg, izvor croncopia.com"
    assert e.calls[0][1] == {"series": "gold"}


def test_metali_no_kg_json_dump_truncated():
    d = {"base": "USD", "x": "y" * 400}
    e = Env({"croncopia": {"ok": True, "data": d}})
    r = e.run("cijena srebra")
    assert r["say"].startswith("Srebro (USD): {")
    assert len(r["say"]) == len("Srebro (USD): ") + 300
    assert r["fastpath"] == "metali"


def test_metali_needs_price_keyword_and_ok():
    e = Env()
    assert e.run("bakar je lijep") is None
    assert e.calls == []
    assert e.run("cijena bakra") is None  # api not ok
    assert e.calls == [("croncopia", {"series": "copper"})]


def test_radio_success_and_url_fallback():
    arr = [{"name": "A", "url_resolved": "http://a"}, {"name": "B", "url": "http://b"}]
    e = Env({"radio_browser": {"ok": True, "data": arr}})
    r = e.run("pusti radio jazz")
    assert r["say"] == 'Radio "jazz":\n- A — http://a\n- B — http://b'
    assert r["via"] == "radio-browser"
    assert e.calls == [("radio_browser", {"q": "jazz", "n": 5})]


def test_radio_default_query_rock_and_limit_5():
    arr = [{"name": str(i), "url": "u"} for i in range(8)]
    e = Env({"radio_browser": {"ok": True, "data": arr}})
    r = e.run("radio stanica")
    assert e.calls[0][1]["q"] == "rock"
    assert r["say"].count("\n- ") == 5


def test_radio_empty_none():
    e = Env({"radio_browser": {"ok": True, "data": []}})
    assert e.run("radio stanica jazz") is None


def test_knjige_success():
    docs = [{"title": "T1", "first_publish_year": 1999}, {"title": "T2", "first_publish_year": None}]
    e = Env({"openlibrary": {"ok": True, "data": {"docs": docs}}})
    r = e.run("nadji knjiga: Dune")
    assert r["say"] == 'Knjige za "Dune":\n- T1 (1999)\n- T2 (None)'
    assert r["via"] == "openlibrary"
    assert e.calls == [("openlibrary", {"q": "Dune", "n": 5})]


def test_knjige_fail_none():
    e = Env({"openlibrary": {"ok": False}})
    assert e.run("nadji knjiga Dune") is None


def test_olx_success_and_default_query():
    items = [{"title": "Auto", "price": 100}]
    e = Env({"olx": {"ok": True, "data": {"data": items}}})
    r = e.run("olx golf")
    assert r["say"] == 'OLX "golf":\n- Auto — 100 KM'
    assert r["via"] == "olx"
    e2 = Env({"olx": {"ok": True, "data": {"data": items}}})
    e2.run("olx")
    assert e2.calls[0][1] == {"q": "graco"}


def test_olx_non_list_none():
    e = Env({"olx": {"ok": True, "data": {"data": "x"}}})
    assert e.run("olx golf") is None


def test_film_success():
    res = [{"title": "Alien", "release_date": "1979-05-25"}, {"title": "NoDate", "release_date": None}]
    e = Env({"tmdb": {"ok": True, "data": {"results": res}}})
    r = e.run("nadji film: Alien")
    assert r["say"] == 'Filmovi za "Alien":\n- Alien (1979)\n- NoDate ()'
    assert r["via"] == "tmdb"
    assert e.calls == [("tmdb", {"q": "Alien"})]


def test_film_empty_results_none():
    e = Env({"tmdb": {"ok": True, "data": {"results": []}}})
    assert e.run("nadji film Alien") is None


def test_exception_logged_returns_none():
    e = Env(raises=RuntimeError("boom"))
    assert e.run("kurs EUR USD") is None
    assert e.logs == ["try_fast_freeapi greska: boom"]


def test_exception_log_truncated_120():
    e = Env(raises=RuntimeError("x" * 500))
    assert e.run("olx golf") is None
    assert e.logs == ["try_fast_freeapi greska: " + "x" * 120]


def test_bad_rate_value_logged():
    e = Env({"frankfurter": {"ok": True, "data": [{"rate": "abc", "date": "d"}]}})
    assert e.run("kurs EUR USD") is None
    assert len(e.logs) == 1 and e.logs[0].startswith("try_fast_freeapi greska:")


def test_missing_dep_raises_attribute_error():
    ns = Env().ns()
    del ns.free_api
    try:
        m.try_fast_freeapi(ns, "kurs EUR")
    except AttributeError:
        return
    raise AssertionError("expected AttributeError")


def test_harness_wrapper_delegates(monkeypatch):
    import gama_harness as g
    if getattr(g.try_fast_freeapi, "__name__", "") != "try_fast_freeapi":
        pytest.skip("external profile overrides try_fast_freeapi")
    seen = {}

    def fake(h, text):
        seen["a"] = (h, text)
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "try_fast_freeapi_core", fake)
    assert g.try_fast_freeapi("hello") == {"ok": True, "sentinel": 1}
    assert seen["a"] == (sys.modules[g.__name__], "hello")


def test_harness_wrapper_live_off(monkeypatch):
    import gama_harness as g
    monkeypatch.setattr(g, "_fastpath_off", lambda: True)
    assert g.try_fast_freeapi("kurs EUR USD") is None
