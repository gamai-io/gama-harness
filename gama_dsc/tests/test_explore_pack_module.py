"""Offline characterization tests for gama_explore_pack.explore_pack and the harness wrapper."""
import ast
import os
import re
import sys
import threading
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_explore_pack as mod  # noqa: E402

HEADER = "EXPLORE PACK (deterministicki; procitaj prije prve izmjene):\n\n"
REPRO = "REPRO IZ ISSUE-A (pokreni prvo; mora pasti):\n"


class FakeTime:
    def __init__(self, step=0.0):
        self.t = 1000.0
        self.step = step

    def time(self):
        self.t += self.step
        return self.t


def make_h(tests_for_path=None, tm=None):
    h = types.SimpleNamespace()
    h._re = re
    h.re = re
    h.os = os
    h.time = tm or FakeTime()
    h.logs = []
    h.calls = []
    h.log = lambda msg, level="info": h.logs.append((msg, level))

    def _tfp(proj, cand, limit=1):
        h.calls.append((proj, cand, limit))
        if isinstance(tests_for_path, Exception):
            raise tests_for_path
        if callable(tests_for_path):
            return tests_for_path(proj, cand, limit)
        return list(tests_for_path or [])

    h._tests_for_path = _tfp
    return h


@pytest.fixture
def fake_locate(monkeypatch):
    def install(result=None, exc=None, fn=None):
        m = types.ModuleType("locate_api")

        def locate(proj, txt):
            if fn:
                return fn(proj, txt)
            if exc:
                raise exc
            return result

        m.locate = locate
        monkeypatch.setitem(sys.modules, "locate_api", m)

    return install


@pytest.fixture(autouse=True)
def no_locate_default(monkeypatch):
    # default: locate_api unimportable -> no candidates (fail-open)
    monkeypatch.setitem(sys.modules, "locate_api", None)


TEST_SRC = (
    "def test_alpha():\n    assert 1\n\n"
    "async def test_widget_resize():\n    a = 1\n    assert a\n\n"
    "def test_other():\n    pass\n"
)


def _project(tmp_path, test_src):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "core.py").write_text("x=1\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_core.py").write_text(test_src)
    return str(tmp_path)


def test_no_text_no_proj_returns_empty():
    assert mod.explore_pack(make_h(), "", "") == ""
    assert mod.explore_pack(make_h(), None, None) == ""


def test_returns_str(tmp_path):
    assert isinstance(mod.explore_pack(make_h(), "", str(tmp_path)), str)


def test_repro_snippet_only(tmp_path):
    out = mod.explore_pack(make_h(), "bug\n```python\nimport x\nx.f()\n```\n", str(tmp_path))
    assert out == HEADER + REPRO + "import x\nx.f()"


def test_repro_snippet_without_lang_tag_and_first_only(tmp_path):
    out = mod.explore_pack(make_h(), "```\nfirst = 1\n```\n```py\nsecond = 2\n```", str(tmp_path))
    assert "first = 1" in out and "second" not in out


def test_repro_limits_14_lines(tmp_path):
    body = "\n".join("l%d = 1" % i for i in range(30))
    out = mod.explore_pack(make_h(), "```\n" + body + "\n```", str(tmp_path))
    assert "l13 = 1" in out and "l14 = 1" not in out


def test_repro_limits_700_chars(tmp_path):
    out = mod.explore_pack(make_h(), "```py\nx = '" + "a" * 2000 + "'\n```", str(tmp_path), max_chars=5000)
    assert len(out) == len(HEADER) + len(REPRO) + 700


def test_blank_snippet_ignored(tmp_path):
    assert mod.explore_pack(make_h(), "```python\n   \n```", str(tmp_path)) == ""


def test_max_chars_truncates(tmp_path):
    txt = "```python\n" + "y = 1\n" * 10 + "```"
    out = mod.explore_pack(make_h(), txt, str(tmp_path), max_chars=120)
    assert len(out) == 120 and out.startswith(HEADER)


