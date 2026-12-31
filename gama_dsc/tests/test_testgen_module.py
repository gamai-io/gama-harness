"""Offline characterization tests for gama_testgen.testgen and harness wrapper g._testgen."""
import os
import re
import types

import pytest

import gama_testgen as tg
import gama_harness as g


GOOD = "```python\nfrom module import f\n\ndef test_a():\n    assert f() == 1\n```"


def _ns(tmp_path, **kw):
    """Fake harness namespace with all 7 deps; records calls in ns.logs."""
    logs = {"llm": [], "exec": [], "ok": [], "deny": [], "roots": []}
    root = str(tmp_path)

    def _nt_in_roots(p):
        logs["roots"].append(p)
        if kw.get("roots") is not None:
            return kw["roots"](p)
        if not p:
            return None
        rp = os.path.realpath(p if os.path.isabs(p) else os.path.join(root, p))
        return rp if rp.startswith(root) else None

    def _fs_deny_name(rp):
        logs["deny"].append(rp)
        return kw.get("deny", lambda r: False)(rp)

    def _fs_ok(p, create=False):
        logs["ok"].append((p, create))
        if "fs_ok" in kw:
            return kw["fs_ok"](p, create)
        return os.path.realpath(p) if os.path.realpath(p).startswith(root) else None

    replies = list(kw.get("replies", [GOOD]))

    def llm_chat(msgs, timeout=None):
        logs["llm"].append((msgs, timeout))
        r = replies.pop(0) if len(replies) > 1 else replies[0]
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, dict) else {"message": {"content": r}}

    runs = list(kw.get("runs", [({"ok": True, "rc": 0, "out": "1 passed", "err": "", "engine": "sbx"}, True, None)]))

    def _testgen_exec(rp, outp, timeout):
        logs["exec"].append((rp, outp, timeout))
        r = runs.pop(0) if len(runs) > 1 else runs[0]
        if isinstance(r, Exception):
            raise r
        return r

    ns = types.SimpleNamespace(
        _fs_deny_name=_fs_deny_name, _fs_ok=_fs_ok, _nt_in_roots=_nt_in_roots,
        _re=re, _testgen_exec=_testgen_exec, llm_chat=llm_chat, os=os, logs=logs)
    return ns


