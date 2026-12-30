"""Offline characterization tests for gama_contract and the gama_harness contract wrappers."""
import json
import os
import sys
import types

import pytest

import gama_contract as gc
import gama_harness as g

_EMPTY = {"limits": [], "required": [], "deliverables": []}


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    monkeypatch.setattr(g, "_CONTRACT_CACHE", {})
    monkeypatch.setattr(g, "_CONTRACT_LAST", {"c": None, "ts": 0.0})


# ---------------------------------------------------------------- (1) _num_parse
@pytest.mark.parametrize("x,exp", [
    (5, 5.0), (2.5, 2.5), (-3, -3.0),
    ("12.600,44", 12600.44), ("1,234.5", 1234.5), ("12.600", 12600.0),
    ("8.5", 8.5), ("-8.5", -8.5), ("-12.600,44", -12600.44), ("12,600", 12600.0),
    ("3,5", 3.5), ("1.234.567", 1234567.0), (" 1 000 ", 1000.0), ("+7", 7.0),
    ("", None), ("   ", None), ("abc", None), (None, None), ("1.2.x", None),
])
def test_num_parse_values(x, exp):
    r = g._num_parse(x)
    if exp is None:
        assert r is None
    else:
        assert r == pytest.approx(exp)


def test_num_parse_bool_not_numeric():
    assert g._num_parse(True) is None
    assert g._num_parse(False) is None


# ---------------------------------------------------------------- (2) _contract_compile
def test_compile_limits_with_units():
    c = g._contract_compile("Budzet najvise 100 EUR i tezina max 50 kg")
    assert {"max": 100.0, "unit": "EUR"} in c["limits"]
    assert {"max": 50.0, "unit": "kg"} in c["limits"]
    assert c["required"] == [] and c["deliverables"] == []


def test_compile_limit_skips():
    assert g._contract_compile("najvise 20 posto")["limits"] == []
    assert g._contract_compile("najvise 20 %")["limits"] == []
    assert g._contract_compile("<= 10 kg")["limits"] == []
    assert g._contract_compile("max 100")["limits"] == []


def test_compile_required_quoted_literal():
    c = g._contract_compile('Dokument mora sadrzavati "Ugovor o radu"')
    assert c["required"] == ["Ugovor o radu"]


def test_compile_column_ids_backticks():
    c = g._contract_compile("Izlaz: mora sadrzavati tacno dvije kolone: `node` i `dist`")
    assert "node" in c["required"] and "dist" in c["required"]


def test_compile_feature_skip():
    assert g._contract_compile("Aplikacija mora imati zvuk")["required"] == []


def test_compile_abs_deliverable_needs_action_and_root():
    c = g._contract_compile("Napisi rezultat u /tmp/out/result.json")
    assert "/tmp/out/result.json" in c["deliverables"]
    assert g._contract_compile("Pre-fetched JSON: /tmp/x/data.json")["deliverables"] == []
    # no output action -> bare absolute path is not a deliverable (TASK.md context example)
    assert g._contract_compile("TASK.md example: rezultat je /results.json")["deliverables"] == []
    # action words trigger the generic deliverable scanner even for non-writable roots
    assert g._contract_compile("Napisi rezultat u /results.json")["deliverables"] == ["/results.json"]
    assert g._contract_compile("Napisi rezultat u /etc/zzz/results.json")["deliverables"] == ["/etc/zzz/results.json"]


def test_compile_field_label_deliverable():
    c = g._contract_compile("output: /tmp/o/a.csv")
    assert "/tmp/o/a.csv" in c["deliverables"]


def test_compile_url_path_skipped():
    # absolute-path detector skips URLs when there is no output action
    c = g._contract_compile("Izvor: https://gamai.io/tmp/x.json")
    assert c["deliverables"] == []
    # with an action word the generic relative scanner still captures the URL path token
    c2 = g._contract_compile("Napisi nesto na https://gamai.io/tmp/x.json")
    assert c2["deliverables"] == ["//gamai.io/tmp/x.json"]


