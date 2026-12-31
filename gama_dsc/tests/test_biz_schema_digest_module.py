"""Offline characterization tests for gama_biz_schema_digest.biz_schema_digest and harness wrapper."""
import ast
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gama_biz_schema_digest as mod  # noqa: E402

COLS = [("customers", "konto"), ("customers", "naziv"), ("kalk", "brkalk"), ("stavke", "dug"),
        ("stavke", "potr"), ("total", "x"), ("fakzaplac", "y"), ("mat", "sifmat"), ("bilstan", "z")]


class Clock:
    def __init__(self, t=10000.0):
        self.t = t

    def time(self):
        return self.t


def make(sql, cache=None, clock=None):
    calls = []

    def _sql(q, db):
        calls.append((q, db))
        return sql(q, db, len(calls))

    h = types.SimpleNamespace(_BIZ_SCHEMA_CACHE={} if cache is None else cache,
                              _local_sql=_sql, time=clock or Clock())
    return h, calls


def good_sql(q, db, n):
    if "INFORMATION_SCHEMA" in q:
        return {"ok": True, "rows": [list(c) for c in COLS]}
    return {"ok": True, "rows": [["kalk", 5], ["stavke", 7], ["total", 0], ["fakzaplac", 0],
                                 ["customers", 1085], ["mat", 3]]}


def test_miss_success_shape_and_cache_write():
    clock = Clock(5000.0)
    h, calls = make(good_sql, clock=clock)
    txt = mod.biz_schema_digest(h)
    assert isinstance(txt, str)
    assert txt.startswith("SEMA BAZE appdb (provjereno upitom, zivi podaci):\n")
    assert "- `customers` [1085 redova] kupci (konto, naziv); 1 red = 1 kupac | kol: konto, naziv" in txt
    assert "- `kalk` [5 redova]" in txt
    assert "- `total` [0 redova] PRAZNA" in txt
    assert "Ne koristi `total`/`fakzaplac` (prazne)." in txt
    assert h._BIZ_SCHEMA_CACHE == {"t": 5000.0, "txt": txt}
    assert len(calls) == 2 and all(c[1] == "appdb" for c in calls)
    assert "INFORMATION_SCHEMA.COLUMNS" in calls[0][0]
    assert "COUNT(*)" in calls[1][0]


def test_table_order_fixed():
    h, _ = make(good_sql)
    txt = mod.biz_schema_digest(h)
    pos = [txt.index("`%s`" % t) for t in ("customers", "kalk", "stavke", "total", "fakzaplac", "mat", "bilstan")]
    assert pos == sorted(pos)


def test_cache_hit_no_sql():
    h, calls = make(good_sql, cache={"t": 9800.0, "txt": "CACHED"}, clock=Clock(10000.0))
    assert mod.biz_schema_digest(h) == "CACHED"
    assert calls == []
    assert h._BIZ_SCHEMA_CACHE == {"t": 9800.0, "txt": "CACHED"}


def test_cache_expired_refreshes():
    h, calls = make(good_sql, cache={"t": 9000.0, "txt": "OLD"}, clock=Clock(10000.0))
    txt = mod.biz_schema_digest(h)
    assert txt != "OLD" and txt.startswith("SEMA BAZE")
    assert h._BIZ_SCHEMA_CACHE["t"] == 10000.0 and h._BIZ_SCHEMA_CACHE["txt"] == txt
    assert len(calls) == 2


def test_cache_boundary_600_is_expired():
    h, calls = make(good_sql, cache={"t": 9400.0, "txt": "OLD"}, clock=Clock(10000.0))
    assert mod.biz_schema_digest(h) != "OLD"
    assert calls


def test_cache_fresh_but_empty_txt_misses():
    h, calls = make(good_sql, cache={"t": 9999.0, "txt": ""})
    assert mod.biz_schema_digest(h).startswith("SEMA BAZE")
    assert calls


def test_cache_missing_t_treated_as_zero():
    h, calls = make(good_sql, cache={"txt": "X"})
    assert mod.biz_schema_digest(h) != "X"
    assert calls


