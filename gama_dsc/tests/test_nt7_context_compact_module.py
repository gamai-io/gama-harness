"""Offline characterization tests for gama_nt7_context_compact.nt7_context_compact and harness wrapper g._nt7_context_compact."""
import json
import os
import re
import threading
import time
import types

import gama_harness as g
import gama_nt7_context_compact as mod

DEC_RE = re.compile(r"(odluka|decision|pravilo|rule)", re.I)
FILE_RE = re.compile(r"[\w./-]+\.(?:py|md|json)")


def _ns(tmp_path, **over):
    h = types.SimpleNamespace(
        SESSIONS={},
        SESSIONS_LOCK=threading.Lock(),
        SESSION_FILE=str(tmp_path / "sessions.json"),
        _CTX_DECISION_RE=DEC_RE,
        _CTX_DIR=str(tmp_path / "ctx"),
        _CTX_FILE_RE=FILE_RE,
        _TODO_FILE=str(tmp_path / "todo.json"),
        _ctx_txt=lambda c: c if isinstance(c, str) else str(c or ""),
        _cur_sid_now=lambda: "cur",
        _re=re,
        json=json,
        os=os,
        time=time,
    )
    for k, v in over.items():
        setattr(h, k, v)
    return h


def _read(r):
    with open(r["path"], encoding="utf-8") as f:
        return f.read()


def test_non_dict_args_use_current_sid(tmp_path):
    h = _ns(tmp_path)
    r = mod.nt7_context_compact(h, None)
    assert r["ok"] is True and r["sid"] == "cur"
    assert r["messages"] == 0
    assert r["counts"] == {"decisions": 0, "files": 0, "todos": 0}
    assert r["path"] == os.path.join(h._CTX_DIR, "cur.md")
    assert not os.path.exists(r["path"] + ".tmp")


def test_sid_fallbacks(tmp_path):
    def boom():
        raise RuntimeError("x")

    assert mod.nt7_context_compact(_ns(tmp_path, _cur_sid_now=boom), {})["sid"] == "default"
    assert mod.nt7_context_compact(_ns(tmp_path, _cur_sid_now=lambda: None), {})["sid"] == "default"
    r = mod.nt7_context_compact(_ns(tmp_path), {"sid": "  abc  "})
    assert r["sid"] == "abc"
    r = mod.nt7_context_compact(_ns(tmp_path), {"sid": "s" * 300})
    assert len(r["sid"]) == 120


def test_safe_filename(tmp_path):
    r = mod.nt7_context_compact(_ns(tmp_path), {"sid": "a/b c:d"})
    assert os.path.basename(r["path"]) == "a_b_c_d.md"
    r = mod.nt7_context_compact(_ns(tmp_path), {"sid": "///"})
    assert os.path.basename(r["path"]) == "default.md"


def test_memory_session_decisions_files(tmp_path):
    h = _ns(tmp_path)
    h.SESSIONS["s1"] = [
        {"role": "user", "content": "- Odluka: koristi gama_x.py za tool\nshort odluka\nplain text"},
        {"role": "assistant", "content": "Odluka: koristi gama_x.py za tool\nvidi a/b.md i gama_x.py"},
    ]
    r = mod.nt7_context_compact(h, {"sid": "s1"})
    assert r["messages"] == 2
    assert r["summary"]["decisions"] == ["Odluka: koristi gama_x.py za tool", "short odluka"]
    assert r["summary"]["files"] == ["gama_x.py", "a/b.md"]
    assert r["counts"] == {"decisions": 2, "files": 2, "todos": 0}
    md = _read(r)
    assert "# Kontekst (compact) — s1" in md
    assert "- (nema)" in md
    assert "- **user:**" in md and "- **assistant:**" in md
    assert md.endswith("\n") and r["chars"] == len(md)
    assert r["truncated"] is False
    # source messages are copied, not mutated
    assert h.SESSIONS["s1"][0]["role"] == "user"