def test_result_at_or_below_80_chars_is_empty(tmp_path):
    txt = "```\nx=1\n```"
    assert mod.explore_pack(make_h(), txt, str(tmp_path), max_chars=80) == ""
    assert len(mod.explore_pack(make_h(), txt, str(tmp_path), max_chars=81)) == 81


def test_full_pipeline_tests_names_body(tmp_path, fake_locate):
    proj = _project(tmp_path, TEST_SRC)
    fake_locate(result={"candidates": [
        {"file": "pkg/core.py"}, {"file": "tests/test_core.py"}, {"file": "README.md"}]})
    h = make_h(tests_for_path=["tests/test_core.py"])
    out = mod.explore_pack(h, "widget resize broken", proj)
    assert h.calls == [(proj, os.path.join(proj, "pkg/core.py"), 1)]  # test/non-.py candidates skipped
    assert "TEST FAJLOVI ZA IZMIJENJENE MODULE: tests/test_core.py" in out
    assert "TESTOVI: test_alpha, test_widget_resize, test_other" in out
    body = out.split("TEST KOJI NAJVIse ODGOVARA ISSUE-U:\n")[1]
    assert body.lstrip().startswith("async def test_widget_resize():")
    assert "test_alpha" not in body


def test_best_test_defaults_to_first_without_keyword_match(tmp_path, fake_locate):
    proj = _project(tmp_path, TEST_SRC)
    fake_locate(result={"candidates": [{"file": "pkg/core.py"}]})
    out = mod.explore_pack(make_h(tests_for_path=["tests/test_core.py"]), "zzz", proj)
    assert "ODGOVARA ISSUE-U:\ndef test_alpha():" in out


def test_tests_deduplicated_max_three_candidates(tmp_path, fake_locate):
    proj = _project(tmp_path, TEST_SRC)
    fake_locate(result={"candidates": [{"file": f} for f in ("a.py", "b.py", "c.py", "d.py")]})
    h = make_h(tests_for_path=lambda p, c, limit: ["tests/test_core.py"])
    out = mod.explore_pack(h, "x", proj)
    assert len(h.calls) == 3
    assert out.count("MODULE: tests/test_core.py\n") == 1 or "MODULE: tests/test_core.py" in out
    assert "tests/test_core.py, tests/test_core.py" not in out


def test_names_capped_to_six_in_output(tmp_path, fake_locate):
    src = "".join("def test_name%d():\n    pass\n" % i for i in range(9))
    proj = _project(tmp_path, src)
    fake_locate(result={"candidates": [{"file": "pkg/core.py"}]})
    out = mod.explore_pack(make_h(tests_for_path=["tests/test_core.py"]), "q", proj)
    line = [x for x in out.splitlines() if x.startswith("TESTOVI: ")][0]
    assert len(line[len("TESTOVI: "):].split(", ")) == 6


def test_body_capped_22_lines_and_900_chars(tmp_path, fake_locate):
    src = "def test_big():\n" + "".join("    v%d = 1\n" % i for i in range(40))
    proj = _project(tmp_path, src)
    fake_locate(result={"candidates": [{"file": "pkg/core.py"}]})
    out = mod.explore_pack(make_h(tests_for_path=["tests/test_core.py"]), "big", proj)
    body = out.split("ODGOVARA ISSUE-U:\n")[1]
    assert len(body.splitlines()) == 22


def test_missing_test_file_keeps_test_list_only(tmp_path, fake_locate):
    fake_locate(result={"candidates": [{"file": "pkg/core.py"}]})
    out = mod.explore_pack(make_h(tests_for_path=["tests/nope.py"]), "q", str(tmp_path))
    assert out == HEADER + "TEST FAJLOVI ZA IZMIJENJENE MODULE: tests/nope.py"


def test_unreadable_test_file_directory(tmp_path, fake_locate):
    (tmp_path / "tests" / "d.py").mkdir(parents=True)
    fake_locate(result={"candidates": [{"file": "pkg/core.py"}]})
    out = mod.explore_pack(make_h(tests_for_path=["tests/d.py"]), "q", str(tmp_path))
    assert "TESTOVI" not in out and "tests/d.py" in out


