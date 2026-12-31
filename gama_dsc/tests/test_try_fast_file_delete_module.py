"""Offline characterization tests for gama_try_fast_file_delete and its wrapper."""

import inspect
import os
import re
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gama_try_fast_file_delete as M  # noqa: E402


def make_h(workdir, *, fs_ok=lambda path, create=False: True,
           owner_active=lambda: False, exec_tool=None, log=None, os_proxy=None):
    calls = {"exec": [], "logs": []}

    def run(name, args):
        calls["exec"].append((name, args))
        return {"ok": True} if exec_tool is None else exec_tool(name, args)

    h = types.SimpleNamespace(
        WORKDIR=str(workdir),
        _fs_ok=fs_ok,
        _owner_active=owner_active,
        _re=re,
        exec_tool=run,
        log=(lambda message: calls["logs"].append(message)) if log is None else log,
        os=os if os_proxy is None else os_proxy,
        calls=calls,
    )
    return h


def test_intent_regex_positive_negative_verbs_and_unicode(tmp_path):
    p = tmp_path / "intent.txt"
    p.write_text("x", encoding="utf-8")
    h = make_h(tmp_path)

    for verb in ("obrisi", "obriši", "ukloni", "izbrisi", "rm"):
        assert M.try_fast_file_delete(h, "%s file %s" % (verb, p)) is not None
        p.write_text("x", encoding="utf-8")
    assert M.try_fast_file_delete(h, "delete file %s" % p) is None
    assert M.try_fast_file_delete(h, "obrisi file %s pošto ne treba" % p) is not None
    assert M.try_fast_file_delete(h, "obriši file %s više" % p) is not None
    assert M.try_fast_file_delete(h, "obrisi file %s -rf" % p) is None
    assert M.try_fast_file_delete(h, "obrisi file %s*" % p) is None


@pytest.mark.parametrize("text", [
    "obrisi file relative.txt",
    "obrisi file 'relative.txt'",
    "obrisi file \"relative.txt\"",
])
def test_relative_and_quoted_relative_paths_are_not_extracted(tmp_path, text):
    assert M.try_fast_file_delete(make_h(tmp_path), text) is None


def test_absolute_path_extraction_and_quote_character_behavior(tmp_path):
    p = tmp_path / "quoted.txt"
    p.write_text("abc", encoding="utf-8")

    def delete(name, args):
        os.unlink(args["path"])
        return {"ok": True}

    h = make_h(tmp_path, exec_tool=delete)

    # The unquoted absolute path is extracted exactly and deleted.
    result = M.try_fast_file_delete(h, "obrisi file %s" % p)
    assert result["ok"] is True
    assert h.calls["exec"] == [("fs_delete", {"path": str(p)})]

    # A quote immediately after the path is not accepted by the anchored regex.
    p.write_text("abc", encoding="utf-8")
    assert M.try_fast_file_delete(h, 'obrisi file "%s"' % p) is None
    assert p.exists()


def test_workdir_join_is_not_performed_but_workdir_absolute_path_is_safe(tmp_path):
    p = tmp_path / "workdir.txt"
    p.write_text("work", encoding="utf-8")

    def delete(name, args):
        os.unlink(args["path"])
        return {"ok": True}

    h = make_h(tmp_path, exec_tool=delete)

    assert M.try_fast_file_delete(h, "obrisi file workdir.txt") is None
    result = M.try_fast_file_delete(h, "obrisi file %s" % p)
    assert result["ok"] is True and not p.exists()


def test_owner_gate_rejects_outside_safe_roots(tmp_path):
    outside = "/var/tmp/gama-delete-characterization/item.txt"
    h = make_h(tmp_path, owner_active=lambda: False)
    assert M.try_fast_file_delete(h, "obrisi file %s" % outside) is None

    owner = make_h(tmp_path, owner_active=lambda: True)
    # The gate passes, then the missing-file result is deterministic and does not touch disk.
    result = M.try_fast_file_delete(owner, "obrisi file %s" % outside)
    assert result["ok"] is True and result["trajectory"][0]["args"]["path"] == outside


@pytest.mark.parametrize("fs_result", [False, None, ""])
def test_fs_ok_gate_returns_none(tmp_path, fs_result):
    p = tmp_path / "blocked.txt"
    p.write_text("x", encoding="utf-8")
    h = make_h(tmp_path, fs_ok=lambda path, create=False: fs_result)
    assert M.try_fast_file_delete(h, "obrisi file %s" % p) is None
    assert p.exists()
    assert h.calls["exec"] == []


def test_fs_ok_exception_is_outer_error_and_logged(tmp_path):
    p = tmp_path / "fs-error.txt"
    p.write_text("x", encoding="utf-8")

    def boom(path, create=False):
        raise RuntimeError("fs gate exploded")

    h = make_h(tmp_path, fs_ok=boom)
    assert M.try_fast_file_delete(h, "obrisi file %s" % p) is None
    assert h.calls["logs"] == ["FILE_DELETE_FAST_V1 greska: fs gate exploded"]


