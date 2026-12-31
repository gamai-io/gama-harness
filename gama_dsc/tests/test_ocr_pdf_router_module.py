"""Offline characterization tests for gama_ocr_pdf_router.ocr_pdf_router and the harness wrapper."""
import base64
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_ocr_pdf_router import ocr_pdf_router  # noqa: E402


class Env:
    def __init__(self):
        self.run_calls = []
        self.ocr_calls = []
        self.vision_calls = []
        self.notes = []
        self.quality_calls = []
        self.n_pages = 2
        self.ocr_map = {}       # filename -> ocr result dict
        self.default_ocr = None
        self.quality_map = {}   # filename -> dict
        self.vision_reply = {"ok": True}
        self.vision_text = "VLM TEXT"
        self.run_exc = None


class FakeTime:
    def __init__(self):
        self.t = 0.0

    def time(self):
        self.t += 0.01
        return self.t


def make_h(env, **over):
    def ocr_image(img, lang, psm):
        env.ocr_calls.append((os.path.basename(img), lang, psm))
        base = os.path.basename(img)
        if base in env.ocr_map:
            return env.ocr_map[base]
        if env.default_ocr is not None:
            return env.default_ocr
        return {"text": "text of " + base}

    def vision_ask(prompt, b64):
        env.vision_calls.append((prompt, b64))
        return env.vision_reply

    ns = dict(
        _shrink_b64=lambda raw: "shrunk:" + raw,
        _vision_text=lambda v: env.vision_text,
        ocr_image=ocr_image,
        os=os,
        time=FakeTime(),
        vision_ask=vision_ask,
    )
    ns.update(over)
    return types.SimpleNamespace(**ns)


@pytest.fixture
def env(monkeypatch):
    e = Env()

    def fake_run(argv, **kw):
        e.run_calls.append((list(argv), kw))
        if e.run_exc:
            raise e.run_exc
        prefix = argv[-1]
        for i in range(1, e.n_pages + 1):
            with open("%s-%d.png" % (prefix, i), "wb") as f:
                f.write(b"PNG%d" % i)
        with open(prefix + "-junk.txt", "w") as f:  # non-png must be ignored
            f.write("x")
        return None

    monkeypatch.setattr(subprocess, "run", fake_run)

    router = types.ModuleType("gama_ocr_router")

    def quality(img, lang=None):
        e.quality_calls.append((os.path.basename(img), lang))
        return e.quality_map.get(os.path.basename(img), {"conf": 90, "suspicious": False})

    router.quality = quality
    router.note = lambda *a: e.notes.append(a)
    monkeypatch.setitem(sys.modules, "gama_ocr_router", router)
    return e


def test_success_two_pages_shape(env):
    r = ocr_pdf_router(make_h(env), "/x/doc.pdf")
    assert r["ok"] is True
    assert r["via"] == "pdf_router"
    assert r["page_count"] == 2
    assert [p["page"] for p in r["pages"]] == [1, 2]
    assert r["pages"][0] == {"page": 1, "via": "ocr", "conf": 90, "text": "text of p-1.png"}
    assert r["text"] == "[strana 1]\ntext of p-1.png\n\n[strana 2]\ntext of p-2.png"
    assert r["say"] == "Tekst iz PDF-a (2 str.):\n" + r["text"]
    assert set(r) == {"ok", "text", "via", "pages", "page_count", "say"}


def test_pdftoppm_argv_and_defaults(env):
    ocr_pdf_router(make_h(env), "/x/doc.pdf")
    argv, kw = env.run_calls[0]
    assert argv[:9] == ["pdftoppm", "-r", "150", "-f", "1", "-l", "5", "-png", "/x/doc.pdf"]
    assert os.path.basename(argv[9]) == "p"
    assert kw["timeout"] == 180
    assert kw["stdout"] == subprocess.DEVNULL and kw["stderr"] == subprocess.DEVNULL
    assert env.ocr_calls[0][1:] == ("bos+eng", 11)


@pytest.mark.parametrize("given,expected", [
    (3, "3"), (0, "5"), (None, "5"), (-4, "1"), (100, "30"), (30, "30"),
    ("7", "7"), ("abc", "5"), (2.9, "2"),
])
def test_max_pages_clamp(env, given, expected):
    ocr_pdf_router(make_h(env), "/x/d.pdf", max_pages=given)
    argv = env.run_calls[0][0]
    assert argv[argv.index("-l") + 1] == expected


