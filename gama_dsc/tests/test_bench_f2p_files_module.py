"""Offline characterization tests for gama_bench_f2p_files.bench_f2p_files and harness wrapper g._bench_f2p_files."""
import json
import os
import re
import types

import pytest

import gama_bench_f2p_files as m
import gama_harness as g


def _ns(tasks_path, cache=None):
    return types.SimpleNamespace(
        _F2P_RES_CACHE={} if cache is None else cache,
        _bench_tasks_path=lambda: str(tasks_path),
        json=json, os=os, re=re,
    )


def _write_tasks(tmp_path, tasks):
    p = tmp_path / "tasks.json"
    p.write_text(json.dumps(tasks), encoding="utf-8")
    return p


def _proj(tmp_path):
    proj = tmp_path / "proj"
    (proj / "tests").mkdir(parents=True)
    return proj


def test_empty_inst_returns_empty(tmp_path):
    h = _ns(tmp_path / "none.json")
    assert m.bench_f2p_files(h, "", str(tmp_path)) == []
    assert m.bench_f2p_files(h, None, str(tmp_path)) == []
    assert h._F2P_RES_CACHE == {}


def test_tasks_missing_gives_empty_and_caches(tmp_path):
    h = _ns(tmp_path / "none.json")
    proj = str(tmp_path)
    assert m.bench_f2p_files(h, "a-1", proj) == []
    assert h._F2P_RES_CACHE[("a-1", os.path.abspath(proj))] == []


def test_tasks_corrupt_returns_empty_not_cached(tmp_path):
    p = tmp_path / "tasks.json"
    p.write_text("{not json", encoding="utf-8")
    h = _ns(p)
    assert m.bench_f2p_files(h, "a-1", str(tmp_path)) == []
    assert h._F2P_RES_CACHE == {}


def test_unknown_inst_empty(tmp_path):
    p = _write_tasks(tmp_path, [{"instance_id": "x", "FAIL_TO_PASS": '["t.py::f"]'}])
    assert m.bench_f2p_files(_ns(p), "y", str(tmp_path)) == []


def test_pytest_style_path_and_func_with_param_stripped(tmp_path):
    p = _write_tasks(tmp_path, [
        {"instance_id": "x", "FAIL_TO_PASS": json.dumps(["tests/test_a.py::TestC::test_f[1-2]"])}])
    out = m.bench_f2p_files(_ns(p), "x", str(tmp_path))
    assert out == [("tests/test_a.py", "test_f")]


def test_f2p_as_list_not_string(tmp_path):
    p = _write_tasks(tmp_path, [{"instance_id": "x", "FAIL_TO_PASS": ["a/test_b.py::test_g"]}])
    assert m.bench_f2p_files(_ns(p), "x", str(tmp_path)) == [("a/test_b.py", "test_g")]


def test_bad_f2p_string_gives_empty(tmp_path):
    p = _write_tasks(tmp_path, [{"instance_id": "x", "FAIL_TO_PASS": "not-json"}])
    assert m.bench_f2p_files(_ns(p), "x", str(tmp_path)) == []


def test_dedupe_same_file(tmp_path):
    p = _write_tasks(tmp_path, [{"instance_id": "x", "FAIL_TO_PASS": [
        "t/test_a.py::f1", "t/test_a.py::f2", "t/test_b.py::f3"]}])
    assert m.bench_f2p_files(_ns(p), "x", str(tmp_path)) == [("t/test_a.py", "f1"), ("t/test_b.py", "f3")]


def test_limit_clamp(tmp_path):
    items = ["t/test_%d.py::f" % i for i in range(6)]
    p = _write_tasks(tmp_path, [{"instance_id": "x", "FAIL_TO_PASS": items}])
    assert len(m.bench_f2p_files(_ns(p), "x", str(tmp_path))) == 3
    h = _ns(p)
    assert len(m.bench_f2p_files(h, "x", str(tmp_path), limit=1)) == 1
    # only first 8 raw entries considered
    items = ["t/test_%d.py::f" % i for i in range(12)]
    p = _write_tasks(tmp_path, [{"instance_id": "x", "FAIL_TO_PASS": items}])
    assert len(m.bench_f2p_files(_ns(p), "x", str(tmp_path), limit=50)) == 8


