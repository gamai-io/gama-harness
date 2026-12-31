"""Offline characterization tests for gama_media_attach_block.media_attach_block and the harness wrapper."""
import os
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_media_attach_block import media_attach_block  # noqa: E402

HDR = "\n\n[PRILOZI]\n"


def make(resolve=None, describe=None, xlsx=None):
    h = types.SimpleNamespace()
    h.logs = []
    h.resolve_calls = []
    h.describe_calls = []
    h.xlsx_calls = []

    def _resolve(sid, f):
        h.resolve_calls.append((sid, f))
        return resolve(sid, f) if resolve else f

    def _describe(fp, prompt):
        h.describe_calls.append((fp, prompt))
        return describe(fp, prompt) if describe else ("opis", "vision")

    def _xlsx(args):
        h.xlsx_calls.append(args)
        return xlsx(args) if xlsx else {"text": "cells"}

    h._media_resolve = _resolve
    h._describe_image_file = _describe
    h._nt_xlsx_read = _xlsx
    h.log = h.logs.append
    h.ocr_pdf_router = lambda *a, **k: None
    h.os = os
    return h


def mk(tmp_path, name, data=b"x"):
    p = tmp_path / name
    if isinstance(data, str):
        p.write_text(data, encoding="utf-8")
    else:
        p.write_bytes(data)
    return str(p)


def notes_of(out):
    assert HDR in out
    body = out.split(HDR, 1)[1]
    return [ln for ln in body.split("\n- ")]


# ---- empty / no files ----

@pytest.mark.parametrize("files", [None, [], ["", "   "], (), [None] if False else [""]])
def test_no_files_returns_text_unchanged(files):
    h = make()
    assert media_attach_block(h, "hello", "sid", files) == "hello"
    assert h.resolve_calls == []
    assert h.logs == []


def test_no_files_returns_none_text_as_is():
    assert media_attach_block(make(), None, "s", []) is None


def test_outer_exception_returns_text():
    h = make()
    h.os = None  # os.path fails only when used; force failure through resolve
    h._media_resolve = lambda s, f: (_ for _ in ()).throw(RuntimeError("x"))
    assert media_attach_block(h, "t", "s", ["a.png"]) == "t"


def test_missing_harness_attr_returns_error():
    with pytest.raises(AttributeError):
        media_attach_block(types.SimpleNamespace(), "t", "s", ["a"])


# ---- resolve failures ----

def test_resolve_failure_note_and_no_paths_line():
    h = make(resolve=lambda s, f: None)
    out = media_attach_block(h, "q", "S" * 40, ["/some/dir/a.png"])
    assert out == "q" + HDR + "- Prilog a.png nije nadjen u uploads/" + "S" * 20 + "."
    assert "Putanje priloga" not in out
    assert h.describe_calls == []
    assert h.logs == ["MEDIA_ATTACH_V2: 0 priloga, 1 nota"]


def test_resolve_receives_sid_and_raw_file():
    h = make(resolve=lambda s, f: None)
    media_attach_block(h, "q", 7, ["a", "b"])
    assert h.resolve_calls == [(7, "a"), (7, "b")]


def test_max_eight_files():
    h = make(resolve=lambda s, f: None)
    out = media_attach_block(h, "q", "s", ["f%d.bin" % i for i in range(12)])
    assert len(h.resolve_calls) == 8
    assert out.count("- Prilog ") == 8


def test_non_str_files_coerced():
    h = make(resolve=lambda s, f: None)
    media_attach_block(h, "q", "s", [123])
    assert h.resolve_calls == [("s", "123")]


# ---- images ----

@pytest.mark.parametrize("name", ["a.png", "a.JPG", "a.jpeg", "a.webp", "a.gif", "a.bmp"])
def test_image_description(tmp_path, name):
    fp = mk(tmp_path, name)
    h = make()
    out = media_attach_block(h, "txt", "s", [fp])
    assert out == "txt" + HDR + "- Slika %s (vision): opis\n- Putanje priloga: %s" % (name, fp)
    assert h.describe_calls == [(fp, "Opiši detaljno šta vidiš na slici, na bosanskom.")]
    assert h.logs == ["MEDIA_ATTACH_V2: 1 priloga, 2 nota"]


def test_image_via_empty_defaults_to_vision_and_truncates(tmp_path):
    fp = mk(tmp_path, "a.png")
    h = make(describe=lambda f, p: ("d" * 2000, ""))
    out = media_attach_block(h, "", "s", [fp])
    assert "Slika a.png (vision): " + "d" * 900 + "\n" in out
    assert "d" * 901 not in out


def test_image_custom_via(tmp_path):
    fp = mk(tmp_path, "a.png")
    h = make(describe=lambda f, p: ("zz", "ocr"))
    assert "Slika a.png (ocr): zz" in media_attach_block(h, "t", "s", [fp])