def test_session_file_fallback_filters_non_dicts(tmp_path):
    h = _ns(tmp_path)
    (tmp_path / "sessions.json").write_text(json.dumps({"s2": [{"role": "user", "content": "hi"}, "bad", 3]}))
    r = mod.nt7_context_compact(h, {"sid": "s2"})
    assert r["messages"] == 1
    r = mod.nt7_context_compact(h, {"sid": "missing"})
    assert r["messages"] == 0
    md = _read(r)
    assert "(nema izdvojenih odluka)" in md and "(nema pomenutih fajlova)" in md


def test_session_file_corrupt_is_ignored(tmp_path):
    (tmp_path / "sessions.json").write_text("{not json")
    r = mod.nt7_context_compact(_ns(tmp_path), {"sid": "x"})
    assert r["ok"] is True and r["messages"] == 0


def test_keep_messages_and_clamps(tmp_path):
    h = _ns(tmp_path)
    h.SESSIONS["s"] = [{"role": "user", "content": "m%d" % i} for i in range(30)]
    assert mod.nt7_context_compact(h, {"sid": "s"})["messages"] == 20
    assert mod.nt7_context_compact(h, {"sid": "s", "keep_messages": 1})["messages"] == 4
    assert mod.nt7_context_compact(h, {"sid": "s", "keep_messages": 999})["messages"] == 30
    assert mod.nt7_context_compact(h, {"sid": "s", "keep_messages": "zz"})["messages"] == 20
    r = mod.nt7_context_compact(h, {"sid": "s", "keep_messages": 5})
    assert "m29" in _read(r) and "m24" not in _read(r)


def test_keep_files_limit_and_invalid(tmp_path):
    h = _ns(tmp_path)
    h.SESSIONS["s"] = [{"role": "user", "content": " ".join("f%d.py" % i for i in range(20))}]
    assert len(mod.nt7_context_compact(h, {"sid": "s"})["summary"]["files"]) == 12
    assert len(mod.nt7_context_compact(h, {"sid": "s", "keep_files": 3})["summary"]["files"]) == 3
    assert len(mod.nt7_context_compact(h, {"sid": "s", "keep_files": 0})["summary"]["files"]) == 12
    assert len(mod.nt7_context_compact(h, {"sid": "s", "keep_files": "x"})["summary"]["files"]) == 12
    assert len(mod.nt7_context_compact(h, {"sid": "s", "keep_files": 500})["summary"]["files"]) == 20


def test_decisions_capped_at_12_and_300_chars(tmp_path):
    h = _ns(tmp_path)
    lines = ["odluka %02d " % i + "x" * 5 for i in range(20)]
    lines.append("odluka long " + "y" * 400)
    h.SESSIONS["s"] = [{"role": "user", "content": "\n".join(lines)}]
    r = mod.nt7_context_compact(h, {"sid": "s"})
    assert r["counts"]["decisions"] == 12
    r2 = mod.nt7_context_compact(h, {"sid": "s"})
    assert r2["summary"]["decisions"] == r["summary"]["decisions"]
    h.SESSIONS["t"] = [{"role": "user", "content": "odluka long " + "y" * 400}]
    assert len(mod.nt7_context_compact(h, {"sid": "t"})["summary"]["decisions"][0]) == 300


def test_todos_read(tmp_path):
    h = _ns(tmp_path)
    (tmp_path / "todo.json").write_text(json.dumps({
        "s": {"items": [{"text": "a", "status": "open", "x": 1}, {"text": "b", "status": "done"}]},
        "o": {"items": [{"text": "z", "status": "open"}]}}))
    r = mod.nt7_context_compact(h, {"sid": "s"})
    assert r["summary"]["todos"] == [{"text": "a", "status": "open"}, {"text": "b", "status": "done"}]
    assert r["counts"]["todos"] == 2
    md = _read(r)
    assert "- [open] a" in md and "- [done] b" in md