def test_lang_psm_forwarded(env):
    ocr_pdf_router(make_h(env), "/x/d.pdf", lang="eng", psm=6)
    assert all(c[1:] == ("eng", 6) for c in env.ocr_calls)
    assert env.quality_calls[0][1] == "eng"


def test_path_stringified(env):
    ocr_pdf_router(make_h(env), Path("/x/d.pdf"))
    assert env.run_calls[0][0][8] == "/x/d.pdf"


def test_pdftoppm_failure_exception(env):
    env.run_exc = RuntimeError("boom pdftoppm")
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert r == {"ok": False, "err": "pdf_router: boom pdftoppm"}


def test_error_message_truncated(env):
    env.run_exc = RuntimeError("e" * 500)
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert r["ok"] is False
    assert r["err"] == "pdf_router: " + "e" * 160


def test_timeout_error(env):
    env.run_exc = subprocess.TimeoutExpired("pdftoppm", 180)
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert r["ok"] is False and r["err"].startswith("pdf_router: ")


def test_no_pages_produced(env):
    env.n_pages = 0
    assert ocr_pdf_router(make_h(env), "/x/d.pdf") == {"ok": False, "err": "pdf_router: no text"}
    assert env.ocr_calls == []


def test_all_pages_empty_text(env):
    env.default_ocr = {"text": "   "}
    assert ocr_pdf_router(make_h(env), "/x/d.pdf") == {"ok": False, "err": "pdf_router: no text"}


def test_none_text_and_missing_key_skipped(env):
    env.ocr_map = {"p-1.png": {"text": None}, "p-2.png": {}}
    assert ocr_pdf_router(make_h(env), "/x/d.pdf")["err"] == "pdf_router: no text"


def test_empty_page_skipped_but_numbering_kept(env):
    env.ocr_map = {"p-1.png": {"text": ""}}
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert r["page_count"] == 1
    assert r["pages"][0]["page"] == 2
    assert r["text"].startswith("[strana 2]\n")


def test_text_stripped(env):
    env.default_ocr = {"text": "  \n hello \n"}
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert r["pages"][0]["text"] == "hello"


def test_good_ocr_notes_ocr_no_vision(env):
    env.n_pages = 1
    ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert env.vision_calls == []
    assert len(env.notes) == 1
    kind, ocr_ms, vms, conf = env.notes[0]
    assert (kind, vms, conf) == ("ocr", 0, 90)
    assert ocr_ms >= 0


def test_suspicious_triggers_vlm_fallback(env):
    env.n_pages = 1
    env.quality_map = {"p-1.png": {"conf": 20, "suspicious": True}}
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    p = r["pages"][0]
    assert p == {"page": 1, "via": "ocr_lowconf_vision", "conf": 20, "text": "VLM TEXT"}
    assert len(env.vision_calls) == 1
    prompt, b64 = env.vision_calls[0]
    assert prompt.startswith("Prepiši sav vidljivi tekst")
    assert b64 == "shrunk:" + base64.b64encode(b"PNG1").decode()
    assert [n[0] for n in env.notes] == ["fallback"]
    assert env.notes[0][3] == 20


def test_suspicious_but_no_ocr_text_no_vlm(env):
    env.n_pages = 1
    env.default_ocr = {"text": ""}
    env.quality_map = {"p-1.png": {"conf": 5, "suspicious": True}}
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert env.vision_calls == []
    assert r["err"] == "pdf_router: no text"


def test_vlm_not_ok_keeps_ocr_text_and_notes_ocr(env):
    env.n_pages = 1
    env.vision_reply = {"ok": False}
    env.quality_map = {"p-1.png": {"conf": 10, "suspicious": True}}
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert r["pages"][0]["via"] == "ocr"
    assert r["pages"][0]["text"] == "text of p-1.png"
    assert env.notes[0][0] == "ocr" and env.notes[0][3] == 10


def test_vlm_empty_text_keeps_ocr(env):
    env.n_pages = 1
    env.vision_text = ""
    env.quality_map = {"p-1.png": {"conf": 10, "suspicious": True}}
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert r["pages"][0]["via"] == "ocr"


