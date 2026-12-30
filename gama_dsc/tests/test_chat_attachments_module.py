# -*- coding: utf-8 -*-
"""Characterization tests for the extracted gama_chat_attachments module."""
import sys
import types

import pytest

import gama_harness as g
import gama_chat_attachments as ca


@pytest.fixture
def h(monkeypatch):
    logs = []
    monkeypatch.setattr(g, "log", lambda *a, **k: logs.append(a))
    monkeypatch.setattr(g, "_truncate", lambda s, n=80: str(s)[:n])
    monkeypatch.setattr(g, "CONFIG", {"model": "cfg-model"})
    monkeypatch.setattr(g, "_mm_images_clear", lambda: logs.append(("clear",)))
    monkeypatch.setattr(g, "_mm_images_set", lambda items: logs.append(("set", list(items))))
    monkeypatch.setattr(g, "_model_canonical", lambda: "canon")
    monkeypatch.setattr(g, "_mm_vision_ok", lambda m: True)
    monkeypatch.setattr(g, "_media_resolve", lambda sid, raw: None)
    monkeypatch.setattr(g, "_media_attach_block", lambda t, sid, fl: t + "\n[DOCS:%s]" % ",".join(fl))
    monkeypatch.setattr(g, "_describe_image_file", lambda p, q: ("opis", "fake-vl"))
    monkeypatch.setattr(g, "_mm_vision_fallback_from_body", lambda items, q, t: (t + " [fb]", ["fake"]))
    g._test_logs = logs
    return g


def test_wrapper_identity():
    assert g._chat_prepare_attachments_core is ca.prepare_attachments
    assert g._chat_prepare_attachments.__name__ == "_chat_prepare_attachments"


def test_no_attachments(h):
    assert h._chat_prepare_attachments({}, "sid", "hello") == ("hello", [], [], 0, None)


def test_images_validation_error(h, monkeypatch):
    monkeypatch.setattr(h, "_mm_extract_images", lambda body: ({"errors": ["bad", "worse"]}, 413))
    out = ca.prepare_attachments(h, {"images": [1]}, "s", "t")
    assert out[0] == "t" and out[1] == [] and out[2] == [] and out[3] == 0
    code, payload = out[4]
    assert code == 413
    assert payload["ok"] is False and payload["multimodal"] is True
    assert payload["errors"] == ["bad", "worse"]
    assert set(payload["limits"]) == {"max_images", "max_bytes"}


def test_unresolved_files_and_mm_items_meta(h, monkeypatch, tmp_path):
    img = tmp_path / "a.png"
    img.write_bytes(b"x")
    items = [{"path": str(img), "mime": "image/png"}]
    monkeypatch.setattr(h, "_mm_extract_images", lambda body: ({"items": items}, 200))
    text, meta, inline, n, err = ca.prepare_attachments(
        h, {"images": [1], "files": ["missing.txt"]}, "sid", "hi")
    assert err is None
    assert "[PRILOZI]" in text and "missing.txt" in text
    assert "[fb]" not in text
    assert meta == [{"filename": "a.png", "path": str(img), "is_image": True,
                     "is_audio": False, "mime": "image/png"}]
    assert inline == items and n == 2


def test_vision_fallback_no_vision(h, monkeypatch, tmp_path):
    img = tmp_path / "b.png"
    img.write_bytes(b"x")
    monkeypatch.setattr(h, "_mm_extract_images", lambda body: ({"items": [{"path": str(img)}]}, 200))
    monkeypatch.setattr(h, "_mm_vision_ok", lambda m: False)
    text, meta, inline, n, err = ca.prepare_attachments(h, {"images": [1]}, "s", "q", header_model="auto")
    assert text == "q [fb]" and inline == [] and n == 1 and len(meta) == 1


def test_file_branches(h, monkeypatch, tmp_path):
    aud = tmp_path / "v.mp3"
    img = tmp_path / "p.png"
    doc = tmp_path / "d.txt"
    for p in (aud, img, doc):
        p.write_bytes(b"x")
    m = {"v.mp3": str(aud), "p.png": str(img), "d.txt": str(doc)}
    monkeypatch.setattr(h, "_media_resolve", lambda sid, raw: m.get(raw))
    fake = types.SimpleNamespace(transcribe=lambda p: "zdravo", analyze_image=lambda p, t: "x")
    monkeypatch.setitem(sys.modules, "gama_multimedia", fake)
    text, meta, inline, n, err = ca.prepare_attachments(
        h, {"files": ["v.mp3", "p.png", "d.txt"]}, "sid", "pitanje")
    assert err is None and n == 3 and inline == []
    assert '[Glasovna poruka: "zdravo"]' in text
    assert '[Sadržaj slike: "opis"]' in text and "NIKAD ne reci" in text
    assert text.endswith("[DOCS:d.txt]")
    by = {x["filename"]: x for x in meta}
    assert by["v.mp3"]["is_audio"] and not by["v.mp3"]["is_image"]
    assert by["p.png"]["is_image"] and not by["d.txt"]["is_image"]


def test_image_description_failure(h, monkeypatch, tmp_path):
    img = tmp_path / "p.jpg"
    img.write_bytes(b"x")
    monkeypatch.setattr(h, "_media_resolve", lambda sid, raw: str(img))
    monkeypatch.setattr(h, "_describe_image_file", lambda p, q: ("", ""))
    monkeypatch.setitem(sys.modules, "gama_multimedia",
                        types.SimpleNamespace(analyze_image=lambda p, t: "[err]"))
    text = ca.prepare_attachments(h, {"files": ["p.jpg"]}, "s", "t")[0]
    assert "vizuelni opis nije uspio" in text and str(img) in text


def test_empty_text_default_prompt(h, monkeypatch, tmp_path):
    img = tmp_path / "p.png"
    doc = tmp_path / "d.txt"
    img.write_bytes(b"x")
    doc.write_bytes(b"x")
    monkeypatch.setattr(h, "_mm_vision_ok", lambda m: True)
    monkeypatch.setattr(h, "_media_resolve", lambda sid, raw: str(doc))
    monkeypatch.setattr(h, "_media_attach_block", lambda t, sid, fl: t)
    t1 = ca.prepare_attachments(h, {"files": ["d.txt"]}, "s", "")[0]
    assert t1 == "Pročitaj i analiziraj priloženi fajl."
    monkeypatch.setattr(h, "_mm_extract_images", lambda body: ({"items": [{"path": str(img)}]}, 200))
    t2 = ca.prepare_attachments(h, {"images": [1]}, "s", "")[0]
    assert t2 == "Opiši priloženu sliku."
