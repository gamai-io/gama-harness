# -*- coding: utf-8 -*-
"""Offline tests for gama_nt5_office (pure-ish NATIVE_TOOLS_5 office helpers)."""
import os

import pytest

import gama_nt5_office as office


def _mkdir_roots(root):
    def in_roots(path, create=False):
        p = os.path.realpath(str(path))
        r = os.path.realpath(str(root))
        if p == r or p.startswith(r + os.sep):
            if create:
                os.makedirs(os.path.dirname(p) or r, exist_ok=True)
            return p
        return None
    return in_roots


def _out_path(root):
    def fn(out, default_name, ext):
        o = str(out or "").strip()
        if not o:
            o = os.path.join(str(root), default_name)
        if not os.path.splitext(o)[1]:
            o += ext
        if os.path.splitext(o)[1].lower() != ext:
            o = os.path.splitext(o)[0] + ext
        if not os.path.realpath(o).startswith(os.path.realpath(str(root)) + os.sep):
            return None
        os.makedirs(os.path.dirname(o) or str(root), exist_ok=True)
        return o
    return fn


def _sha(path):
    return "SHA:" + os.path.basename(path)


# ---------- pptx_create: validation / injection ----------

def test_pptx_missing_sections():
    r = office.pptx_create({}, lambda *a: "/tmp/x.pptx", lambda p: p, _sha)
    assert r == {"ok": False, "err": "sections (list) is required"}
    r = office.pptx_create({"sections": []}, lambda *a: "/tmp/x.pptx", lambda p: p, _sha)
    assert r == {"ok": False, "err": "sections (list) is required"}
    r = office.pptx_create({"sections": "bad"}, lambda *a: "/tmp/x.pptx", lambda p: p, _sha)
    assert r == {"ok": False, "err": "sections (list) is required"}


def test_pptx_out_not_allowed():
    calls = []

    def out_fn(out, default_name, ext):
        calls.append((out, default_name, ext))
        return None

    r = office.pptx_create({"sections": ["A"], "out": "/etc/x.pptx"}, out_fn, lambda p: p, _sha)
    assert r == {"ok": False, "code": 403, "err": "out is not in allowed roots"}
    assert len(calls) == 1
    assert calls[0][0] == "/etc/x.pptx"
    assert calls[0][1].startswith("pptx_") and calls[0][1].endswith(".pptx")
    assert calls[0][2] == ".pptx"