def test_todos_capped_and_errors_ignored(tmp_path):
    h = _ns(tmp_path)
    (tmp_path / "todo.json").write_text(json.dumps(
        {"s": {"items": [{"text": str(i), "status": "o"} for i in range(100)]}}))
    assert mod.nt7_context_compact(h, {"sid": "s"})["counts"]["todos"] == 60
    assert mod.nt7_context_compact(h, {"sid": "other"})["counts"]["todos"] == 0
    (tmp_path / "todo.json").write_text("garbage")
    assert mod.nt7_context_compact(h, {"sid": "s"})["counts"]["todos"] == 0
    (tmp_path / "todo.json").write_text(json.dumps({"s": {"items": ["notdict"]}}))
    assert mod.nt7_context_compact(h, {"sid": "s"})["counts"]["todos"] == 0


def test_message_truncation_700(tmp_path):
    h = _ns(tmp_path)
    h.SESSIONS["s"] = [{"role": "user", "content": "a  b\n" + "z" * 800}]
    md = _read(mod.nt7_context_compact(h, {"sid": "s", "max_chars": 40000}))
    assert "- **user:** a b z" in md
    assert "…" in md


def test_missing_role_is_question_mark(tmp_path):
    h = _ns(tmp_path)
    h.SESSIONS["s"] = [{"content": "hello"}]
    assert "- **?:** hello" in _read(mod.nt7_context_compact(h, {"sid": "s"}))


def test_max_chars_truncation_and_clamp(tmp_path):
    h = _ns(tmp_path)
    h.SESSIONS["s"] = [{"role": "user", "content": "w" * 600} for _ in range(20)]
    r = mod.nt7_context_compact(h, {"sid": "s", "max_chars": 10})  # clamped to 500
    assert r["truncated"] is True
    md = _read(r)
    assert "…[skraceno na 500 znakova]" in md
    assert r["chars"] == len(md)
    r = mod.nt7_context_compact(h, {"sid": "s", "max_chars": "bad"})
    assert "12000" in _read(r) or r["chars"] <= 12000 + 60


def test_file_permissions(tmp_path):
    r = mod.nt7_context_compact(_ns(tmp_path), {"sid": "p"})
    assert oct(os.stat(r["path"]).st_mode & 0o777) == "0o600"
    assert oct(os.stat(os.path.dirname(r["path"])).st_mode & 0o777) == "0o700"


def test_write_error_shape(tmp_path):
    blocker = tmp_path / "blocked"
    blocker.write_text("file")
    h = _ns(tmp_path, _CTX_DIR=str(blocker))
    r = mod.nt7_context_compact(h, {"sid": "e"})
    assert r["ok"] is False and r["sid"] == "e"
    assert r["err"].startswith("context write: ")
    assert set(r) == {"ok", "sid", "err"}


def test_lock_error_falls_back_to_file(tmp_path):
    class BadLock:
        def __enter__(self):
            raise RuntimeError("lock")

        def __exit__(self, *a):
            return False

    h = _ns(tmp_path, SESSIONS_LOCK=BadLock())
    (tmp_path / "sessions.json").write_text(json.dumps({"s": [{"role": "user", "content": "from file"}]}))
    r = mod.nt7_context_compact(h, {"sid": "s"})
    assert r["messages"] == 1 and "from file" in _read(r)


def test_result_shape_keys(tmp_path):
    r = mod.nt7_context_compact(_ns(tmp_path), {"sid": "k"})
    assert set(r) == {"ok", "sid", "path", "chars", "truncated", "messages", "summary", "counts"}
    assert set(r["summary"]) == {"decisions", "files", "todos"}


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"], seen["a"] = harness, args
        return {"ok": True, "fwd": 1}

    monkeypatch.setattr(g, "_nt7_context_compact_core", fake)
    a = {"sid": "q"}
    assert g._nt7_context_compact(a) == {"ok": True, "fwd": 1}
    assert seen["h"] is g and seen["a"] is a


def test_wrapper_live_harness_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "_CTX_DIR", str(tmp_path / "ctx"))
    monkeypatch.setattr(g, "_TODO_FILE", str(tmp_path / "todo.json"))
    monkeypatch.setattr(g, "SESSION_FILE", str(tmp_path / "s.json"))
    r = g._nt7_context_compact({"sid": "wrap-live-test-sid"})
    assert r["ok"] is True and r["sid"] == "wrap-live-test-sid"
    assert r["path"].startswith(str(tmp_path / "ctx"))