def test_undecodable_bytes_replaced(tmp_path, fake_locate):
    proj = _project(tmp_path, "")
    (tmp_path / "tests" / "test_core.py").write_bytes(b"\xff\xfe\n def test_ok_thing():\n    pass\n")
    fake_locate(result={"candidates": [{"file": "pkg/core.py"}]})
    out = mod.explore_pack(make_h(tests_for_path=["tests/test_core.py"]), "ok thing", proj)
    assert "TESTOVI: test_ok_thing" in out


def test_tests_for_path_exception_fail_open(tmp_path, fake_locate):
    fake_locate(result={"candidates": [{"file": "pkg/core.py"}]})
    h = make_h(tests_for_path=RuntimeError("boom"))
    out = mod.explore_pack(h, "```\nprint('repro line')\n```", str(tmp_path))
    assert out.startswith(HEADER + REPRO) and "TEST FAJLOVI" not in out


def test_locate_exception_fail_open(tmp_path, fake_locate):
    fake_locate(exc=RuntimeError("x"))
    h = make_h(tests_for_path=["t.py"])
    assert mod.explore_pack(h, "q", str(tmp_path)) == ""
    assert h.calls == []


def test_locate_none_result(tmp_path, fake_locate):
    fake_locate(result=None)
    h = make_h(tests_for_path=["t.py"])
    assert mod.explore_pack(h, "q", str(tmp_path)) == ""
    assert h.calls == []


def test_locate_timeout_logs_warn(tmp_path, fake_locate, monkeypatch):
    ev = threading.Event()
    fake_locate(fn=lambda p, t: (ev.wait(2), {"candidates": []})[1])
    monkeypatch.setenv("GAMA_EXPLORE_TIMEOUT", "0.05")
    h = make_h()
    assert mod.explore_pack(h, "q", str(tmp_path)) == ""
    ev.set()
    assert any("EXPLORE_BUDGET_V1: locate prekinut" in m and lv == "warn" for m, lv in h.logs)


def test_invalid_timeout_env_falls_back(tmp_path, fake_locate, monkeypatch):
    monkeypatch.setenv("GAMA_EXPLORE_TIMEOUT", "abc")
    fake_locate(result={"candidates": []})
    assert mod.explore_pack(make_h(), "q", str(tmp_path)) == ""


def test_time_budget_skips_remaining(tmp_path, fake_locate):
    fake_locate(result={"candidates": [{"file": "a.py"}, {"file": "b.py"}]})
    h = make_h(tests_for_path=["t.py"], tm=FakeTime(step=5.0))
    assert mod.explore_pack(h, "q", str(tmp_path)) == ""
    assert h.calls == []
    assert any("preskocen ostatak" in m and lv == "warn" for m, lv in h.logs)


# ---- harness wrapper (extracted via ast so gama_harness is not imported) ----
def _wrapper():
    tree = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_explore_pack")
    calls = []

    def core(harness, text, proj, max_chars=None):
        calls.append((harness, text, proj, max_chars))
        return "CORE"

    ns = {
        "_explore_pack_core": core,
        "sys": types.SimpleNamespace(modules={"__main__": "HARNESS"}),
        "__name__": "__main__",
    }
    exec(compile(ast.Module([fn], []), "wrapper", "exec"), ns)
    return ns["_explore_pack"], calls


def test_wrapper_default_max_chars():
    w, calls = _wrapper()
    assert w("t", "p") == "CORE"
    assert calls == [("HARNESS", "t", "p", 2600)]


def test_wrapper_forwards_keyword_and_positional():
    w, calls = _wrapper()
    w("t", "p", max_chars=500)
    w("t2", "p2", 99)
    assert calls[0] == ("HARNESS", "t", "p", 500)
    assert calls[1] == ("HARNESS", "t2", "p2", 99)
