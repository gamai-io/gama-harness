"""Offline characterization tests for gama_try_fast_code_file and the harness wrapper."""
import os
import re
import time
import types

import pytest

import gama_try_fast_code_file as m

GOOD = "def add(a, b):\n    return a + b\n"
GOOD2 = "def add(a, b):\n    return b + a\n"


class Env:
    def __init__(self, llm=None, runs=None, off=False):
        self.logs = []
        self.llm_calls = []
        self.run_calls = []
        self._llm = list(llm if llm is not None else [{"ok": True, "code": GOOD, "ms": 5}])
        self._runs = list(runs if runs is not None else [{"ok": True, "ms": 7, "out": "1 passed"}])
        self.off = off

    def ns(self):
        def litellm(prompt, **kw):
            self.llm_calls.append((prompt, kw))
            return self._llm.pop(0) if self._llm else None

        def nt_run(cmd, cwd, to, env_extra=None):
            self.run_calls.append((cmd, cwd, to, env_extra))
            r = self._runs.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

        return types.SimpleNamespace(
            _extract_file_code=lambda c: (c or "").strip("\n") + "\n" if c else c,
            _fastpath_explicit_off=lambda: self.off,
            _litellm_code=litellm,
            _nt_run=nt_run,
            _re=re,
            _repo_py=lambda d: "PY",
            log=lambda *a, **k: self.logs.append(a),
            os=os,
            time=time,
        )


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in ("GAMA_FAST_FILE_TIMEOUT", "GAMA_FAST_FILE_MAXTOK", "PYTHONPATH"):
        monkeypatch.delenv(k, raising=False)


def _proj(tmp_path, with_test=True, old=None):
    if with_test:
        (tmp_path / "test_calc.py").write_text("from calc import add\ndef test_a():\n    assert add(1,2)==3\n")
    if old is not None:
        (tmp_path / "calc.py").write_text(old)
    return str(tmp_path / "calc.py")


def _task(target, extra=""):
    return "Napravi fajl %s i pokreni pytest test. %s" % (target, extra)


def run(env, text):
    return m.try_fast_code_file(env.ns(), text)


# ---- early exits ----
def test_explicit_off(tmp_path):
    e = Env(off=True)
    assert run(e, _task(_proj(tmp_path))) is None
    assert e.llm_calls == []


@pytest.mark.parametrize("t", [None, "", "napravi nesto", "x" * 2600])
def test_empty_or_non_code(t):
    e = Env()
    assert run(e, t) is None
    assert e.llm_calls == []


def test_multi_file_keywords(tmp_path):
    e = Env()
    assert run(e, _task(_proj(tmp_path), "napravi paket")) is None
    assert run(e, _task(_proj(tmp_path), "tri fajla")) is None


def test_two_named_files_rejected(tmp_path):
    e = Env()
    assert run(e, _task(_proj(tmp_path), "vidi i README.md")) is None


def test_requires_test_and_verb(tmp_path):
    e = Env()
    import shutil
    import tempfile
    d = tempfile.mkdtemp(prefix="cfproj_")
    try:
        p = os.path.join(d, "calc.py")
        # dir has no "test" substring (pytest tmp paths embed "pytest")
        assert run(e, "Napravi fajl %s" % p) is None  # no test keyword
        assert run(e, "pytest %s" % p) is None  # no action verb
        assert run(e, "napravi nesto test pytest") is None  # no .py
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_no_target_logs(tmp_path):
    e = Env()
    assert run(e, "Napravi fajl calc.py i test") is None
    assert any("no_target" in a[0] for a in e.logs)


def test_target_dir_missing():
    e = Env()
    assert run(e, "napravi /nonexistent_dir_xyz/calc.py test") is None


def test_no_tests_found(tmp_path):
    e = Env()
    assert run(e, _task(_proj(tmp_path, with_test=False))) is None
    assert any("no_tests" in a[0] for a in e.logs)
    assert e.llm_calls == []


