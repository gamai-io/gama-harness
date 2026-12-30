# -*- coding: utf-8 -*-
"""Extracted monolith modules still behave and remain re-exported from gama_harness."""
import email
import pathlib

import gama_code_map
import gama_email_search
import gama_harness as g
import gama_html_utils
import gama_metrics_text
import gama_native_chart
import gama_share_view
import gama_test_anchor
import gama_text_utils


def test_html_and_text_utils_reexported():
    assert g._html_to_text is gama_html_utils.html_to_text
    assert g._folda is gama_text_utils.folda
    assert g._otp_mask is gama_text_utils.otp_mask
    assert g._nt5_plain is gama_email_search.nt5_plain
    assert g._nt5_email_search is gama_email_search.nt5_email_search
    _ht = g._html_to_text("<html><body><nav>menu</nav><article><h1>Title</h1><p>Hello &amp; bye</p></article></body></html>")
    assert "Hello & bye" in _ht and "Title" in _ht and "<" not in _ht
    assert g._folda("čćšžđ") == "ccszd"
    assert "***" in g._otp_mask("verification code: 123456")
    assert g._nt5_plain("<p>a <b>b</b></p>") == "a b"
    msg = email.message_from_string("From: a@example.com\nSubject: Hi\n\nBody text\n")
    assert g._nt5_body_text(msg).strip() == "Body text"


def test_native_chart_module_reexport():
    assert callable(g._nt_chart) and callable(gama_native_chart.chart_tool)
    # wrapper must pass the harness root guard as second arg (monkeypatch, no matplotlib)
    seen = {}
    def fake_chart(args, in_roots_fn):
        seen["args"] = args
        seen["fn"] = in_roots_fn
        return {"ok": True}
    orig = getattr(g, "_chart_tool")
    g._chart_tool = fake_chart
    try:
        assert g._nt_chart({"type": "bar"}) == {"ok": True}
        assert seen["args"] == {"type": "bar"} and seen["fn"] is g._nt_in_roots
    finally:
        g._chart_tool = orig


def test_code_map_modules_reexported(tmp_path):
    assert g._code_index_build is gama_code_map.code_index_build
    assert g._code_repo_map is gama_code_map.code_repo_map
    assert g._code_index_path is gama_code_map.code_index_path
    (tmp_path / "app.py").write_text("def hello():\n    return 1\n", encoding="utf-8")
    idx = g._code_index_build(str(tmp_path), force=True)
    assert idx["ok"] is True and idx["counts"]["files"] >= 1
    names = {s["name"] for s in idx["symbols"]}
    assert "hello" in names
    rm = g._code_repo_map(str(tmp_path), query="hello")
    assert "PROJEKAT:" in rm and "app.py" in rm


def test_share_view_module_reexported():
    assert g._share_view_css is gama_share_view.share_view_css
    assert g._share_view_html is gama_share_view.share_view_html
    assert g._share_view_js is gama_share_view.share_view_js
    h = g._share_view_html("tok123")
    assert "/share/tok123/view.css" in h and "/share/tok123/view.js" in h
    assert "TOK=" in g._share_view_js("tok123")


def test_metrics_text_module_reexported():
    assert gama_metrics_text.prometheus_text is not None
    txt = g._prometheus_text()
    assert "gama_sessions " in txt and "gama_uptime_seconds " in txt
    assert g._prometheus_text_core is gama_metrics_text.prometheus_text


def test_test_anchor_module_reexported():
    assert g._test_anchor_pack is gama_test_anchor.test_anchor_pack
    assert g._test_anchor_pack("fix bug", "", max_chars=100) == ""