def test_image_description_empty(tmp_path):
    fp = mk(tmp_path, "a.png")
    h = make(describe=lambda f, p: ("", "x"))
    out = media_attach_block(h, "t", "s", [fp])
    assert "- Slika a.png: vizuelni opis nije uspio (probaj alat vision sa tom putanjom)." in out


def test_image_describe_raises(tmp_path):
    fp = mk(tmp_path, "a.png")

    def boom(f, p):
        raise ValueError("kaput " * 30)

    out = media_attach_block(make(describe=boom), "t", "s", [fp])
    m = re.search(r"- Prilog a\.png: greska pri obradi \((.*)\)\.", out)
    assert m and len(m.group(1)) == 80


# ---- audio ----

def _fake_gm(monkeypatch, fn):
    gm = types.ModuleType("gama_multimedia")
    gm.transcribe = fn
    monkeypatch.setitem(sys.modules, "gama_multimedia", gm)


@pytest.mark.parametrize("name", ["a.mp3", "a.wav", "a.m4a", "a.ogg", "a.flac"])
def test_audio_transcript(tmp_path, monkeypatch, name):
    fp = mk(tmp_path, name)
    seen = []
    _fake_gm(monkeypatch, lambda p: seen.append(p) or "zdravo svijete")
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- Audio %s (transkript): zdravo svijete" % name in out
    assert seen == [fp]


def test_audio_transcript_truncated(tmp_path, monkeypatch):
    fp = mk(tmp_path, "a.mp3")
    _fake_gm(monkeypatch, lambda p: "w" * 3000)
    out = media_attach_block(make(), "t", "s", [fp])
    assert "(transkript): " + "w" * 1200 + "\n" in out
    assert "w" * 1201 not in out


def test_audio_error_marker_bracket(tmp_path, monkeypatch):
    fp = mk(tmp_path, "a.wav")
    _fake_gm(monkeypatch, lambda p: "[no model]")
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- Audio a.wav: transkripcija nije uspjela ([no model])." in out


def test_audio_empty_transcript(tmp_path, monkeypatch):
    fp = mk(tmp_path, "a.wav")
    _fake_gm(monkeypatch, lambda p: "")
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- Audio a.wav: transkripcija nije uspjela ())." not in out
    assert "- Audio a.wav: transkripcija nije uspjela ()." in out


def test_audio_transcribe_raises(tmp_path, monkeypatch):
    fp = mk(tmp_path, "a.wav")

    def boom(p):
        raise RuntimeError("bad")

    _fake_gm(monkeypatch, boom)
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- Prilog a.wav: greska pri obradi (bad)." in out


# ---- pdf ----

def _fake_run(monkeypatch, stdout=None, exc=None):
    calls = []

    def run(cmd, **kw):
        calls.append((cmd, kw))
        if exc:
            raise exc
        return types.SimpleNamespace(stdout=stdout)

    monkeypatch.setattr(subprocess, "run", run)
    return calls


def test_pdf_text(tmp_path, monkeypatch):
    fp = mk(tmp_path, "d.pdf")
    calls = _fake_run(monkeypatch, "  sadrzaj  \n")
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- PDF d.pdf: tekst: sadrzaj" in out
    assert calls[0][0] == ["pdftotext", "-layout", fp, "-"]
    assert calls[0][1]["timeout"] == 30


def test_pdf_text_truncated(tmp_path, monkeypatch):
    fp = mk(tmp_path, "d.pdf")
    _fake_run(monkeypatch, "p" * 3000)
    out = media_attach_block(make(), "t", "s", [fp])
    assert "tekst: " + "p" * 1500 + "\n" in out
    assert "p" * 1501 not in out


@pytest.mark.parametrize("stdout", ["", None, "  \n"])
def test_pdf_no_text(tmp_path, monkeypatch, stdout):
    fp = mk(tmp_path, "d.pdf")
    _fake_run(monkeypatch, stdout)
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- PDF d.pdf: nema izvlacivog teksta (skeniran? koristi ocr_pdf)" in out


def test_pdf_subprocess_error(tmp_path, monkeypatch):
    fp = mk(tmp_path, "d.pdf")
    _fake_run(monkeypatch, exc=FileNotFoundError("pdftotext"))
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- PDF d.pdf: nema izvlacivog teksta" in out


def test_pdf_does_not_call_ocr_router(tmp_path, monkeypatch):
    fp = mk(tmp_path, "d.pdf")
    _fake_run(monkeypatch, "x")
    h = make()
    called = []
    h.ocr_pdf_router = lambda *a, **k: called.append(a)
    media_attach_block(h, "t", "s", [fp])
    assert called == []


# ---- xlsx / csv ----