def test_cache_malformed_t_returns_empty():
    h, calls = make(good_sql, cache={"t": "abc", "txt": "X"})
    assert mod.biz_schema_digest(h) == ""
    assert calls == []


def test_cache_none_t_treated_as_zero():
    h, calls = make(good_sql, cache={"t": None, "txt": "X"})
    assert mod.biz_schema_digest(h).startswith("SEMA BAZE")


def test_cache_numeric_string_t_ok():
    h, calls = make(good_sql, cache={"t": "9900", "txt": "S"})
    assert mod.biz_schema_digest(h) == "S"
    assert calls == []


@pytest.mark.parametrize("res", [
    None, "err", [], {"ok": False, "rows": [["a", "b"]]}, {"ok": True}, {"ok": True, "rows": []},
    {"ok": True, "rows": None}, {"rows": [["a", "b"]]},
])
def test_first_query_bad_results_return_empty_no_cache(res):
    h, calls = make(lambda q, d, n: res)
    assert mod.biz_schema_digest(h) == ""
    assert h._BIZ_SCHEMA_CACHE == {}
    assert len(calls) == 1


def test_first_query_raises_returns_empty():
    def boom(q, d, n):
        raise RuntimeError("db down")
    h, _ = make(boom)
    assert mod.biz_schema_digest(h) == ""
    assert h._BIZ_SCHEMA_CACHE == {}


def test_rows_as_tuples_and_nonstring_values():
    def sql(q, d, n):
        if "INFORMATION_SCHEMA" in q:
            return {"ok": True, "rows": [("kalk", 1), ("kalk", None)]}
        return {"ok": True, "rows": [("kalk", 9)]}
    h, _ = make(sql)
    txt = mod.biz_schema_digest(h)
    assert "- `kalk` [9 redova]" in txt and "kol: 1, None" in txt
    assert "`customers`" not in txt


def test_unknown_tables_ignored():
    def sql(q, d, n):
        if "INFORMATION_SCHEMA" in q:
            return {"ok": True, "rows": [["other", "c"]]}
        return {"ok": True, "rows": []}
    h, _ = make(sql)
    txt = mod.biz_schema_digest(h)
    assert txt.startswith("SEMA BAZE appdb (provjereno upitom, zivi podaci):\n\n")
    assert "- `" not in txt


@pytest.mark.parametrize("cres", [None, {"ok": False}, "x", {"ok": True, "rows": None}, {"ok": True}])
def test_count_query_variants_give_question_mark(cres):
    def sql(q, d, n):
        return {"ok": True, "rows": [["kalk", "a"]]} if n == 1 else cres
    h, _ = make(sql)
    assert "- `kalk` [? redova]" in mod.biz_schema_digest(h)


def test_count_query_raises_gives_question_mark():
    def sql(q, d, n):
        if n == 1:
            return {"ok": True, "rows": [["mat", "sifmat"]]}
        raise ValueError("x")
    h, _ = make(sql)
    txt = mod.biz_schema_digest(h)
    assert "- `mat` [? redova] artikli (sifmat, nazivmat) | kol: sifmat" in txt
    assert h._BIZ_SCHEMA_CACHE["txt"] == txt


def test_count_missing_table_uses_question_mark():
    def sql(q, d, n):
        if n == 1:
            return {"ok": True, "rows": [["kalk", "a"], ["mat", "b"]]}
        return {"ok": True, "rows": [["kalk", 2]]}
    h, _ = make(sql)
    txt = mod.biz_schema_digest(h)
    assert "`kalk` [2 redova]" in txt and "`mat` [? redova]" in txt


def test_columns_truncated_at_18_with_ellipsis():
    cols = ["c%d" % i for i in range(25)]

    def sql(q, d, n):
        if n == 1:
            return {"ok": True, "rows": [["kalk", c] for c in cols]}
        return {"ok": True, "rows": []}
    h, _ = make(sql)
    txt = mod.biz_schema_digest(h)
    assert "c17…" in txt and "c18" not in txt