# ---- creation ----
def test_create_success(tmp_path):
    e = Env()
    p = _proj(tmp_path)
    r = run(e, _task(p))
    assert r["ok"] and r["engine"] == "fast" and r["fastpath"] == "code_file"
    assert r["file"] == p and r["steps"] == 1
    assert r["say"] == GOOD
    assert r["test"] == {"ok": True, "ms": 7, "out": "1 passed"}
    assert isinstance(r["ms"], int) and r["ms"] >= 5
    assert open(p).read() == GOOD
    cmd, cwd, to, env = e.run_calls[0]
    assert cmd == ["PY", "-m", "pytest", "-q", str(tmp_path / "test_calc.py")]
    assert cwd == str(tmp_path) and to == 120
    assert env == {"PYTHONPATH": str(tmp_path)}


def test_llm_kwargs_defaults_and_env(tmp_path, monkeypatch):
    e = Env()
    run(e, _task(_proj(tmp_path)))
    kw = e.llm_calls[0][1]
    assert kw == {"timeout": 30.0, "max_tokens": 4000, "max_prompt_chars": 24000}
    monkeypatch.setenv("GAMA_FAST_FILE_TIMEOUT", "5")
    monkeypatch.setenv("GAMA_FAST_FILE_MAXTOK", "99")
    e2 = Env()
    run(e2, _task(_proj(tmp_path)))
    assert e2.llm_calls[0][1]["timeout"] == 5.0 and e2.llm_calls[0][1]["max_tokens"] == 99


def test_prompt_contains_task_tests_and_old(tmp_path):
    e = Env()
    p = _proj(tmp_path, old="OLD CONTENT")
    run(e, _task(p))
    pr = e.llm_calls[0][0]
    assert p in pr and "ZADATAK" in pr
    assert "TRENUTNI SADRZAJ FAJLA:\nOLD CONTENT" in pr
    assert "TESTOVI" in pr and "assert add(1,2)==3" in pr


def test_pythonpath_appended(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "/x")
    e = Env()
    run(e, _task(_proj(tmp_path)))
    assert e.run_calls[0][3]["PYTHONPATH"] == str(tmp_path) + ":/x"


def test_explicit_test_path_in_text(tmp_path):
    e = Env()
    p = _proj(tmp_path)
    tp = str(tmp_path / "test_calc.py")
    r = run(e, "ispravi bug u %s, test: %s" % (p, tp))
    assert r["file"] == p
    assert e.run_calls[0][0][-1] == tp


def test_target_from_name_and_dir(tmp_path):
    e = Env()
    _proj(tmp_path)
    r = run(e, "napravi calc.py u %s sa pytest test" % tmp_path)
    assert r["file"] == os.path.join(str(tmp_path), "calc.py")


def test_tests_dir_fallback(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "t1.py").write_text("def test_x(): pass\n")
    e = Env()
    p = str(tmp_path / "calc.py")
    r = run(e, _task(p))
    assert r["ok"]
    assert "t1.py" in e.llm_calls[0][0]
    assert e.run_calls[0][0] == ["PY", "-m", "pytest", "-q"]


# ---- modify ----
def test_modify_existing_success(tmp_path):
    e = Env()
    p = _proj(tmp_path, old="def add(a,b): return 0\n")
    r = run(e, "Ispravi bug u %s, test pytest" % p)
    assert r["ok"] and open(p).read() == GOOD


# ---- llm failures ----
@pytest.mark.parametrize("llm", [
    [None], [{"ok": False, "err": "boom"}], [{"ok": True, "code": ""}],
    [{"ok": True, "code": "x=1"}],
])
def test_llm_bad_results(tmp_path, llm):
    e = Env(llm=llm)
    p = _proj(tmp_path)
    assert run(e, _task(p)) is None
    assert not os.path.exists(p)
    assert e.run_calls == []


def test_llm_err_logged(tmp_path):
    e = Env(llm=[{"ok": False, "err": "boom"}])
    run(e, _task(_proj(tmp_path)))
    assert any("reason=llm err=boom" in a[0] for a in e.logs)


def test_max_lines_limit(tmp_path):
    code = "\n".join("x%d = 1" % i for i in range(10))
    e = Env(llm=[{"ok": True, "code": code}])
    p = _proj(tmp_path)
    assert run(e, _task(p, "kraci od 5 linija")) is None
    assert e.run_calls == []
    assert not os.path.exists(p)


