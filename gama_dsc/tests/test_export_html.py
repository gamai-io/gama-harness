"""Offline tests for standalone safe HTML session export."""
import html as _html
import json
import os
import sys
import time

import pytest

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import gama_export_html as gx  # noqa: E402

XSS_SCRIPT = "<script>alert(1)</script>"
XSS_ATTR = '"><img src=x onerror=1>'


def _export(**kw):
    ex = {
        "ok": True,
        "sid": "sid-1",
        "v": 2,
        "meta": {"title": "Demo", "ts": 1700000000, "n": 3, "exported_at": 1700000000},
        "messages": [
            {"role": "user", "content": "hello", "ts": 1700000001},
            {"role": "assistant", "content": "hi there", "ts": 1700000002, "model": "m-1"},
            {"role": "system", "content": "sys note"},
        ],
    }
    ex.update(kw)
    return ex


def _assert_valid_doc(doc):
    assert doc.startswith("<!DOCTYPE html><html lang=\"en\"><head>")
    assert doc.endswith("</main></body></html>")
    assert doc.count("<section") == doc.count("</section>")
    assert doc.count("<div") == doc.count("</div>")
    assert "http://" not in doc and "https://" not in doc
    assert "<script" not in doc.lower()
    assert "</script" not in doc.lower()
    assert "url(" not in doc.lower()


def test_basic_result_shape_and_document():
    ex = _export()
    res = gx.export_html(ex)
    assert res["ok"] is True
    assert res["sid"] == "sid-1"
    assert res["format"] == "html"
    assert res["meta"] == ex["meta"]
    doc = res["html"]
    assert res["chars"] == len(doc)
    _assert_valid_doc(doc)
    assert '<meta charset="utf-8">' in doc
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in doc
    assert ('<meta http-equiv="Content-Security-Policy" '
            'content="default-src \'none\'; style-src \'unsafe-inline\'">') in doc
    assert "<title>Demo</title>" in doc
    assert 'class="sid">sid-1</span>' in doc
    assert "3 messages" in doc
    assert "pre-wrap" in doc


def test_script_count_zero_and_csp():
    res = gx.export_html(_export())
    doc = res["html"]
    assert doc.lower().count("<script") == 0
    assert doc.lower().count("</script") == 0
    assert "Content-Security-Policy" in doc
    assert "default-src 'none'; style-src 'unsafe-inline'" in doc


def test_xss_title_sid_content_escaped():
    ex = _export(
        sid=XSS_ATTR,
        meta={"title": XSS_SCRIPT, "exported_at": 1700000000, "n": 1},
        messages=[
            {"role": "user", "content": XSS_SCRIPT + "\n" + XSS_ATTR,
             "ts": XSS_ATTR, "model": XSS_SCRIPT},
        ],
    )
    res = gx.export_html(ex, title=XSS_SCRIPT)
    assert res["ok"] is True
    doc = res["html"]
    _assert_valid_doc(doc)
    assert XSS_SCRIPT not in doc
    assert XSS_ATTR not in doc
    assert "<img" not in doc.lower()
    assert "<script" not in doc.lower()
    assert _html.escape(XSS_SCRIPT, quote=True) in doc
    assert _html.escape(XSS_ATTR, quote=True) in doc
    # Escaped attribute values cannot break out of attributes
    assert 'data-ts="' + _html.escape(XSS_ATTR, quote=True) + '"' in doc
    assert 'class="sid">' + _html.escape(XSS_ATTR, quote=True) + "</span>" in doc


def test_newlines_preserved_and_no_markdown_conversion():
    content = "line one\nline two\n\n**bold** <b>raw</b>\n  indented"
    ex = _export(messages=[{"role": "assistant", "content": content}])
    doc = gx.export_html(ex)["html"]
    _assert_valid_doc(doc)
    assert "line one\nline two\n\n**bold** &lt;b&gt;raw&lt;/b&gt;\n  indented" in doc
    assert "<b>raw</b>" not in doc
    assert "<strong>" not in doc