@pytest.mark.parametrize("name", ["t.xlsx", "t.xlsm", "t.csv"])
def test_table_text(tmp_path, name):
    fp = mk(tmp_path, name)
    h = make(xlsx=lambda a: {"text": "A1=5"})
    out = media_attach_block(h, "t", "s", [fp])
    assert "- Tabela %s: A1=5" % name in out
    assert h.xlsx_calls == [{"path": fp, "max_rows": 40}]


def test_table_say_fallback(tmp_path):
    fp = mk(tmp_path, "t.xlsx")
    out = media_attach_block(make(xlsx=lambda a: {"say": "rekao"}), "t", "s", [fp])
    assert "- Tabela t.xlsx: rekao" in out


def test_table_dict_fallback_and_truncation(tmp_path):
    fp = mk(tmp_path, "t.xlsx")
    out = media_attach_block(make(xlsx=lambda a: {"k": "v"}), "t", "s", [fp])
    assert "- Tabela t.xlsx: {'k': 'v'}" in out
    out2 = media_attach_block(make(xlsx=lambda a: {"text": "z" * 2000}), "t", "s", [fp])
    assert "t.xlsx: " + "z" * 1200 + "\n" in out2
    assert "z" * 1201 not in out2


def test_table_error(tmp_path):
    fp = mk(tmp_path, "t.xlsx")

    def boom(a):
        raise OSError("nema " * 40)

    out = media_attach_block(make(xlsx=boom), "t", "s", [fp])
    m = re.search(r"- Tabela t\.xlsx: ne mogu procitati \((.*)\)\.", out)
    assert m and len(m.group(1)) == 80


def test_table_non_dict_result_falls_to_error(tmp_path):
    fp = mk(tmp_path, "t.xlsx")
    out = media_attach_block(make(xlsx=lambda a: "str"), "t", "s", [fp])
    assert "- Tabela t.xlsx: ne mogu procitati (" in out


# ---- docx ----

def _fake_docx(monkeypatch, paras=None, exc=None):
    m = types.ModuleType("docx")

    def Document(p):
        if exc:
            raise exc
        return types.SimpleNamespace(paragraphs=[types.SimpleNamespace(text=t) for t in (paras or [])])

    m.Document = Document
    monkeypatch.setitem(sys.modules, "docx", m)


def test_docx_text(tmp_path, monkeypatch):
    fp = mk(tmp_path, "d.docx")
    _fake_docx(monkeypatch, ["prvi", "  ", "drugi"])
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- DOCX d.docx: prvi\ndrugi" in out


def test_docx_empty(tmp_path, monkeypatch):
    fp = mk(tmp_path, "d.docx")
    _fake_docx(monkeypatch, ["", " "])
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- DOCX d.docx: (prazan dokument)" in out


def test_docx_truncated(tmp_path, monkeypatch):
    fp = mk(tmp_path, "d.docx")
    _fake_docx(monkeypatch, ["q" * 3000])
    out = media_attach_block(make(), "t", "s", [fp])
    assert "d.docx: " + "q" * 1500 + "\n" in out
    assert "q" * 1501 not in out


def test_docx_reader_unavailable(tmp_path, monkeypatch):
    fp = mk(tmp_path, "d.docx")
    _fake_docx(monkeypatch, exc=RuntimeError("corrupt"))
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- DOCX d.docx: citac nije dostupan (python-docx)." in out


# ---- text files ----

@pytest.mark.parametrize("name", [".txt", ".md", ".json", ".log", ".py", ".js", ".ts", ".tsx",
                                  ".jsx", ".sql", ".html", ".css", ".yaml", ".yml", ".xml"])
def test_text_files(tmp_path, name):
    fp = mk(tmp_path, "f" + name, "sadrzaj šđ")
    out = media_attach_block(make(), "t", "s", [fp])
    size = os.path.getsize(fp)
    assert "- Fajl f%s (%d bajtova):\nsadrzaj šđ" % (name, size) in out


def test_text_file_truncated_to_6000(tmp_path):
    fp = mk(tmp_path, "f.txt", "a" * 9000)
    out = media_attach_block(make(), "t", "s", [fp])
    assert "(9000 bajtova):\n" + "a" * 6000 + "\n" in out
    assert "a" * 6001 not in out


def test_text_file_unreadable(tmp_path):
    missing = str(tmp_path / "gone.txt")
    out = media_attach_block(make(), "t", "s", [missing])
    assert "- Fajl gone.txt: ne mogu procitati (" in out


# ---- unsupported ----

def test_unsupported_ext(tmp_path):
    fp = mk(tmp_path, "a.zip")
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- Prilog a.zip (.zip) nije obradjen — tip nije podrzan za automatsku analizu; putanja je data." in out


def test_unsupported_no_ext(tmp_path):
    fp = mk(tmp_path, "noext")
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- Prilog noext (?) nije obradjen" in out