def test_exactly_18_columns_no_ellipsis():
    def sql(q, d, n):
        if n == 1:
            return {"ok": True, "rows": [["kalk", "c%d" % i] for i in range(18)]}
        return {"ok": True, "rows": []}
    h, _ = make(sql)
    txt = mod.biz_schema_digest(h)
    assert "c17" in txt and "…" not in txt


def test_length_capped_at_2200():
    def sql(q, d, n):
        if n == 1:
            return {"ok": True, "rows": [[t, "x" * 400 + str(i)] for t in ("customers", "kalk", "stavke", "mat")
                                         for i in range(18)]}
        return {"ok": True, "rows": []}
    h, _ = make(sql)
    txt = mod.biz_schema_digest(h)
    assert len(txt) == 2200
    assert h._BIZ_SCHEMA_CACHE["txt"] == txt


def test_normal_length_under_cap():
    h, _ = make(good_sql)
    assert len(mod.biz_schema_digest(h)) < 2200


def test_cache_time_uses_clock_at_write():
    clock = Clock(1.0)

    def sql(q, d, n):
        clock.t = 777.5
        return good_sql(q, d, n)
    h, _ = make(sql, clock=clock)
    mod.biz_schema_digest(h)
    assert h._BIZ_SCHEMA_CACHE["t"] == 777.5


def test_existing_cache_dict_mutated_in_place_keeps_other_keys():
    cache = {"t": 0, "txt": "", "extra": 1}
    h, _ = make(good_sql, cache=cache)
    mod.biz_schema_digest(h)
    assert h._BIZ_SCHEMA_CACHE is cache
    assert cache["extra"] == 1 and cache["txt"].startswith("SEMA")


def test_second_call_hits_cache():
    h, calls = make(good_sql)
    a = mod.biz_schema_digest(h)
    b = mod.biz_schema_digest(h)
    assert a == b and len(calls) == 2


def test_failure_does_not_clobber_existing_stale_cache():
    h, _ = make(lambda q, d, n: None, cache={"t": 1.0, "txt": "OLD"})
    assert mod.biz_schema_digest(h) == ""
    assert h._BIZ_SCHEMA_CACHE == {"t": 1.0, "txt": "OLD"}


def test_missing_harness_attr_returns_or_raises():
    # attribute lookups occur before the try block
    with pytest.raises(AttributeError):
        mod.biz_schema_digest(types.SimpleNamespace())


def test_clock_failure_returns_empty():
    class BadClock:
        def time(self):
            raise RuntimeError("clock")
    h, _ = make(good_sql, clock=BadClock())
    assert mod.biz_schema_digest(h) == ""


# ---- harness wrapper (parsed from source; avoids importing the monolith) ----

def _wrapper_src():
    with open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8") as f:
        return f.read()


def test_wrapper_present_in_harness_source():
    src = _wrapper_src()
    assert "from gama_biz_schema_digest import biz_schema_digest as _biz_schema_digest_core" in src
    tree = ast.parse(src)
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_biz_schema_digest"]
    assert len(fns) == 1 and not fns[0].args.args
    assert "_biz_schema_digest_core(sys.modules[__name__])" in ast.get_source_segment(src, fns[0])


def test_wrapper_forwards_module_namespace():
    src = _wrapper_src()
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_biz_schema_digest")
    fake_name = "_fake_harness_biz_ns"
    h, calls = make(good_sql)
    fake = types.ModuleType(fake_name)
    fake.__dict__.update(vars(h))
    fake.sys = sys
    seen = []

    def core(ns):
        seen.append(ns)
        return mod.biz_schema_digest(ns)
    fake._biz_schema_digest_core = core
    sys.modules[fake_name] = fake
    try:
        code = compile(ast.Module(body=[fn], type_ignores=[]), "<w>", "exec")
        g = fake.__dict__
        g["__name__"] = fake_name
        exec(code, g)
        out = g["_biz_schema_digest"]()
    finally:
        sys.modules.pop(fake_name, None)
    assert seen == [fake]
    assert out.startswith("SEMA BAZE") and len(calls) == 2
    assert fake._BIZ_SCHEMA_CACHE["txt"] == out