def _src(tmp_path, name="calc.py", text="def f():\n    return 1\n"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return str(p)


# ---- args / path validation ----

@pytest.mark.parametrize("args", [None, {}, "", {"path": ""}, {"path": None}])
def test_empty_args_rejected(tmp_path, args):
    ns = _ns(tmp_path)
    r = tg.testgen(ns, args)
    assert r == {"ok": False, "err": "path not allowed or does not exist: "}
    assert ns.logs["llm"] == [] and ns.logs["exec"] == []


def test_string_args_raises_attribute_error(tmp_path):
    # a non-empty string is truthy and has no .get
    with pytest.raises(AttributeError):
        tg.testgen(_ns(tmp_path), "calc.py")


def test_path_outside_roots(tmp_path):
    ns = _ns(tmp_path)
    r = tg.testgen(ns, {"path": "/etc/passwd"})
    assert r["ok"] is False and r["err"].startswith("path not allowed or does not exist: /etc/passwd")
    assert ns.logs["roots"] == ["/etc/passwd"]
    assert ns.logs["deny"] == []  # short-circuited on not rp


def test_path_error_truncated_to_200(tmp_path):
    r = tg.testgen(_ns(tmp_path), {"path": "x" * 500 + "/nope"})
    assert r["err"] == "path not allowed or does not exist: " + ("x" * 200)


def test_denied_name(tmp_path):
    p = _src(tmp_path)
    ns = _ns(tmp_path, deny=lambda r: True)
    r = tg.testgen(ns, {"path": p})
    assert r["ok"] is False and "not allowed" in r["err"]
    assert ns.logs["deny"] == [os.path.realpath(p)]


def test_path_is_directory(tmp_path):
    d = tmp_path / "sub"
    d.mkdir()
    r = tg.testgen(_ns(tmp_path), {"path": str(d)})
    assert r["ok"] is False and "does not exist" in r["err"]


def test_missing_file(tmp_path):
    r = tg.testgen(_ns(tmp_path), {"path": str(tmp_path / "missing.py")})
    assert r["ok"] is False


def test_path_coerced_to_str(tmp_path):
    ns = _ns(tmp_path)
    tg.testgen(ns, {"path": 123})
    assert ns.logs["roots"] == ["123"]


def test_relative_path_normalized_by_roots_stub(tmp_path):
    _src(tmp_path)
    ns = _ns(tmp_path)
    r = tg.testgen(ns, {"path": "calc.py"})
    assert r["ok"] is True
    assert r["file"] == os.path.join(os.path.realpath(str(tmp_path)), "test_calc.py")


# ---- file read ----

def test_read_error(tmp_path, monkeypatch):
    p = _src(tmp_path)
    real_open = open

    def bad_open(f, *a, **k):
        if str(f) == os.path.realpath(p):
            raise PermissionError("boom " + "z" * 300)
        return real_open(f, *a, **k)

    monkeypatch.setattr("builtins.open", bad_open)
    r = tg.testgen(_ns(tmp_path), {"path": p})
    assert r["ok"] is False and r["err"].startswith("read: boom")
    assert len(r["err"]) == len("read: ") + 160


def test_source_truncated_to_20000_and_decoded_with_replace(tmp_path):
    p = tmp_path / "big.py"
    p.write_bytes(b"x = 1\n" * 5000 + b"\xff\xfe")
    ns = _ns(tmp_path)
    tg.testgen(ns, {"path": str(p)})
    prompt = ns.logs["llm"][0][0][1]["content"]
    body = prompt.split("\n\n", 1)[1]
    assert len(body) == 20000


# ---- out / overwrite / existing test detection ----

def test_default_out_name_and_create_flag(tmp_path):
    p = _src(tmp_path)
    ns = _ns(tmp_path)
    r = tg.testgen(ns, {"path": p})
    exp = os.path.join(os.path.realpath(str(tmp_path)), "test_calc.py")
    assert ns.logs["ok"] == [(exp, False)]
    assert r["file"] == exp and os.path.isfile(exp)


def test_explicit_out_uses_create_true(tmp_path):
    p = _src(tmp_path)
    out = str(tmp_path / "custom_test.py")
    ns = _ns(tmp_path)
    r = tg.testgen(ns, {"path": p, "out": out})
    assert ns.logs["ok"] == [(out, True)]
    assert r["file"] == os.path.realpath(out)


def test_out_rejected_when_fs_ok_none(tmp_path):
    p = _src(tmp_path)
    r = tg.testgen(_ns(tmp_path), {"path": p, "out": "/outside/t.py"})
    assert r == {"ok": False, "err": "out is not allowed"}


def test_out_equal_to_source_rejected(tmp_path):
    p = _src(tmp_path)
    ns = _ns(tmp_path, fs_ok=lambda p_, c: os.path.realpath(p))
    r = tg.testgen(ns, {"path": p, "out": p})
    assert r == {"ok": False, "err": "out is not allowed"}
    assert ns.logs["llm"] == []


def test_existing_output_blocks_without_overwrite(tmp_path):
    p = _src(tmp_path)
    existing = tmp_path / "test_calc.py"
    existing.write_text("old", encoding="utf-8")
    ns = _ns(tmp_path)
    r = tg.testgen(ns, {"path": p})
    assert r["ok"] is False
    assert r["err"].startswith("output already exists: ") and "overwrite=true" in r["err"]
    assert existing.read_text() == "old"
    assert ns.logs["llm"] == []


def test_overwrite_true_replaces(tmp_path):
    p = _src(tmp_path)
    existing = tmp_path / "test_calc.py"
    existing.write_text("old", encoding="utf-8")
    r = tg.testgen(_ns(tmp_path), {"path": p, "overwrite": 1})
    assert r["ok"] is True
    assert "def test_a" in existing.read_text()


# ---- regex extraction ----

@pytest.mark.parametrize("reply,expected", [
    ("```python\nimport calc\n```", "import calc"),
    ("text\n```\nimport calc\n```\ntail", "import calc"),
    ("```python\nimport calc\nx=1", "import calc\nx=1"),  # unterminated fence
    ("import calc\nx=2", "import calc\nx=2"),  # no fence
    ("```python\nfrom module import f\nimport module\n```", "from calc import f\nimport calc"),
])
def test_extraction(tmp_path, reply, expected):
    p = _src(tmp_path)
    r = tg.testgen(_ns(tmp_path, replies=[reply]), {"path": p})
    assert r["ok"] is True
    assert (tmp_path / "test_calc.py").read_text() == expected + "\n"


def test_extraction_escapes_module_name(tmp_path):
    p = _src(tmp_path, name="my-mod.py")
    tg.testgen(_ns(tmp_path, replies=["import module"]), {"path": p})
    assert (tmp_path / "test_my-mod.py").read_text() == "import my\\-mod\n"


# ---- llm_chat ----

def test_llm_called_with_prompt_and_timeout(tmp_path):
    p = _src(tmp_path)
    ns = _ns(tmp_path)
    tg.testgen(ns, {"path": p})
    msgs, tmo = ns.logs["llm"][0]
    assert tmo == 60
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert "'calc'" in msgs[1]["content"] and "from calc import" in msgs[1]["content"]
    assert "def f():" in msgs[1]["content"]


@pytest.mark.parametrize("reply", ["", {}, {"message": None}, {"message": {"content": None}}, "   \n"])
def test_llm_empty_response(tmp_path, reply):
    p = _src(tmp_path)
    ns = _ns(tmp_path, replies=[reply])
    r = tg.testgen(ns, {"path": p})
    assert r == {"ok": False, "err": "LLM did not return code"}
    assert ns.logs["exec"] == []
    assert not (tmp_path / "test_calc.py").exists()


def test_llm_raises(tmp_path):
    p = _src(tmp_path)
    r = tg.testgen(_ns(tmp_path, replies=[RuntimeError("net down " + "q" * 400)]), {"path": p})
    assert r["ok"] is False and r["err"].startswith("testgen: net down")
    assert len(r["err"]) == len("testgen: ") + 200


def test_write_failure_reported(tmp_path, monkeypatch):
    p = _src(tmp_path)

    def bad_replace(a, b):
        raise OSError("disk full")

    ns = _ns(tmp_path)
    ns.os = types.SimpleNamespace(**{k: getattr(os, k) for k in ("path", "getpid")}, replace=bad_replace)
    r = tg.testgen(ns, {"path": p})
    assert r["ok"] is False and "testgen: disk full" in r["err"]


def test_tmp_file_cleaned_via_replace(tmp_path):
    p = _src(tmp_path)
    tg.testgen(_ns(tmp_path), {"path": p})
    assert sorted(f.name for f in tmp_path.iterdir()) == sorted(["calc.py", "test_calc.py"])


# ---- invalid test file name ----

def test_invalid_test_file_name(tmp_path):
    p = _src(tmp_path)
    out = str(tmp_path / "bad name.py")
    ns = _ns(tmp_path)
    r = tg.testgen(ns, {"path": p, "out": out})
    assert r == {"ok": False, "err": "invalid test file name: bad name.py"}
    assert ns.logs["exec"] == []


def test_invalid_test_file_name_not_py(tmp_path):
    p = _src(tmp_path)
    r = tg.testgen(_ns(tmp_path), {"path": p, "out": str(tmp_path / "t.txt")})
    assert r["err"].startswith("invalid test file name: t.txt")


# ---- _testgen_exec branches / result shape ----

def test_success_shape(tmp_path):
    p = _src(tmp_path)
    ns = _ns(tmp_path)
    r = tg.testgen(ns, {"path": p})
    assert set(r) == {"ok", "file", "lines", "attempts", "sandbox", "fallback_reason", "run", "hint"}
    assert r["ok"] is True and r["attempts"] == 1 and r["sandbox"] is True
    assert r["fallback_reason"] is None
    assert r["lines"] == 4
    assert r["run"] == {"ok": True, "rc": 0, "out": "1 passed", "err": "", "engine": "sbx"}
    assert "hint" in r
    assert ns.logs["exec"] == [(os.path.realpath(p), r["file"], 120)]


def test_timeout_passed_through(tmp_path):
    p = _src(tmp_path)
    ns = _ns(tmp_path)
    tg.testgen(ns, {"path": p, "timeout": 7})
    assert ns.logs["exec"][0][2] == 7


def test_timeout_zero_defaults_120(tmp_path):
    p = _src(tmp_path)
    ns = _ns(tmp_path)
    tg.testgen(ns, {"path": p, "timeout": 0})
    assert ns.logs["exec"][0][2] == 120


def test_fallback_reason_when_no_sandbox(tmp_path):
    p = _src(tmp_path)
    ns = _ns(tmp_path, runs=[({"ok": True, "rc": 0, "out": "ok", "err": ""}, False, "no docker")])
    r = tg.testgen(ns, {"path": p})
    assert r["sandbox"] is False and r["fallback_reason"] == "no docker"
    assert r["run"]["engine"] is None


def test_failed_run_without_import_error_no_retry(tmp_path):
    p = _src(tmp_path)
    ns = _ns(tmp_path, runs=[({"ok": False, "rc": 1, "out": "1 failed", "err": "AssertionError"}, True, None)])
    r = tg.testgen(ns, {"path": p})
    assert r["ok"] is False and r["attempts"] == 1 and r["run"]["rc"] == 1
    assert len(ns.logs["llm"]) == 1 and len(ns.logs["exec"]) == 1


def test_output_tails_truncated(tmp_path):
    p = _src(tmp_path)
    run = {"ok": False, "rc": 1, "out": "A" * 5000 + "END", "err": "B" * 2000 + "ERR"}
    r = tg.testgen(_ns(tmp_path, runs=[(run, True, None)]), {"path": p})
    assert len(r["run"]["out"]) == 3000 and r["run"]["out"].endswith("END")
    assert len(r["run"]["err"]) == 1000 and r["run"]["err"].endswith("ERR")


def test_run_none_values_stringified(tmp_path):
    p = _src(tmp_path)
    r = tg.testgen(_ns(tmp_path, runs=[({"ok": False, "out": None, "err": None}, True, None)]), {"path": p})
    assert r["run"]["out"] == "" and r["run"]["err"] == ""


@pytest.mark.parametrize("marker", ["ModuleNotFoundError", "ImportError", "ERROR collecting"])
def test_retry_on_import_errors(tmp_path, marker):
    p = _src(tmp_path)
    fixed = "```python\nimport calc\n\ndef test_b():\n    pass\n```"
    runs = [({"ok": False, "rc": 2, "out": "", "err": marker + " x"}, True, None),
            ({"ok": True, "rc": 0, "out": "ok", "err": "", "engine": "e"}, False, "fb")]
    ns = _ns(tmp_path, replies=[GOOD, fixed], runs=runs)
    r = tg.testgen(ns, {"path": p})
    assert r["ok"] is True and r["attempts"] == 2
    assert r["sandbox"] is False and r["fallback_reason"] == "fb"
    assert r["lines"] == 4
    assert "test_b" in (tmp_path / "test_calc.py").read_text()
    assert len(ns.logs["llm"]) == 2 and len(ns.logs["exec"]) == 2
    fix_msgs = ns.logs["llm"][1][0]
    assert marker in fix_msgs[1]["content"] and "Modul: calc" in fix_msgs[1]["content"]


def test_retry_blob_uses_out_when_err_missing(tmp_path):
    p = _src(tmp_path)
    runs = [({"ok": False, "out": "ModuleNotFoundError: foo"}, True, None),
            ({"ok": True, "rc": 0}, True, None)]
    ns = _ns(tmp_path, replies=[GOOD, GOOD], runs=runs)
    r = tg.testgen(ns, {"path": p})
    assert r["attempts"] == 2


def test_retry_blob_truncated_to_last_2000(tmp_path):
    p = _src(tmp_path)
    runs = [({"ok": False, "out": "ImportError" + "z" * 5000, "err": ""}, True, None),
            ({"ok": False, "rc": 1}, True, None)]
    ns = _ns(tmp_path, replies=[GOOD, GOOD], runs=runs)
    tg.testgen(ns, {"path": p})
    user = ns.logs["llm"][1][0][1]["content"]
    err_part = user.split("Greska:\n", 1)[1].split("\n\nKod:", 1)[0]
    assert err_part == "z" * 2000


def test_retry_fix_empty_keeps_original(tmp_path):
    p = _src(tmp_path)
    runs = [({"ok": False, "err": "ImportError"}, True, None)]
    ns = _ns(tmp_path, replies=[GOOD, ""], runs=runs)
    r = tg.testgen(ns, {"path": p})
    assert r["ok"] is False and r["attempts"] == 1 and len(ns.logs["exec"]) == 1
    assert "test_a" in (tmp_path / "test_calc.py").read_text()


def test_retry_llm_exception_swallowed(tmp_path):
    p = _src(tmp_path)
    runs = [({"ok": False, "err": "ImportError"}, True, None)]
    ns = _ns(tmp_path, replies=[GOOD, RuntimeError("x")], runs=runs)
    r = tg.testgen(ns, {"path": p})
    assert r["ok"] is False and r["attempts"] == 1


def test_retry_only_once(tmp_path):
    p = _src(tmp_path)
    bad = {"ok": False, "err": "ImportError"}
    ns = _ns(tmp_path, replies=[GOOD, GOOD], runs=[(bad, True, None)])
    r = tg.testgen(ns, {"path": p})
    assert r["attempts"] == 2 and r["ok"] is False
    assert len(ns.logs["llm"]) == 2 and len(ns.logs["exec"]) == 2


def test_testgen_exec_raises_propagates(tmp_path):
    p = _src(tmp_path)
    with pytest.raises(RuntimeError):
        tg.testgen(_ns(tmp_path, runs=[RuntimeError("exec boom")]), {"path": p})


def test_retry_exec_exception_swallowed_after_fix(tmp_path):
    p = _src(tmp_path)
    runs = [({"ok": False, "err": "ImportError"}, True, None), RuntimeError("second")]
    ns = _ns(tmp_path, replies=[GOOD, GOOD], runs=runs)
    r = tg.testgen(ns, {"path": p})
    # exception inside the retry try-block is swallowed; attempts already incremented
    assert r["attempts"] == 2 and r["ok"] is False


# ---- wrapper ----

def test_wrapper_forwards_harness_module_and_args(monkeypatch):
    seen = []

    def fake(h, a):
        seen.append((h, a))
        return {"ok": True, "marker": 1}

    monkeypatch.setattr(g, "_testgen_core", fake)
    args = {"path": "x"}
    assert g._testgen(args) == {"ok": True, "marker": 1}
    assert seen == [(g, args)] and seen[0][1] is args


def test_wrapper_forwards_none(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_testgen_core", lambda h, a: seen.append(a) or {"ok": False})
    g._testgen(None)
    assert seen == [None]


def test_wrapper_core_is_extracted_function():
    assert g._testgen_core is tg.testgen


def test_harness_exposes_all_deps():
    for n in ("_fs_deny_name", "_fs_ok", "_nt_in_roots", "_re", "_testgen_exec", "llm_chat", "os"):
        assert hasattr(g, n), n


def test_wrapper_real_harness_rejects_empty_path():
    r = g._testgen({})
    assert r["ok"] is False and "path not allowed" in r["err"]