def test_compile_relative_deliverables(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "_sid_last_dir_get", lambda: str(tmp_path))
    monkeypatch.setattr(g, "_cwd_effective", lambda: "/nonexistent-cwd")
    c = g._contract_compile("Napravi izvjestaj.md sa sazetkom")
    assert os.path.join(str(tmp_path), "izvjestaj.md") in c["deliverables"]
    c = g._contract_compile("Sacuvaj u fajl out.csv")
    assert os.path.join(str(tmp_path), "out.csv") in c["deliverables"]


def test_compile_relative_falls_back_to_cwd(monkeypatch):
    monkeypatch.setattr(g, "_sid_last_dir_get", lambda: "")
    monkeypatch.setattr(g, "_cwd_effective", lambda: "/some/cwd")
    c = g._contract_compile("Kreiraj izvjestaj.md")
    assert c["deliverables"] == ["/some/cwd/izvjestaj.md"]


def test_compile_workdir_scope(monkeypatch):
    monkeypatch.setattr(g, "_sid_last_dir_get", lambda: "/tmp/w")
    monkeypatch.setattr(g, "_cwd_effective", lambda: "/tmp/w")
    t = ("Radi iskljucivo u direktoriju `/tmp/w/work`. Napisi rezultat u /tmp/w/work/a.json "
         "\nNapisi rezultat u /tmp/other/b.json")
    c = g._contract_compile(t)
    assert c["deliverables"] == ["/tmp/w/work/a.json"]


def test_compile_dedupe_and_caps(monkeypatch):
    monkeypatch.setattr(g, "_sid_last_dir_get", lambda: "/tmp/b")
    monkeypatch.setattr(g, "_cwd_effective", lambda: "/tmp/b")
    lim = " ".join("max %d kg" % i for i in range(1, 11))
    assert len(g._contract_compile(lim)["limits"]) == 6
    dup = g._contract_compile("max 5 kg max 5.0 kg MAX 5 KG")
    assert dup["limits"] == [{"max": 5.0, "unit": "kg"}]
    req = " ".join('mora sadrzavati "Req%02d". ' % i for i in range(12))
    assert len(g._contract_compile(req)["required"]) == 8
    dl = " ".join("napravi f%d.txt." % i for i in range(12))
    assert len(g._contract_compile(dl)["deliverables"]) == 8


def test_compile_malformed_returns_empty_shape():
    for t in (None, "", 123, "nista ovdje"):
        assert g._contract_compile(t) == _EMPTY


def test_compile_exception_returns_empty_shape(monkeypatch):
    class _Boom:
        def finditer(self, t):
            raise RuntimeError("x")
    monkeypatch.setattr(g, "_CONTRACT_RE_LIMIT", _Boom())
    assert g._contract_compile("max 5 kg") == _EMPTY


# ---------------------------------------------------------------- (3) get/set
def test_get_set_per_sid_and_last(monkeypatch):
    assert g._contract_get("s1") == {}
    c1 = {"limits": [{"max": 1.0, "unit": "kg"}], "required": [], "deliverables": []}
    monkeypatch.setattr(g.time, "time", lambda: 123.5)
    g._contract_set("s1", c1)
    assert g._contract_get("s1") is c1
    assert g._contract_get("s2") == {}
    assert g._CONTRACT_LAST == {"c": c1, "ts": 123.5}
    g._contract_set(None, {"x": 1})
    assert g._CONTRACT_CACHE[""] == {"x": 1}
    assert g._contract_get(None) == {"x": 1}


def test_get_empty_contract_returns_empty():
    g._CONTRACT_CACHE["s"] = {}
    assert g._contract_get("s") == {}


def test_set_eviction_over_500():
    for i in range(501):
        g._contract_set("sid%d" % i, {"i": i})
    assert len(g._CONTRACT_CACHE) == 500
    assert "sid0" not in g._CONTRACT_CACHE
    assert "sid500" in g._CONTRACT_CACHE
    g._contract_set("sid501", {"i": 501})
    assert len(g._CONTRACT_CACHE) == 500
    assert "sid1" not in g._CONTRACT_CACHE


