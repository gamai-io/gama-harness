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
import gama_nt3_store
import gama_nt5_files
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


def test_nt3_store_wrappers_and_roundtrip(tmp_path):
    p = str(tmp_path / "s.json")
    assert gama_nt3_store.save(p, {"a": 1}) is True
    assert gama_nt3_store.load(p, {}) == {"a": 1}
    assert oct(pathlib.Path(p).stat().st_mode & 0o777) == "0o600"
    assert g._nt3_save(p, {"b": 2}) is True
    assert g._nt3_load(p, {}) == {"b": 2}


def test_nt3_store_corrupt_backup(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{not json", encoding="utf-8")
    logs = []
    assert gama_nt3_store.load(str(p), {"k": 1}, log_fn=lambda m, lv="info": logs.append(m)) == {"k": 1}
    assert not p.exists()
    assert list(tmp_path.glob("bad.json.corrupt.*"))
    assert logs and "NT3_LOAD_CORRUPT_V1" in logs[0]


def test_nt5_sha(tmp_path):
    f = tmp_path / "x.bin"
    f.write_bytes(b"abc")
    exp = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert gama_nt5_files.sha(str(f)) == exp
    assert g._nt5_sha(str(f)) == exp
    assert gama_nt5_files.sha(str(tmp_path / "nope")) == ""


def test_nt5_out_path_allowed_and_disallowed(tmp_path):
    def roots_ok(p, create=False):
        return p

    def roots_no(p, create=False):
        return None

    od = str(tmp_path / "out")
    r = gama_nt5_files.out_path("", "d.pptx", ".pptx", od, roots_ok)
    assert r == od + "/d.pptx" and pathlib.Path(od).is_dir()
    assert gama_nt5_files.out_path(str(tmp_path / "f.txt"), "d.docx", ".docx", od, roots_ok) == str(tmp_path / "f.docx")
    assert gama_nt5_files.out_path("x", "d.pdf", ".pdf", od, roots_no) is None


def test_nt3_board_module_reexported(tmp_path, monkeypatch):
    import gama_nt3_board
    bp = tmp_path / "_board.json"
    monkeypatch.setattr(g, "_NT3_BOARD", str(bp))
    assert callable(gama_nt3_board.board_tool)
    r = g._nt3_board({"action": "post", "task": "test task", "id": "t1", "owner": "me"})
    assert r["ok"] is True and r["task"]["id"] == "t1"
    l = g._nt3_board({"action": "list"})
    assert l["count"] == 1 and l["tasks"][0]["task"] == "test task"
    c = g._nt3_board({"action": "claim", "id": "t1", "owner": "me"})
    assert c["ok"] is True and c["task"]["status"] == "claimed"
    d = g._nt3_board({"action": "done", "id": "t1", "proof": "ok"})
    assert d["ok"] is True and d["task"]["status"] == "done"
    bad = g._nt3_board({"action": "claim", "id": "bad id!"})
    assert bad["ok"] is False


def test_pdf_pages_parsing():
    import gama_pdf_ops
    assert gama_pdf_ops.pdf_pages("", 4) == [0, 1, 2, 3]
    assert gama_pdf_ops.pdf_pages("1-3,5", 5) == [0, 1, 2, 4]
    assert gama_pdf_ops.pdf_pages("2 2,9,x,3-99", 4) == [1, 2, 3]


def test_pdf_ops_errors_and_info(tmp_path):
    import gama_pdf_ops
    ir = lambda p, create=False: p or None
    od = lambda: str(tmp_path)
    run = lambda cmd, cwd, t: {"ok": True, "out": "Pages:   7\n"}
    assert gama_pdf_ops.pdf_ops({"action": "zip"}, ir, od, run)["ok"] is False
    assert "obavezan" in gama_pdf_ops.pdf_ops({"action": "info"}, ir, od, run)["err"]
    miss = gama_pdf_ops.pdf_ops({"action": "info", "path": str(tmp_path / "no.pdf")}, ir, od, run)
    assert "does not exist" in miss["err"]
    no = gama_pdf_ops.pdf_ops({"action": "info", "path": "x"}, lambda p, create=False: None, od, run)
    assert "allowed roots" in no["err"]
    f = tmp_path / "a.pdf"
    f.write_bytes(b"not a pdf")

    def boom(p):
        raise RuntimeError("boom")

    r = gama_pdf_ops.pdf_ops({"action": "info", "path": str(f)}, ir, od, run, reader_fn=boom)
    assert r["ok"] and r["pages"] == [7] and r["files"][0]["via"] == "pdfinfo"


def test_pdf_ops_module_reexported(monkeypatch):
    import gama_pdf_ops
    assert g._nt3_pdf_reader is gama_pdf_ops.pdf_reader
    assert g._nt3_pdf_pages is gama_pdf_ops.pdf_pages
    assert g._nt3_pdf_ops({"action": "bogus"})["ok"] is False
    monkeypatch.setattr(g, "_nt_in_roots", lambda p, create=False: None)
    assert "allowed roots" in g._nt3_pdf_ops({"action": "info", "path": "/x"})["err"]


def test_nt5_office_wrappers_reexported():
    import gama_nt5_office
    assert g._nt5_pptx_create_core is gama_nt5_office.pptx_create
    assert g._nt5_docx_template_core is gama_nt5_office.docx_template
    r = g._nt5_pptx_create({})
    assert r.get("ok") is False and "sections" in str(r.get("err"))
    r2 = g._nt5_docx_template({})
    assert r2.get("ok") is False