def test_pptx_dependency_import_failure(monkeypatch):
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *a, **kw):
        if name == "pptx" or name.startswith("pptx."):
            raise ImportError("no pptx")
        return real_import(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    r = office.pptx_create({"sections": ["A"]}, lambda *a: "/tmp/x.pptx", lambda p: p, _sha)
    assert r["ok"] is False
    assert r["err"].startswith("python-pptx is not installed:")


# ---------- docx_template: validation / injection ----------

def test_docx_template_disallowed(tmp_path):
    outside = "/etc/passwd"
    r = office.docx_template({"template": outside}, lambda *a: str(tmp_path / "o.docx"),
                             lambda p, create=False: None, _sha)
    assert r["ok"] is False and r["code"] == 403
    assert r["err"].startswith("template does not exist or is not allowed:")


def test_docx_template_missing(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    in_roots = _mkdir_roots(root)
    r = office.docx_template({"template": str(root / "missing.docx")},
                             lambda *a: str(root / "o.docx"), in_roots, _sha)
    assert r["ok"] is False and r["code"] == 404
    assert r["err"].startswith("template does not exist or is not allowed:")


def test_docx_template_bad_ext(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    bad = root / "tpl.txt"
    bad.write_text("x", encoding="utf-8")
    in_roots = _mkdir_roots(root)
    r = office.docx_template({"template": str(bad)}, lambda *a: str(root / "o.docx"), in_roots, _sha)
    assert r == {"ok": False, "err": "template must be .docx"}
    # also via "path" alias
    r = office.docx_template({"path": str(bad)}, lambda *a: str(root / "o.docx"), in_roots, _sha)
    assert r == {"ok": False, "err": "template must be .docx"}


def test_docx_template_vars_not_dict(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    tpl = root / "t.docx"
    tpl.write_bytes(b"not really a docx")
    in_roots = _mkdir_roots(root)
    r = office.docx_template({"template": str(tpl), "vars": ["x"]},
                             lambda *a: str(root / "o.docx"), in_roots, _sha)
    assert r == {"ok": False, "err": "vars mora biti objekat {kljuc: vrijednost}"}


def test_docx_template_out_not_allowed_and_same(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    tpl = root / "t.docx"
    tpl.write_bytes(b"not really a docx")
    in_roots = _mkdir_roots(root)
    calls = []

    def out_fn(out, default_name, ext):
        calls.append((out, default_name, ext))
        return None

    r = office.docx_template({"template": str(tpl), "out": "/etc/o.docx"}, out_fn, in_roots, _sha)
    assert r == {"ok": False, "code": 403, "err": "out is not in allowed roots"}
    assert calls and calls[0][2] == ".docx" and calls[0][1].startswith("docx_")

    r = office.docx_template({"template": str(tpl), "out": str(tpl)},
                             lambda *a: str(tpl), in_roots, _sha)
    assert r == {"ok": False, "err": "out must be a new file (template is not modified)"}


def test_docx_template_open_failure(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    tpl = root / "t.docx"
    tpl.write_bytes(b"not really a docx")
    in_roots = _mkdir_roots(root)
    r = office.docx_template({"template": str(tpl)}, _out_path(root), in_roots, _sha)
    assert r["ok"] is False and r["err"].startswith("docx open:")


# ---------- smoke tests (skip if libs missing) ----------

def test_pptx_smoke(tmp_path):
    pytest.importorskip("pptx")
    root = tmp_path / "root"
    out_dir = root / "out"
    out_dir.mkdir(parents=True)
    in_roots = _mkdir_roots(root)
    out_fn = _out_path(out_dir)
    img = root / "pic.png"
    img.write_bytes(b"not-png")  # triggers graceful "slika nije dodata" note
    r = office.pptx_create({
        "title": "Test",
        "subtitle": "Sub",
        "out": str(out_dir / "deck.pptx"),
        "image": str(img),
        "sections": {"Uvod": ["- tacka 1", "tacka 2"], "Kraj": "b1\nb2"},
    }, out_fn, in_roots, _sha)
    assert r["ok"] is True, r
    assert r["path"] == str(out_dir / "deck.pptx")
    assert os.path.isfile(r["path"]) and os.path.getsize(r["path"]) > 0
    assert r["slides"] == 3
    assert r["sha256"] == "SHA:deck.pptx"
    assert r["url"] == "/download?path=%s" % r["path"]
    assert r["file_marker"] == "[FILE: %s]" % r["path"]
    assert isinstance(r["note"], str)


def test_docx_smoke(tmp_path):
    docx = pytest.importorskip("docx")
    root = tmp_path / "root"
    out_dir = root / "out"
    out_dir.mkdir(parents=True)
    in_roots = _mkdir_roots(root)
    out_fn = _out_path(out_dir)
    tpl = root / "tpl.docx"
    d = docx.Document()
    d.add_paragraph("Zdravo {{ime}}, racun {{br}}.")
    d.save(str(tpl))
    cleared = []
    r = office.docx_template({
        "template": str(tpl),
        "out": str(out_dir / "out.docx"),
        "vars": {"ime": "Ana", "br": 42},
        "heading": "Tabela",
        "table": {"cols": ["A", "B"], "rows": [["1", 2], [None, "x"]]},
    }, out_fn, in_roots, _sha, cache_clear_fn=lambda: cleared.append(1))
    assert r["ok"] is True, r
    assert r["path"] == str(out_dir / "out.docx")
    assert os.path.isfile(r["path"]) and os.path.getsize(r["path"]) > 0
    assert r["replacements"] == 2
    assert r["tables_added"] == 1
    assert r["sha256"] == "SHA:out.docx"
    assert r["url"] == "/download?path=%s" % r["path"]
    assert r["file_marker"] == "[FILE: %s]" % r["path"]
    assert cleared == [1]
    # template untouched and output has replaced text
    txt = "\n".join(p.text for p in docx.Document(r["path"]).paragraphs)
    assert "Zdravo Ana, racun 42." in txt
    assert "{{ime}}" in "\n".join(p.text for p in docx.Document(str(tpl)).paragraphs)
    # cache_clear_fn exceptions must be swallowed
    r2 = office.docx_template({"template": str(tpl), "out": str(out_dir / "out2.docx"),
                               "vars": {}}, out_fn, in_roots, _sha,
                              cache_clear_fn=lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    assert r2["ok"] is True and r2["replacements"] == 0 and r2["tables_added"] == 0