def test_sections_roles_labels_meta_and_ts():
    ex = _export(messages=[
        {"role": "user", "content": "u1", "ts": 1700000001},
        {"role": "assistant", "content": "a1", "ts": 1700000002, "model": "gpt-x"},
        {"role": "system", "content": "s1"},
        {"role": "tool", "content": "t1", "ts": 1700000003, "model": "tool-z"},
        {"role": "custom_role", "content": "c1"},
    ])
    res = gx.export_html(ex, title="T")
    doc = res["html"]
    _assert_valid_doc(doc)
    assert '<section class="msg user">' in doc
    assert '<section class="msg assistant">' in doc
    assert '<section class="msg system">' in doc
    assert '<section class="msg tool">' in doc
    assert '<section class="msg custom_role">' in doc
    assert '<h2 class="role">User</h2>' in doc
    assert '<h2 class="role">Assistant</h2>' in doc
    assert '<h2 class="role">System</h2>' in doc
    assert '<h2 class="role">Tool</h2>' in doc
    assert '<h2 class="role">Custom_Role</h2>' in doc
    assert '<span class="model">gpt-x</span>' in doc
    assert '<time class="ts" data-ts="1700000001">' in doc
    assert "2023-11-14 22:13:21 UTC" in doc
    assert '<div class="content">u1</div>' in doc
    assert '<div class="content">a1</div>' in doc
    assert "<title>T</title>" in doc
    assert "<h1>T</h1>" in doc


def test_non_string_content():
    d = {"k": "ž", "n": [1, 2], "p": XSS_SCRIPT}
    lst = ["a", 1, XSS_ATTR]
    ex = _export(messages=[
        {"role": "user", "content": d},
        {"role": "assistant", "content": lst},
        {"role": "system", "content": None},
        {"role": "tool", "content": 42},
    ])
    doc = gx.export_html(ex)["html"]
    _assert_valid_doc(doc)
    exp_d = _html.escape(json.dumps(d, ensure_ascii=False, default=str), quote=True)
    exp_l = _html.escape(json.dumps(lst, ensure_ascii=False, default=str), quote=True)
    assert '<div class="content">' + exp_d + "</div>" in doc
    assert '<div class="content">' + exp_l + "</div>" in doc
    assert '<div class="content"></div>' in doc
    assert '<div class="content">42</div>' in doc
    assert XSS_SCRIPT not in doc
    assert XSS_ATTR not in doc


def test_invalid_export():
    for bad in (None, [], "x", 123, {"ok": False, "err": "unknown session"},
                {"ok": False, "sid": "s", "messages": []}):
        res = gx.export_html(bad)
        assert res == {"ok": False, "err": "invalid export"}


def test_missing_messages_and_empty_messages():
    for ex in (
        {"ok": True, "sid": "s", "meta": {"exported_at": 1700000000}},
        {"ok": True, "sid": "s", "meta": {"exported_at": 1700000000}, "messages": []},
        {"ok": True, "sid": "s", "meta": {"exported_at": 1700000000}, "messages": None},
    ):
        res = gx.export_html(ex)
        assert res["ok"] is True
        assert res["sid"] == "s"
        doc = res["html"]
        _assert_valid_doc(doc)
        assert "<title>Session</title>" in doc
        assert "0 messages" in doc
        assert "<section" not in doc
        assert res["chars"] == len(doc)


def test_title_fallback_precedence():
    ex = _export(meta={"exported_at": 1700000000, "title": "MetaTitle"}, messages=[])
    assert "<title>MetaTitle</title>" in gx.export_html(ex)["html"]
    assert "<title>ArgTitle</title>" in gx.export_html(ex, title="ArgTitle")["html"]
    ex2 = _export(meta={"exported_at": 1700000000}, messages=[])
    assert "<title>Session</title>" in gx.export_html(ex2)["html"]