def test_unsupported_uses_mime_when_no_ext(tmp_path):
    fp = mk(tmp_path, "a.bin")  # ext present -> ext shown
    out = media_attach_block(make(), "t", "s", [fp])
    assert "(.bin)" in out


# ---- mime detection ----

def test_mime_image_unknown_ext_via_mimetypes(tmp_path, monkeypatch):
    import mimetypes
    fp = mk(tmp_path, "a.weird")
    monkeypatch.setattr(mimetypes, "guess_type", lambda p: ("image/x-weird", None))
    h = make()
    out = media_attach_block(h, "t", "s", [fp])
    assert "Slika a.weird (vision): opis" in out
    assert len(h.describe_calls) == 1


def test_mime_audio_unknown_ext_via_mimetypes(tmp_path, monkeypatch):
    import mimetypes
    fp = mk(tmp_path, "a.weird")
    monkeypatch.setattr(mimetypes, "guess_type", lambda p: ("audio/x-weird", None))
    _fake_gm(monkeypatch, lambda p: "glas")
    out = media_attach_block(make(), "t", "s", [fp])
    assert "Audio a.weird (transkript): glas" in out


def test_mime_none_treated_as_empty(tmp_path, monkeypatch):
    import mimetypes
    fp = mk(tmp_path, "a.weird")
    monkeypatch.setattr(mimetypes, "guess_type", lambda p: (None, None))
    out = media_attach_block(make(), "t", "s", [fp])
    assert "- Prilog a.weird (.weird) nije obradjen" in out


def test_image_branch_precedes_text_ext(tmp_path, monkeypatch):
    import mimetypes
    fp = mk(tmp_path, "a.txt", "hi")
    monkeypatch.setattr(mimetypes, "guess_type", lambda p: ("image/png", None))
    assert "Slika a.txt" in media_attach_block(make(), "t", "s", [fp])


# ---- output shape ----

def test_multiple_files_shape_and_paths_line(tmp_path):
    a = mk(tmp_path, "a.png")
    b = mk(tmp_path, "b.txt", "hi")
    h = make(resolve=lambda s, f: {"a": a, "b": b, "c": None}[f])
    out = media_attach_block(h, "pitanje", "s", ["a", "b", "c"])
    lines = out.split("\n")
    assert lines[0] == "pitanje"
    assert lines[1] == ""
    assert lines[2] == "[PRILOZI]"
    assert out.endswith("- Putanje priloga: %s, %s" % (a, b))
    assert out.count("\n- ") == 4
    assert h.logs == ["MEDIA_ATTACH_V2: 2 priloga, 4 nota"]


def test_empty_text_stripped(tmp_path):
    fp = mk(tmp_path, "a.zip")
    out = media_attach_block(make(), "", "s", [fp])
    assert out.startswith("[PRILOZI]\n- Prilog a.zip")


def test_none_text_becomes_string(tmp_path):
    fp = mk(tmp_path, "a.zip")
    out = media_attach_block(make(), None, "s", [fp])
    assert out.startswith("[PRILOZI]\n")
    assert isinstance(out, str)


def test_log_failure_swallowed(tmp_path):
    fp = mk(tmp_path, "a.zip")
    h = make()

    def bad(m):
        raise RuntimeError("log")

    h.log = bad
    out = media_attach_block(h, "t", "s", [fp])
    assert "[PRILOZI]" in out


def test_files_whitespace_entries_filtered(tmp_path):
    fp = mk(tmp_path, "a.zip")
    h = make()
    media_attach_block(h, "t", "s", ["  ", fp, ""])
    assert h.resolve_calls == [("s", fp)]


# ---- wrapper ----

def _load_wrapper():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    m = re.search(r"^def _media_attach_block\(text, sid, files\):\n(?:    .*\n)+", src, re.M)
    assert m, "wrapper not found"
    body = m.group(0)
    assert "_media_attach_block_core(sys.modules[__name__], text, sid, files)" in body
    return body


def test_wrapper_source_shape():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert "from gama_media_attach_block import media_attach_block as _media_attach_block_core" in src
    _load_wrapper()


def test_wrapper_forwards_harness_args():
    calls = []
    fake_mod = types.ModuleType("fake_harness_ns")

    def core(h, text, sid, files):
        calls.append((h, text, sid, files))
        return "ok"

    ns = {"__name__": "fake_harness_ns", "sys": sys, "_media_attach_block_core": core}
    sys.modules["fake_harness_ns"] = fake_mod
    try:
        exec(_load_wrapper(), ns)
        assert ns["_media_attach_block"]("t", "S", ["f"]) == "ok"
        assert ns["_media_attach_block"]("t2", None, None) == "ok"
    finally:
        sys.modules.pop("fake_harness_ns", None)
    assert calls == [(fake_mod, "t", "S", ["f"]), (fake_mod, "t2", None, None)]
