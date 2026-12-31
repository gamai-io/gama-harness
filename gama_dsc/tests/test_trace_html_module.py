"""Offline characterization tests for gama_trace_html.trace_html and its harness wrapper."""
import collections
import html
import os
import re
import types

import gama_harness as g
import gama_trace_html as m


def _harness(tmp_path, log_text="", sessions=None):
    log_path = tmp_path / "trace.log"
    log_path.write_text(log_text, encoding="utf-8")
    live = {} if sessions is None else sessions

    def sess_deque(sid):
        return live.setdefault(sid, collections.deque())

    return types.SimpleNamespace(
        LOG_PATH=str(log_path),
        _re=re,
        _sess_deque=sess_deque,
        os=os,
    ), log_path, live


def test_missing_empty_known_and_unicode_sid_shapes(tmp_path):
    sid = "s&<ž>"
    h, _, sessions = _harness(
        tmp_path,
        "2026-12-31 10:11:12,345 INFO sid=%s hello <world>\n" % sid,
        {sid: collections.deque([{"role": "user", "content": "č <x>"}])},
    )

    missing = m.trace_html(h, "not-present")
    empty = m.trace_html(h, "")
    known = m.trace_html(h, sid)

    assert isinstance(missing, str) and isinstance(empty, str) and isinstance(known, str)
    assert "Timeline (0)" in missing
    assert "Timeline (0)" in empty
    assert "Timeline (1)" in known
    assert "Trace %s" % html.escape(sid) in known
    assert html.escape(sid) in known
    assert "č &lt;x&gt;" in known
    assert sessions[sid]


def test_missing_and_empty_log_files(tmp_path):
    h, log_path, _ = _harness(tmp_path, "")
    assert "Timeline (0)" in m.trace_html(h, "sid")

    log_path.unlink()
    result = m.trace_html(h, "sid")
    assert isinstance(result, str)
    assert "(nema zapisa)" in result
    assert "Timeline (0)" in result


def test_regex_categories_escaping_and_message_truncation(tmp_path):
    sid = "sid-1"
    long_message = "<unsafe>&" + ("x" * 300)
    log = "\n".join([
        "not a trace line sid-1",
        "2026-12-31 10:00:01,001 INFO sid-1 STEP tool <x>",
        "2026-12-31 10:00:02,002 INFO sid-1 LLM_CALL answer",
        "2026-12-31 10:00:03,003 INFO sid-1 FASTPATH branch",
        "2026-12-31 10:00:04,004 INFO sid-1 GATE checked",
        "2026-12-31 10:00:05,005 INFO sid-1 COST 42",
        "2026-12-31 10:00:06,006 ERROR sid-1 failed <bad>",
        "2026-12-31 10:00:07,007 INFO sid-1 " + long_message,
        "2026-12-31T10:00:08,008 INFO sid-1 wrong date separator",
    ]) + "\n"
    h, _, _ = _harness(tmp_path, log)

    result = m.trace_html(h, sid)

    assert "Timeline (7)" in result
    assert "10:00:01,001" in result
    assert "<span class='k tool'>tool</span>" in result
    assert "<span class='k llm'>llm</span>" in result
    assert result.count("<span class='k fast'>fast</span>") == 3
    assert "<span class='k err'>err</span>" in result
    assert "&lt;bad&gt;" in result
    assert "&lt;unsafe&gt;&amp;" in result
    assert "x" * 260 not in result
    assert "sid-1 &lt;unsafe&gt;&amp;" + ("x" * 245) in result
    assert "wrong date separator" not in result
    assert "<world>" not in result


def test_deque_uses_last_eight_and_truncates_content(tmp_path):
    sid = "sid"
    messages = collections.deque(
        {"role": "user" if i % 2 == 0 else "assistant", "content": "m%d" % i}
        for i in range(10)
    )
    messages.append({"role": "assistant", "content": "<" + ("z" * 1600) + ">"})
    h, _, _ = _harness(tmp_path, "", {sid: messages})

    result = m.trace_html(h, sid)

    assert "m0" not in result and "m1" not in result and "m2" not in result
    for i in range(3, 10):
        assert "m%d" % i in result
    assert "&lt;" + ("z" * 1499) in result
    assert "z" * 1500 not in result
    assert "Korisnik" in result and "Harness" in result


def test_large_log_file_keeps_matching_rows(tmp_path):
    sid = "bulk"
    lines = ["2026-12-31 10:00:%02d,000 INFO other ignored\n" % (i % 60) for i in range(1200)]
    lines.extend("2026-12-31 10:01:%02d,000 INFO %s row%d\n" % (i % 60, sid, i) for i in range(1200))
    h, _, _ = _harness(tmp_path, "".join(lines))

    result = m.trace_html(h, sid)

    assert "Timeline (1200)" in result
    assert "row0" in result and "row1199" in result


def test_error_paths_are_swallowed(tmp_path, monkeypatch):
    h, log_path, _ = _harness(tmp_path, "2026-12-31 10:00:00,000 INFO sid ok\n")

    class BrokenRegex:
        @staticmethod
        def match(*args):
            raise RuntimeError("regex failed")

    h._re = BrokenRegex
    assert "Timeline (0)" in m.trace_html(h, "sid")

    def fail_open(*args, **kwargs):
        raise OSError("read failed")

    monkeypatch.setattr("builtins.open", fail_open)
    assert "Timeline (0)" in m.trace_html(h, "sid")

    h._sess_deque = lambda sid: (_ for _ in ()).throw(RuntimeError("session failed"))
    assert "(nema poruka)" in m.trace_html(h, "sid")
    assert os.path.exists(log_path)


def test_wrapper_forwards_string_dict_and_none_shapes(monkeypatch):
    seen = []

    for value in ("html", {"ok": True}, None):
        monkeypatch.setattr(g, "_trace_html_core", lambda harness, sid, value=value: seen.append((harness, sid)) or value)
        assert g._trace_html("sid-č") is value

    assert seen == [(g, "sid-č"), (g, "sid-č"), (g, "sid-č")]