# ---- test run outcomes ----
def test_fail_then_retry_success(tmp_path):
    e = Env(llm=[{"ok": True, "code": GOOD, "ms": 1}, {"ok": True, "code": GOOD2, "ms": 3}],
            runs=[{"ok": False, "rc": 1, "out": "FAILED boom"}, {"ok": True, "ms": 9, "out": "ok"}])
    p = _proj(tmp_path)
    r = run(e, _task(p))
    assert r["ok"] and r["say"] == GOOD2 and r["test"]["ms"] == 9
    assert open(p).read() == GOOD2
    assert "FAILED boom" in e.llm_calls[1][0]
    assert any("test_fail rc=1" in a[0] for a in e.logs)


def test_fail_twice_removes_new_file(tmp_path):
    e = Env(llm=[{"ok": True, "code": GOOD}, {"ok": True, "code": GOOD2}],
            runs=[{"ok": False, "out": "a"}, {"ok": False, "out": "b"}])
    p = _proj(tmp_path)
    assert run(e, _task(p)) is None
    assert not os.path.exists(p)


def test_fail_restores_old_content(tmp_path):
    e = Env(llm=[{"ok": True, "code": GOOD}, None], runs=[{"ok": False, "out": "x"}])
    p = _proj(tmp_path, old="ORIGINAL\n")
    assert run(e, "popravi %s pytest test" % p) is None
    assert open(p).read() == "ORIGINAL\n"


def test_retry_short_code_restores(tmp_path):
    e = Env(llm=[{"ok": True, "code": GOOD}, {"ok": True, "code": "x"}], runs=[{"ok": False}])
    p = _proj(tmp_path, old="ORIGINAL\n")
    assert run(e, "popravi %s pytest test" % p) is None
    assert open(p).read() == "ORIGINAL\n"
    assert len(e.run_calls) == 1


def test_nt_run_timeout_dict_treated_as_failure(tmp_path):
    e = Env(llm=[{"ok": True, "code": GOOD}, None], runs=[{"ok": False, "rc": -9, "out": "timeout"}])
    p = _proj(tmp_path)
    assert run(e, _task(p)) is None
    assert not os.path.exists(p)


def test_nt_run_raises_removes_new_file(tmp_path):
    e = Env(runs=[TimeoutError("t")])
    p = _proj(tmp_path)
    assert run(e, _task(p)) is None
    assert not os.path.exists(p)


def test_nt_run_raises_restores_old(tmp_path):
    e = Env(runs=[RuntimeError("x")])
    p = _proj(tmp_path, old="KEEP\n")
    assert run(e, "popravi %s pytest test" % p) is None
    assert open(p).read() == "KEEP\n"


# ---- truncation ----
def test_say_and_out_truncated(tmp_path):
    big = "x = 1\n" * 2000
    e = Env(llm=[{"ok": True, "code": big}], runs=[{"ok": True, "ms": 1, "out": "o" * 2000 + "END"}])
    r = run(e, _task(_proj(tmp_path)))
    assert len(r["say"]) == 4000
    assert len(r["test"]["out"]) == 800 and r["test"]["out"].endswith("END")


def test_retry_prompt_error_tail_truncated(tmp_path):
    e = Env(llm=[{"ok": True, "code": GOOD}, None], runs=[{"ok": False, "out": "S" * 5000 + "TAIL"}])
    run(e, _task(_proj(tmp_path)))
    rp = e.llm_calls[1][0]
    assert "TAIL" in rp and rp.count("S") < 3100


def test_task_text_truncated_in_prompt(tmp_path):
    e = Env()
    p = _proj(tmp_path)
    run(e, _task(p, "y" * 2000))
    assert "ZADATAK" in e.llm_calls[0][0]


# ---- wrapper ----
def test_harness_wrapper_delegates(monkeypatch):
    import sys
    import gama_harness as g
    if getattr(g.try_fast_code_file, "__name__", "") != "try_fast_code_file":
        pytest.skip("external profile overrides try_fast_code_file")
    seen = {}

    def fake(h, text):
        seen["a"] = (h, text)
        return {"ok": True}

    monkeypatch.setattr(g, "try_fast_code_file_core", fake)
    assert g.try_fast_code_file("hello") == {"ok": True}
    assert seen["a"] == (sys.modules[g.__name__], "hello")


def test_harness_wrapper_off(monkeypatch):
    import gama_harness as g
    monkeypatch.setattr(g, "_fastpath_explicit_off", lambda: True)
    assert g.try_fast_code_file("napravi /tmp/a.py test") is None
