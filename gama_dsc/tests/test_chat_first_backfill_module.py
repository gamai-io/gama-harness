"""Offline characterization tests for gama_chat_first_backfill.chat_first_backfill and harness wrapper g._chat_first_backfill."""
import json
import os
import re
import types

import gama_chat_first_backfill as m
import gama_harness as g

BODY = "Ovo je dugacak sadrzaj dokumenta. " * 5  # > 80 chars


def _h():
    return types.SimpleNamespace(
        _FILE_INTENT_RE=re.compile(r"\b(fajl|pdf|docx)\b", re.I), _re=re, json=json, os=os)


def _out(path, say="kratko", tool="fs_write", key="path"):
    return {"say": say, "trajectory": [{"tool": tool, "args": {key: str(path)}}]}


def test_non_dict_out_returned_as_is():
    assert m.chat_first_backfill(_h(), "x", None) is None
    assert m.chat_first_backfill(_h(), "x", "str") == "str"


def test_file_intent_skips(tmp_path):
    p = tmp_path / "a.md"
    p.write_text(BODY)
    out = _out(p)
    r = m.chat_first_backfill(_h(), "napravi mi pdf", out)
    assert r is out and out["say"] == "kratko" and "chat_first_backfill" not in out


def test_backfill_appends_content(tmp_path):
    p = tmp_path / "a.md"
    p.write_text(BODY)
    out = _out(p)
    r = m.chat_first_backfill(_h(), "pitanje", out)
    assert r is out
    assert out["chat_first_backfill"] == str(p)
    assert out["say"].startswith("kratko\n\n---\n**Sadržaj fajla `%s`:**\n\n" % p)
    assert out["say"].endswith(BODY.strip())


def test_say_rstripped_and_none_text(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text(BODY)
    out = _out(p, say="kratko  \n\n")
    m.chat_first_backfill(_h(), None, out)
    assert out["say"].startswith("kratko\n\n---")


def test_truncation_4500(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("x" * 9000)
    out = _out(p)
    m.chat_first_backfill(_h(), "q", out)
    assert out["say"].endswith("\n\n" + "x" * 4500)


def test_short_body_unchanged(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("short")
    out = _out(p)
    m.chat_first_backfill(_h(), "q", out)
    assert out["say"] == "kratko" and "chat_first_backfill" not in out


def test_body_already_in_say(tmp_path):
    p = tmp_path / "a.md"
    p.write_text(BODY)
    out = _out(p, say="pre " + BODY.strip()[:200] + " post")
    before = out["say"]
    m.chat_first_backfill(_h(), "q", out)
    assert out["say"] == before and "chat_first_backfill" not in out


def test_missing_file_and_no_path(tmp_path):
    out = _out(tmp_path / "nope.md")
    m.chat_first_backfill(_h(), "q", out)
    assert out["say"] == "kratko"
    out2 = {"say": "s", "trajectory": [{"tool": "other", "args": {"path": "/x"}}]}
    m.chat_first_backfill(_h(), "q", out2)
    assert out2 == {"say": "s", "trajectory": [{"tool": "other", "args": {"path": "/x"}}]}
    assert m.chat_first_backfill(_h(), "q", {"say": "s"}) == {"say": "s"}


def test_arg_key_variants_and_name_key(tmp_path):
    p = tmp_path / "a.md"
    p.write_text(BODY)
    for key in ("file", "out"):
        out = _out(p, key=key)
        m.chat_first_backfill(_h(), "q", out)
        assert out["chat_first_backfill"] == str(p)
    out = {"say": "s", "trajectory": [{"name": "write_file", "args": {"path": str(p)}}]}
    m.chat_first_backfill(_h(), "q", out)
    assert out["chat_first_backfill"] == str(p)


def test_args_json_string(tmp_path):
    p = tmp_path / "a.md"
    p.write_text(BODY)
    out = {"say": "s", "trajectory": [{"tool": "make_doc", "args": json.dumps({"path": str(p)})}]}
    m.chat_first_backfill(_h(), "q", out)
    assert out["chat_first_backfill"] == str(p)


def test_bad_json_args_falls_back_to_blob_regex(tmp_path):
    p = tmp_path / "a.md"
    p.write_text(BODY)
    out = {"say": "s", "trajectory": [{"tool": "make_pdf", "args": "not json", "result": "saved " + str(p)}]}
    m.chat_first_backfill(_h(), "q", out)
    assert out["chat_first_backfill"] == str(p)


def test_last_matching_tool_wins(tmp_path):
    a, b = tmp_path / "a.md", tmp_path / "b.md"
    a.write_text("A" * 100)
    b.write_text("B" * 100)
    out = {"say": "s", "trajectory": [
        {"tool": "fs_write", "args": {"path": str(a)}},
        {"tool": "fs_write", "args": {"path": str(b)}},
        {"tool": "other", "args": {}}]}
    m.chat_first_backfill(_h(), "q", out)
    assert out["chat_first_backfill"] == str(b)


def test_none_items_and_empty_trajectory():
    out = {"say": "s", "trajectory": [None]}
    assert m.chat_first_backfill(_h(), "q", out) == {"say": "s", "trajectory": [None]}
    assert m.chat_first_backfill(_h(), "q", {"trajectory": None}) == {"trajectory": None}


def test_unreadable_docx_and_pdf_yield_unchanged(tmp_path):
    for name in ("a.docx", "a.pdf"):
        p = tmp_path / name
        p.write_bytes(b"garbage")
        out = _out(p)
        m.chat_first_backfill(_h(), "q", out)
        assert out["say"] == "kratko" and "chat_first_backfill" not in out


def test_errors_swallowed():
    out = {"say": "s", "trajectory": 5}  # reversed(int) -> TypeError, swallowed
    assert m.chat_first_backfill(_h(), "q", out) is out
    broken = types.SimpleNamespace(_FILE_INTENT_RE=None, _re=re, json=json, os=os)
    out = {"say": "s"}
    assert m.chat_first_backfill(broken, "q", out) is out


def test_harness_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(h, text, out):
        seen["a"] = (h, text, out)
        return "R"

    monkeypatch.setattr(g, "_chat_first_backfill_core", fake)
    assert g._chat_first_backfill("t", {"o": 1}) == "R"
    assert seen["a"][0] is g and seen["a"][1:] == ("t", {"o": 1})


def test_harness_wrapper_real(tmp_path):
    p = tmp_path / "a.md"
    p.write_text(BODY)
    out = _out(p)
    assert g._chat_first_backfill("q", out) is out
    assert out["chat_first_backfill"] == str(p)
