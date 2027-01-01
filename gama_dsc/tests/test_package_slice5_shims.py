"""Slice 5: root gama_*.py fastpath shims alias gama_core.fastpath.* modules."""
import importlib
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import tomllib
import types
from decimal import Decimal

ROOT = pathlib.Path(__file__).resolve().parents[2]
MARK = "Compatibility shim; implementation lives in gama_core.fastpath."
EXPECTED = 55


def _shims():
    out = {}
    for p in sorted(ROOT.glob("gama_*.py")):
        txt = p.read_text(encoding="utf-8")
        m = re.search(r"from gama_core\.fastpath import (\w+) as _impl", txt)
        if MARK in txt and m:
            out[p.stem] = m.group(1)
    return out


SHIMS = _shims()


def test_shim_count():
    assert len(SHIMS) == EXPECTED
    pkg_files = [p for p in (ROOT / "gama_core" / "fastpath").glob("*.py") if p.name != "__init__.py"]
    assert len(pkg_files) >= EXPECTED


def test_shims_alias_package_modules():
    for root_name, impl_name in SHIMS.items():
        root_mod = importlib.import_module(root_name)
        pkg_mod = importlib.import_module("gama_core.fastpath." + impl_name)
        assert root_mod is pkg_mod, root_name
        assert sys.modules[root_name] is pkg_mod, root_name
        for name in dir(pkg_mod):
            if name.startswith("__") and name.endswith("__"):
                continue
            assert getattr(root_mod, name) is getattr(pkg_mod, name), (root_name, name)


def test_shim_import_does_not_pull_harness():
    code = (
        "import sys, importlib\n"
        "for n in %r:\n    importlib.import_module(n)\n"
        "assert 'gama_harness' not in sys.modules, 'gama_harness imported'\n"
        "print('ok')\n" % sorted(SHIMS)
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), capture_output=True,
                       text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    assert r.stdout.strip() == "ok"


def _harness(**extra):
    h = types.SimpleNamespace(
        _TL_FAST=threading.local(),
        _agent_first=lambda: False,
        _re=re,
        log=lambda *a, **k: None,
        os=os,
    )
    for k, v in extra.items():
        setattr(h, k, v)
    return h


def test_pct_behavior_and_agent_first():
    import gama_try_fast_pct as m
    r = m.try_fast_pct(_harness(), "koliko je 15% od 200")
    assert r and r["ok"] and r["engine"] == "fast-pct" and "**30.00**" in r["say"]
    assert m.try_fast_pct(_harness(), "pdv 17% od 100") is None
    assert m.try_fast_pct(_harness(), "hello world") is None
    assert m.try_fast_pct(_harness(_agent_first=lambda: True), "15% od 200") is None
    h = _harness()
    h._TL_FAST.off = True
    assert m.try_fast_pct(h, "15% od 200") is None


def test_pct_thousands_separator():
    import gama_try_fast_pct as m
    r = m.try_fast_pct(_harness(), "10% od 1.000")
    assert r and "**100.00**" in r["say"]


def test_count_text():
    import gama_try_fast_count_text as m
    text = "mac mac pas mac macka mac. koliko puta se ponavlja rijec mac"
    r = m.try_fast_count_text(_harness(), text)
    assert r and r["engine"] == "count" and "**4**" in r["say"]
    assert m.try_fast_count_text(_harness(), "kratko") is None
    assert m.try_fast_count_text(_harness(), text + " u test_x.py") is None


def test_file_linecount_tmp():
    import gama_try_fast_file_linecount as m
    h = _harness()
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "a.txt"
        f.write_text("one\ntwo\nthree\n", encoding="utf-8")
        r = m.try_fast_file_linecount(h, "koliko linija ima %s" % f)
        assert r and "**3 linija**" in r["say"] and "**14 bajtova**" in r["say"]
        e = pathlib.Path(d) / "empty.txt"
        e.write_text("")
        r = m.try_fast_file_linecount(h, "koliko bajtova ima %s" % e)
        assert r and "prazan fajl" in r["say"]
        assert m.try_fast_file_linecount(h, "koliko linija ima /nonexistent/zz") is None
    h._TL_FAST.off = True
    assert m.try_fast_file_linecount(h, "koliko linija") is None


def test_pdv():
    import gama_try_fast_pdv as m

    def num(x):
        return Decimal(str(x).replace(",", "."))

    h = _harness(_fmt_sr=lambda d: str(d), _num_sr=num, _turn_allows=lambda k, t: True)
    r = m.try_fast_pdv(h, "pdv 17% na 100")
    assert r and r["say"] == "117.00" and r["fastpath"] == "pdv"
    r = m.try_fast_pdv(h, "pdv 17% na 100 i 200")
    assert r and r["fastpath"] == "pdv_multi" and "**351.00**" in r["say"]
    denied = _harness(_fmt_sr=str, _num_sr=num, _turn_allows=lambda k, t: False)
    assert m.try_fast_pdv(denied, "pdv 17% na 100") is None
    assert m.try_fast_pdv(h, "pdv 17% na 100 .py") is None


def test_entry_functions_callable():
    import gama_fast_analytics
    import gama_try_fast_binary_check
    assert callable(gama_fast_analytics.fast_analytics)
    assert callable(gama_try_fast_binary_check.try_fast_binary_check)


def test_pyproject_packages():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "gama_core.fastpath" in data["tool"]["setuptools"]["packages"]
    assert (ROOT / "gama_core" / "fastpath" / "__init__.py").exists()