@pytest.mark.parametrize("tool_result", [
    {"ok": False, "err": "denied"},
    {"ok": 0, "err": "zero"},
    "bad-shape",
    None,
])
def test_exec_tool_result_shapes_are_rejected(tmp_path, tool_result):
    p = tmp_path / "result.txt"
    p.write_text("123", encoding="utf-8")
    h = make_h(tmp_path, exec_tool=lambda name, args: tool_result)
    result = M.try_fast_file_delete(h, "obrisi file %s" % p)
    if isinstance(tool_result, dict):
        error_text = tool_result.get("err") or tool_result
    elif tool_result is None:
        error_text = tool_result
    else:
        # Truthy non-dicts fail at (_dr or {}).get(...) and hit the outer guard.
        assert result is None
        assert p.exists()
        return
    assert result == {
        "ok": False, "engine": "file_io", "fastpath": "file_delete", "steps": 1,
        "say": "Brisanje je odbijeno: %s" % str(error_text)[:300],
        "trajectory": [{"tool": "fs_delete", "args": {"path": str(p)}, "ok": False}],
    }
    assert p.exists()


def test_exec_tool_exception_is_converted_to_failure_result(tmp_path):
    p = tmp_path / "tool-error.txt"
    p.write_text("123", encoding="utf-8")
    h = make_h(tmp_path, exec_tool=lambda name, args: (_ for _ in ()).throw(RuntimeError("tool exploded")))
    result = M.try_fast_file_delete(h, "obrisi file %s" % p)
    assert result["ok"] is False
    assert result["say"] == "Brisanje je odbijeno: tool exploded"
    assert result["trajectory"] == [{"tool": "fs_delete", "args": {"path": str(p)}, "ok": False}]


def test_missing_file_result_shape_and_no_exec(tmp_path):
    p = tmp_path / "missing.txt"
    h = make_h(tmp_path)
    result = M.try_fast_file_delete(h, "obrisi file %s" % p)
    assert result == {
        "ok": True, "engine": "file_io", "fastpath": "file_delete", "steps": 1,
        "say": "File `%s` does not exist (checked on disk) — nothing to delete." % p,
        "trajectory": [{"tool": "fs_delete", "args": {"path": str(p)}, "ok": True}],
    }
    assert h.calls["exec"] == []


def test_success_result_verification_and_logging(tmp_path):
    p = tmp_path / "success.txt"
    p.write_bytes(b"hello")

    def delete(name, args):
        os.unlink(args["path"])
        return {"ok": True, "out": "ignored"}

    h = make_h(tmp_path, exec_tool=delete)
    result = M.try_fast_file_delete(h, "obrisi file %s" % p)
    assert result == {
        "ok": True, "engine": "file_io", "fastpath": "file_delete", "steps": 1,
        "verified": True,
        "say": "Fajl obrisan i provjereno da ga nema.\n\n- **Putanja:** `%s`\n- **Bilo:** 5 B\n"
                "- **Provjera:** `os.path.exists` → False" % p,
        "trajectory": [{"tool": "fs_delete", "args": {"path": str(p)}, "ok": True}],
    }
    assert h.calls["logs"] == ["FILE_DELETE_FAST_V1 %s (5 B) gone=True" % p]


def test_result_is_false_when_exec_says_ok_but_file_remains(tmp_path):
    p = tmp_path / "stuck.txt"
    p.write_bytes(b"x")
    h = make_h(tmp_path)
    result = M.try_fast_file_delete(h, "obrisi file %s" % p)
    assert result["ok"] is False and result["verified"] is False
    assert result["trajectory"][-1]["ok"] is False
    assert h.calls["logs"] == ["FILE_DELETE_FAST_V1 %s (1 B) gone=False" % p]


def test_outer_exception_from_os_proxy_returns_none_and_logs(tmp_path):
    p = tmp_path / "proxy-error.txt"
    p.write_bytes(b"x")
    path_proxy = types.SimpleNamespace(isfile=os.path.isfile, getsize=lambda path: 1 / 0,
                                       exists=os.path.exists)
    proxy = types.SimpleNamespace(path=path_proxy)
    h = make_h(tmp_path, os_proxy=proxy)
    assert M.try_fast_file_delete(h, "obrisi file %s" % p) is None
    assert h.calls["logs"] == ["FILE_DELETE_FAST_V1 greska: division by zero"]


def test_harness_wrapper_forwards(monkeypatch):
    import gama_harness as harness

    if (harness.__name__ != "gama_harness" or
            harness.try_fast_file_delete.__module__ != "gama_harness" or
            "try_fast_file_delete_core" not in inspect.getsource(harness.try_fast_file_delete)):
        pytest.skip("external-profile fastpath overrides the harness wrapper")
    source = inspect.getsource(harness.try_fast_file_delete)
    seen = []

    def fake(core_harness, text):
        seen.append((core_harness, text))
        return {"ok": "forwarded"}

    monkeypatch.setattr(harness, "try_fast_file_delete_core", fake)
    assert harness.try_fast_file_delete("obrisi file /tmp/x.txt") == {"ok": "forwarded"}
    assert seen == [(harness, "obrisi file /tmp/x.txt")]