def test_blank_entries_skipped(tmp_path):
    p = _write_tasks(tmp_path, [{"instance_id": "x", "FAIL_TO_PASS": ["", None, "  ", "a/test_z.py::f"]}])
    assert m.bench_f2p_files(_ns(p), "x", str(tmp_path)) == [("a/test_z.py", "f")]


def test_django_style_resolves_existing_file(tmp_path):
    proj = _proj(tmp_path)
    (proj / "tests" / "foo").mkdir()
    (proj / "tests" / "foo" / "test_bar.py").write_text("x=1\n")
    p = _write_tasks(tmp_path, [{"instance_id": "d", "FAIL_TO_PASS": ["test_it (foo.test_bar.TestK)"]}])
    out = m.bench_f2p_files(_ns(p), "d", str(proj))
    assert out == [(os.path.join("tests", "foo", "test_bar.py"), "test_it")]


def test_django_style_missing_file_dropped(tmp_path):
    proj = _proj(tmp_path)
    p = _write_tasks(tmp_path, [{"instance_id": "d", "FAIL_TO_PASS": ["test_it (foo.test_bar.TestK)"]}])
    assert m.bench_f2p_files(_ns(p), "d", str(proj)) == []


def test_bare_function_name_searched_in_test_files(tmp_path):
    proj = _proj(tmp_path)
    (proj / "tests" / "test_q.py").write_text("def test_other(): pass\nasync def test_target(): pass\n")
    (proj / "tests" / "helper.py").write_text("def test_target(): pass\n")
    p = _write_tasks(tmp_path, [{"instance_id": "b", "FAIL_TO_PASS": ["test_target"]}])
    out = m.bench_f2p_files(_ns(p), "b", str(proj))
    assert out == [(os.path.join("tests", "test_q.py"), "test_target")]


def test_bare_function_skips_ignored_dirs(tmp_path):
    proj = _proj(tmp_path)
    (proj / "node_modules").mkdir()
    (proj / "node_modules" / "test_n.py").write_text("def test_target(): pass\n")
    p = _write_tasks(tmp_path, [{"instance_id": "b", "FAIL_TO_PASS": ["test_target"]}])
    assert m.bench_f2p_files(_ns(p), "b", str(proj)) == []


def test_cache_hit_returns_cached_object_without_reading(tmp_path):
    proj = str(tmp_path)
    sentinel = [("c.py", "f")]
    h = _ns(tmp_path / "none.json", cache={("i", os.path.abspath(proj)): sentinel})
    assert m.bench_f2p_files(h, "i", proj) is sentinel


def test_cache_key_per_proj(tmp_path):
    p = _write_tasks(tmp_path, [{"instance_id": "x", "FAIL_TO_PASS": ["t/test_a.py::f"]}])
    h = _ns(p)
    m.bench_f2p_files(h, "x", str(tmp_path))
    m.bench_f2p_files(h, "x", str(tmp_path / "other"))
    assert len(h._F2P_RES_CACHE) == 2


def test_missing_dep_attribute_raises_before_try():
    with pytest.raises(AttributeError):
        m.bench_f2p_files(types.SimpleNamespace(), "x", "/tmp")


def test_tasks_path_raises_returns_empty(tmp_path):
    h = _ns(tmp_path / "x.json")

    def boom():
        raise RuntimeError("x")
    h._bench_tasks_path = boom
    assert m.bench_f2p_files(h, "x", str(tmp_path)) == []


def test_wrapper_default_limit(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_bench_f2p_files_core",
                        lambda h, inst, proj, limit=None: calls.append((h, inst, proj, limit)) or ["r"])
    assert g._bench_f2p_files("i", "/p") == ["r"]
    assert calls == [(g.sys.modules[g.__name__], "i", "/p", 3)]


def test_wrapper_forwards_limit(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_bench_f2p_files_core",
                        lambda h, inst, proj, limit=None: calls.append(limit) or [])
    g._bench_f2p_files("i", "/p", limit=7)
    g._bench_f2p_files("i", "/p", 2)
    assert calls == [7, 2]


def test_wrapper_live_missing_inst():
    assert g._bench_f2p_files("", "/nonexistent") == []