def test_deterministic_when_exported_at_present():
    ex = _export()
    a = gx.export_html(ex)
    time.sleep(0.01)
    b = gx.export_html(ex)
    assert a["html"] == b["html"]
    assert a["chars"] == b["chars"]
    assert "2023-11-14 22:13:20 UTC" in a["html"]


def test_exported_at_fallback_when_missing_or_non_numeric():
    ex = _export(meta={"title": "NoTs", "exported_at": "not-a-number"}, messages=[])
    res = gx.export_html(ex)
    assert res["ok"] is True
    doc = res["html"]
    _assert_valid_doc(doc)
    assert "UTC" in doc
    ex2 = _export(meta={"title": "NoTs"}, messages=[])
    doc2 = gx.export_html(ex2)["html"]
    assert "UTC" in doc2


def test_max_bytes_truncation_valid_and_within_cap():
    msgs = []
    line = "X" * 500 + "\nsecond line"
    for i in range(40):
        msgs.append({"role": "user" if i % 2 == 0 else "assistant",
                     "content": "msg-%02d\n%s" % (i, line), "ts": 1700000000 + i})
    ex = _export(messages=msgs)
    full = gx.export_html(ex)
    assert full["ok"] is True
    cap = 4000
    res = gx.export_html(ex, max_bytes=cap)
    assert res["ok"] is True
    doc = res["html"]
    assert len(doc.encode("utf-8")) <= cap
    assert res["chars"] == len(doc)
    _assert_valid_doc(doc)
    assert "truncated" in doc.lower()
    assert '<p class="truncated">' in doc
    assert "of 40 messages" in doc
    assert "<title>Demo</title>" in doc
    assert "<h1>Demo</h1>" in doc
    assert "40 messages" in doc
    assert "msg-00" in doc
    assert "msg-39" not in doc
    kept = doc.count('<section class="msg')
    assert 0 < kept < 40
    assert "showing %d of 40 messages" % kept in doc
    assert doc.count("</section>") == kept


def test_max_bytes_no_truncation_when_under_cap():
    ex = _export()
    res = gx.export_html(ex, max_bytes=2000000)
    assert '<p class="truncated">' not in res["html"]
    assert "Output truncated" not in res["html"]


def test_max_bytes_none_truncates_message_list():
    ex = _export(messages=[
        {"role": "user", "content": "payload " * 200},
        {"role": "assistant", "content": "reply " * 200},
        {"role": "user", "content": "last " * 200},
    ])
    res = gx.export_html(ex, max_bytes=2500)
    assert res["ok"] is True
    doc = res["html"]
    assert len(doc.encode("utf-8")) <= 2500
    _assert_valid_doc(doc)
    assert '<section class="msg' not in doc
    assert "truncated" in doc.lower()
    assert "showing 0 of 3 messages" in doc


def test_export_html_does_not_mutate_input():
    ex = _export()
    snap = json.dumps(ex, sort_keys=True, ensure_ascii=False)
    gx.export_html(ex, title="X", max_bytes=3000)
    assert json.dumps(ex, sort_keys=True, ensure_ascii=False) == snap


def test_oversized_single_message_bounded_and_truncated():
    ex = _export(messages=[
        {"role": "user", "content": "Z" * 5_000_000},
        {"role": "assistant", "content": "ok"},
    ])
    res = gx.export_html(ex, max_bytes=4000)
    assert res["ok"] is True
    doc = res["html"]
    assert len(doc.encode("utf-8")) <= 4000
    _assert_valid_doc(doc)
    assert "truncated" in doc.lower()
    # bounded per-message content is truncated if ever kept under a large cap
    big = gx.export_html(_export(messages=[{"role": "user", "content": "Z" * 100_000}]), max_bytes=10_000)
    assert big["ok"] is True and len(big["html"].encode("utf-8")) <= 10_000