# ---------------------------------------------------------------- (4) compile_and_set
def test_compile_and_set_stores_and_logs(monkeypatch):
    logs = []
    monkeypatch.setattr(g, "log", lambda m, *a, **k: logs.append(m))
    c = g._contract_compile_and_set("max 5 kg", "sA")
    assert c["limits"] == [{"max": 5.0, "unit": "kg"}]
    assert g._contract_get("sA") == c
    assert any("CONTRACT_V1: limits=1 required=0" in m for m in logs)


def test_compile_and_set_no_log_when_empty(monkeypatch):
    logs = []
    monkeypatch.setattr(g, "log", lambda m, *a, **k: logs.append(m))
    c = g._contract_compile_and_set("zdravo", "sB")
    assert c == _EMPTY and logs == []


@pytest.mark.parametrize("kw", ["NASTAVI", "nastavak", "CONTINUATION", "Continue"])
def test_compile_and_set_continuation_reuses(kw):
    old = {"limits": [{"max": 9.0, "unit": "kg"}], "required": [], "deliverables": []}
    g._contract_set("sC", old)
    r = g._contract_compile_and_set("%s sa radom" % kw, "sC")
    assert r is old
    assert g._contract_get("sC") is old


def test_compile_and_set_continuation_with_new_limits_overwrites():
    old = {"limits": [{"max": 9.0, "unit": "kg"}], "required": [], "deliverables": []}
    g._contract_set("sD", old)
    r = g._contract_compile_and_set("NASTAVI max 3 kg", "sD")
    assert r["limits"] == [{"max": 3.0, "unit": "kg"}]
    assert g._contract_get("sD") == r


def test_compile_and_set_continuation_no_old_returns_new_empty():
    assert g._contract_compile_and_set("NASTAVI", "sE") == _EMPTY


def test_compile_and_set_exception_returns_empty(monkeypatch):
    def _boom(t):
        raise RuntimeError("x")
    monkeypatch.setattr(g, "_contract_compile", _boom)
    assert g._contract_compile_and_set("max 5 kg", "sF") == {}