def test_vlm_exception_keeps_ocr(env):
    env.n_pages = 1
    env.quality_map = {"p-1.png": {"conf": 10, "suspicious": True}}

    def boom(prompt, b64):
        raise RuntimeError("vision down")

    r = ocr_pdf_router(make_h(env, vision_ask=boom), "/x/d.pdf")
    assert r["ok"] is True
    assert r["pages"][0]["via"] == "ocr"
    assert r["pages"][0]["conf"] == 10


def test_mixed_pages_vlm_only_on_suspicious(env):
    env.quality_map = {"p-2.png": {"conf": 12, "suspicious": True}}
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert [p["via"] for p in r["pages"]] == ["ocr", "ocr_lowconf_vision"]
    assert r["text"] == "[strana 1]\ntext of p-1.png\n\n[strana 2]\nVLM TEXT"


def test_quality_exception_defaults(env, monkeypatch):
    env.n_pages = 1
    router = sys.modules["gama_ocr_router"]

    def bad(img, lang=None):
        raise RuntimeError("q fail")

    monkeypatch.setattr(router, "quality", bad)
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert r["pages"][0]["conf"] is None and r["pages"][0]["via"] == "ocr"
    assert env.vision_calls == []
    assert env.notes[0][3] is None


def test_router_import_missing(env, monkeypatch):
    env.n_pages = 1
    monkeypatch.setitem(sys.modules, "gama_ocr_router", None)  # import raises ImportError
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert r["ok"] is True
    assert r["pages"][0] == {"page": 1, "via": "ocr", "conf": None, "text": "text of p-1.png"}
    assert env.notes == []


def test_note_exception_swallowed(env, monkeypatch):
    env.n_pages = 1
    router = sys.modules["gama_ocr_router"]

    def bad(*a):
        raise RuntimeError("note fail")

    monkeypatch.setattr(router, "note", bad)
    env.quality_map = {"p-1.png": {"conf": 1, "suspicious": True}}
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert r["pages"][0]["via"] == "ocr_lowconf_vision"


def test_ocr_image_exception_gives_error(env):
    def bad(img, lang, psm):
        raise ValueError("tesseract gone")

    r = ocr_pdf_router(make_h(env, ocr_image=bad), "/x/d.pdf")
    assert r == {"ok": False, "err": "pdf_router: tesseract gone"}


def test_say_truncated_to_3000(env):
    env.n_pages = 1
    env.default_ocr = {"text": "a" * 5000}
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert len(r["text"]) == len("[strana 1]\n") + 5000
    assert r["say"] == "Tekst iz PDF-a (1 str.):\n" + r["text"][:3000]
    assert len(r["pages"][0]["text"]) == 5000


def test_pages_sorted_by_filename(env, monkeypatch):
    def fake_run(argv, **kw):
        for n in ("p-10.png", "p-02.png", "p-01.png"):
            with open(os.path.join(os.path.dirname(argv[-1]), n), "wb") as f:
                f.write(b"x")

    monkeypatch.setattr(subprocess, "run", fake_run)
    r = ocr_pdf_router(make_h(env), "/x/d.pdf")
    assert [c[0] for c in env.ocr_calls] == ["p-01.png", "p-02.png", "p-10.png"]
    assert [p["page"] for p in r["pages"]] == [1, 2, 3]


def test_tempdir_cleaned(env):
    ocr_pdf_router(make_h(env), "/x/d.pdf")
    td = os.path.dirname(env.run_calls[0][0][-1])
    assert not os.path.exists(td)


def test_harness_wrapper_forwards(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    seen = {}

    def core(harness, path, **kw):
        seen["harness"], seen["path"], seen["kw"] = harness, path, kw
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(gh, "ocr_pdf_router_core", core)
    assert gh.ocr_pdf_router("/a.pdf") == {"ok": True, "sentinel": 1}
    assert seen["harness"] is gh
    assert seen["path"] == "/a.pdf"
    assert seen["kw"] == {"lang": "bos+eng", "psm": 11, "max_pages": 5}
    gh.ocr_pdf_router("/b.pdf", "eng", 6, 9)
    assert seen["kw"] == {"lang": "eng", "psm": 6, "max_pages": 9}
    gh.ocr_pdf_router("/c.pdf", max_pages=2, lang="hrv")
    assert seen["kw"] == {"lang": "hrv", "psm": 11, "max_pages": 2}