# ---------------------------------------------------------------- (5) _file_numbers
def test_file_numbers_txt(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("iznos 12.600,44 i 8.5 i -3 ok")
    v = g._file_numbers(str(p))
    assert any(abs(x - 12600.44) < 1e-6 for x in v)
    assert any(abs(x - 8.5) < 1e-9 for x in v)


def test_file_numbers_csv_tsv_json(tmp_path):
    c = tmp_path / "a.csv"
    c.write_text('name,val\nx,1.5\ny,"1,234.5"\nz,abc\n')
    assert g._file_numbers(str(c)) == pytest.approx([1.5, 1234.5])
    t = tmp_path / "a.tsv"
    t.write_text("a\t2\nb\t3\n")
    assert g._file_numbers(str(t)) == [2.0, 3.0]
    j = tmp_path / "a.json"
    j.write_text(json.dumps({"a": 1, "b": [2.5, {"c": 3}], "d": True, "e": "9"}))
    assert sorted(g._file_numbers(str(j))) == [1.0, 2.5, 3.0]


def test_file_numbers_missing_or_bad(tmp_path):
    assert g._file_numbers(str(tmp_path / "nope.txt")) == []
    b = tmp_path / "bad.json"
    b.write_text("{not json")
    assert g._file_numbers(str(b)) == []


# ---------------------------------------------------------------- (6) _file_text
def test_file_text_txt_and_missing(tmp_path):
    p = tmp_path / "t.txt"
    p.write_text("zdravo svijete")
    assert g._file_text(str(p)) == "zdravo svijete"
    assert g._file_text(str(tmp_path / "nope.txt")) == ""


def test_file_text_pdf_mocked(monkeypatch, tmp_path):
    calls = []

    def _run(cmd, **kw):
        calls.append(cmd)
        return types.SimpleNamespace(stdout="PDF TEXT")
    monkeypatch.setattr(g.subprocess, "run", _run)
    assert g._file_text(str(tmp_path / "x.pdf")) == "PDF TEXT"
    assert calls[0][0] == "pdftotext" and calls[0][-1] == "-"


def test_file_text_pdf_failure(monkeypatch, tmp_path):
    def _run(cmd, **kw):
        raise FileNotFoundError("pdftotext")
    monkeypatch.setattr(g.subprocess, "run", _run)
    assert g._file_text(str(tmp_path / "x.pdf")) == ""


# ---------------------------------------------------------------- (7) _contract_check_files
def _lim(mx, unit="EUR"):
    return {"max": mx, "unit": unit}


def test_check_no_deliverables_skips_limits(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("5000")
    c = {"limits": [_lim(100)], "required": [], "deliverables": []}
    assert g._contract_check_files([str(p)], c) == []


def test_check_percent_limit_skipped(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("5000")
    c = {"limits": [_lim(10, "%")], "required": [], "deliverables": ["/x/a.txt"]}
    assert g._contract_check_files([str(p)], c) == []


def test_check_limit_violation_shape(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("a 50 b 300 c 200")
    c = {"limits": [_lim(100)], "required": [], "deliverables": ["/x/a.txt"]}
    v = g._contract_check_files([str(p)], c)
    assert v == [{"kind": "limit", "where": "a.txt", "expected": "<= 100.00 EUR",
                  "actual": "300.00",
                  "hint": "vrijednost prelazi dozvoljeni maksimum; smanji je ili objasni odstupanje"}]


def test_check_within_limit_and_tolerance(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("100 50")
    c = {"limits": [_lim(100)], "required": [], "deliverables": ["d"]}
    assert g._contract_check_files([str(p)], c) == []


def test_check_year_excluded_unless_year_unit(tmp_path):
    p = tmp_path / "a.json"
    p.write_text("[2024]")
    c = {"limits": [_lim(100)], "required": [], "deliverables": ["d"]}
    assert g._contract_check_files([str(p)], c) == []
    c2 = {"limits": [_lim(100, "godina")], "required": [], "deliverables": ["d"]}
    v = g._contract_check_files([str(p)], c2)
    assert len(v) == 1 and v[0]["actual"] == "2024.00"


def test_check_required_text(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("Ovo sadrzi KLAUZULA Alfa")
    c = {"limits": [], "required": ["klauzula alfa", "Beta"], "deliverables": []}
    v = g._contract_check_files([str(p)], c)
    assert len(v) == 1
    assert v[0]["kind"] == "required" and v[0]["expected"] == "Beta"
    assert v[0]["actual"] == "nije nadjeno" and v[0]["where"] == "a.txt"


def test_check_required_short_or_nofiles_ignored(tmp_path):
    c = {"limits": [], "required": ["ab", "Beta"], "deliverables": []}
    assert g._contract_check_files([], c) == []
    assert g._contract_check_files([str(tmp_path / "missing.txt")], c) == []


def test_check_required_function_tolerant(tmp_path):
    p = tmp_path / "s.py"
    p.write_text("def to_roman(n: int) -> str:\n    return ''\n")
    c = {"limits": [], "required": ["funkciju to_roman(n) koja vraca string"], "deliverables": []}
    assert g._contract_check_files([str(p)], c) == []
    q = tmp_path / "t.py"
    q.write_text("x = 1\n")
    v = g._contract_check_files([str(q)], c)
    assert len(v) == 1 and v[0]["kind"] == "required"


def test_check_crossfoot_mismatch_and_match(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("item,amt\na,10\nb,20\nUkupno,35\n")
    v = g._contract_check_files([str(bad)], {})
    assert v == [{"kind": "crossfoot", "where": "bad.csv", "expected": "30.00", "actual": "35.00",
                  "hint": "the 'Total' row does not match the column sum"}]
    ok = tmp_path / "ok.csv"
    ok.write_text("item,amt\na,10\nb,20\nTotal,30\n")
    assert g._contract_check_files([str(ok)], {}) == []


def test_check_missing_file_ignored(tmp_path):
    c = {"limits": [_lim(1)], "required": ["Beta"], "deliverables": ["d"]}
    assert g._contract_check_files([str(tmp_path / "nope.txt"), None, 5], c) == []


def test_check_max_8_violations(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("nista")
    c = {"limits": [], "required": ["Req%02d" % i for i in range(20)], "deliverables": []}
    assert len(g._contract_check_files([str(p)], c)) == 8


# ---------------------------------------------------------------- (8) wrappers / live seams
def test_wrappers_forward_to_core(monkeypatch):
    seen = {}

    def _mk(name, ret):
        def f(h, *a, **k):
            seen[name] = (h, a, k)
            return ret
        return f
    monkeypatch.setattr(g, "_num_parse_core", _mk("np", 7))
    monkeypatch.setattr(g, "_contract_compile_core", _mk("cc", {"a": 1}))
    monkeypatch.setattr(g, "_contract_get_core", _mk("cg", {"b": 1}))
    monkeypatch.setattr(g, "_contract_set_core", _mk("cs", None))
    monkeypatch.setattr(g, "_file_numbers_core", _mk("fn", [1.0]))
    monkeypatch.setattr(g, "_file_text_core", _mk("ft", "t"))
    monkeypatch.setattr(g, "_contract_check_files_core", _mk("ck", ["v"]))
    monkeypatch.setattr(g, "_contract_compile_and_set_core", _mk("cas", {"c": 1}))
    mod = sys.modules[g.__name__]
    assert g._num_parse("1") == 7 and seen["np"] == (mod, ("1",), {})
    assert g._contract_compile("t") == {"a": 1}
    assert g._contract_get("s") == {"b": 1}
    g._contract_set("s", {})
    assert g._file_numbers("p") == [1.0]
    assert g._file_text("p") == "t"
    assert g._contract_check_files(["f"], {}, say="zzz") == ["v"]
    assert seen["ck"][1] == (["f"], {}) and seen["ck"][2] == {"say": "zzz"}
    assert g._contract_compile_and_set("t", "s") == {"c": 1}
    for k, v in seen.items():
        assert v[0] is mod, k


def test_live_seam_num_parse_honored(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "_num_parse", lambda x: 42.0 if str(x) == "a" else None)
    p = tmp_path / "a.csv"
    p.write_text("a,b\n")
    assert g._file_numbers(str(p)) == [42.0]
    assert g._contract_compile("max a kg") == _EMPTY


def test_live_seam_contract_cache_honored(monkeypatch):
    cache = {"zz": {"limits": [1]}}
    monkeypatch.setattr(g, "_CONTRACT_CACHE", cache)
    assert g._contract_get("zz") == {"limits": [1]}
    g._contract_set("yy", {"q": 1})
    assert cache["yy"] == {"q": 1}


def test_live_seam_helpers_in_compile_and_set(monkeypatch):
    stored = []
    monkeypatch.setattr(g, "_contract_compile", lambda t: dict(_EMPTY))
    monkeypatch.setattr(g, "_contract_get", lambda sid: {"limits": [{"max": 1.0, "unit": "kg"}], "required": []})
    monkeypatch.setattr(g, "_contract_set", lambda sid, c: stored.append((sid, c)))
    r = g._contract_compile_and_set("NASTAVI", "s")
    assert r["limits"] and stored == []
    g._contract_compile_and_set("nesto", "s")
    assert stored and stored[0][0] == "s"


def test_live_seam_file_helpers_in_check(monkeypatch):
    monkeypatch.setattr(g.os.path, "isfile", lambda f: True)
    monkeypatch.setattr(g, "_file_numbers", lambda f: [500.0])
    monkeypatch.setattr(g, "_file_text", lambda f: "hello Marker")
    c = {"limits": [_lim(10)], "required": ["marker", "absent"], "deliverables": ["d"]}
    v = gc.contract_check_files(g, ["/fake/f.txt"], c)
    assert [x["kind"] for x in v] == ["limit", "required"]
    assert v[1]["expected"] == "absent"
