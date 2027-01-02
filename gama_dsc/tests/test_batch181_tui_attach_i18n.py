"""Batch 181 offline tests: TUI attachments (multipart upload) + i18n (bs/en)."""
import io
import json
import queue
import re
import urllib.error

import pytest

import gama_tui as tui

TOKEN = "tok-SECRET-181"


def _parts(body, ctype):
    boundary = ctype.split("boundary=", 1)[1].encode()
    segs = body.split(b"--" + boundary)
    assert segs[0] == b""
    assert segs[-1] == b"--\r\n"
    return segs[1:-1]


def test_multipart_framing():
    body, ct = tui.build_multipart_upload("sid-1", "a.txt", b"hello")
    assert ct.startswith("multipart/form-data; boundary=----gama")
    p = _parts(body, ct)
    assert len(p) == 2
    assert p[0] == b'\r\nContent-Disposition: form-data; name="sid"\r\n\r\nsid-1\r\n'
    assert b'name="file"; filename="a.txt"' in p[1]
    assert b"Content-Type: text/plain\r\n\r\nhello\r\n" in p[1]


def test_multipart_binary_and_boundary_unique():
    data = bytes(range(256)) + b"\r\n--x\r\n"
    b1, c1 = tui.build_multipart_upload("s", "blob.bin", data)
    b2, c2 = tui.build_multipart_upload("s", "blob.bin", data)
    assert c1 != c2
    assert b"\r\n\r\n" + data + b"\r\n--" in b1
    assert b"Content-Type: " in b1


def test_multipart_str_data_and_explicit_ctype_and_none():
    b, _ = tui.build_multipart_upload("s", "x.bin", "čšž", content_type="image/png")
    assert "čšž".encode() in b and b"Content-Type: image/png" in b
    b, _ = tui.build_multipart_upload("s", "x.bin", None, content_type="a\r\nb")
    assert b"Content-Type: application/octet-stream" in b


def test_multipart_filename_injection_sanitized():
    b, _ = tui.build_multipart_upload("s", 'ev"il\r\nX: y/../..\\p.txt', b"d")
    assert b"\r\nX: y" not in b
    m = re.search(rb'filename="([^"]*)"', b)
    assert m and b"/" not in m.group(1) and b"\\" not in m.group(1)
    b, _ = tui.build_multipart_upload("s", "", b"d")
    assert b'filename="file"' in b


@pytest.mark.parametrize("raw,exp", [
    ("/a/b/c.txt", "c.txt"),
    ("a\\b\\c.txt", "c.txt"),
    ("", ""), (".", ""), ("..", ""), ("...", ""),
    ("my file (1).txt", "my file _1_.txt"),
    ("x\x00y.txt", "xy.txt"),
])
def test_sanitize_filename(raw, exp):
    assert tui._sanitize_attachment_filename(raw) == exp


def test_sanitize_filename_length():
    assert len(tui._sanitize_attachment_filename("a" * 500 + ".txt")) <= 180


def test_upload_missing_file(tmp_path):
    r = tui.upload_attachment(str(tmp_path / "nope.txt"), "s", token=TOKEN, base="http://127.0.0.1:1")
    assert r["ok"] is False and "not found" in r["err"]


def test_upload_bad_base(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("x")
    r = tui.upload_attachment(str(p), "s", token=TOKEN, base="http://evil.example.com")
    assert r["ok"] is False and "refusing" in r["err"]


def test_upload_oversize(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TUI_ATTACH_MAX_MB", "0.001")
    p = tmp_path / "big.bin"
    p.write_bytes(b"x" * 4096)
    called = []
    monkeypatch.setattr(tui, "_stream_open", lambda *a, **k: called.append(1))
    r = tui.upload_attachment(str(p), "s", base="http://127.0.0.1:1")
    assert r["ok"] is False and "too large" in r["err"] and r["size"] == 4096
    assert not called


class FakeResp:
    def __init__(self, obj, status=200):
        self._b = json.dumps(obj).encode()
        self.status = status

    def read(self, n=-1):
        return self._b

    def close(self):
        pass


def test_upload_success_and_request_shape(tmp_path, monkeypatch):
    p = tmp_path / "pic.png"
    p.write_bytes(b"\x89PNG\r\n")
    seen = {}

    def fake_open(req, base, timeout):
        seen["req"] = req
        return FakeResp({"ok": True, "filename": "pic.png", "size": 6, "path": "/srv/pic.png"})

    monkeypatch.setattr(tui, "_stream_open", fake_open)
    r = tui.upload_attachment(str(p), "sid-9", token=TOKEN, base="http://127.0.0.1:1")
    assert r["ok"] is True and r["filename"] == "pic.png" and r["size"] == 6
    assert r["mime_type"] == "image/png" and r["is_image"] is True and r["is_audio"] is False
    assert r["path"] == "/srv/pic.png"
    req = seen["req"]
    assert req.full_url == "http://127.0.0.1:1/session/upload"
    assert req.get_method() == "POST"
    assert req.get_header("X-token") == TOKEN
    assert req.get_header("Content-type").startswith("multipart/form-data; boundary=")
    assert b'name="sid"\r\n\r\nsid-9' in req.data and b"\x89PNG\r\n" in req.data


def test_upload_http_error_scrubs_token(tmp_path, monkeypatch):
    p = tmp_path / "a.txt"
    p.write_text("x")

    def boom(req, base, timeout):
        raise urllib.error.HTTPError(
            req.full_url, 403, "no", {},
            io.BytesIO(json.dumps({"err": "bad token " + TOKEN}).encode()))

    monkeypatch.setattr(tui, "_stream_open", boom)
    r = tui.upload_attachment(str(p), "s", token=TOKEN, base="http://127.0.0.1:1")
    assert r["ok"] is False and r["status"] == 403
    assert TOKEN not in r["err"] and "***" in r["err"]


def test_upload_generic_exception_scrubbed(tmp_path, monkeypatch):
    p = tmp_path / "a.txt"
    p.write_text("x")

    def boom(req, base, timeout):
        raise OSError("conn " + TOKEN)

    monkeypatch.setattr(tui, "_stream_open", boom)
    r = tui.upload_attachment(str(p), "s", token=TOKEN, base="http://127.0.0.1:1")
    assert r["ok"] is False and TOKEN not in r["err"]


# ---- stream_chat_events payload ----
class _SseResp:
    status = 200

    def __init__(self):
        self.headers = {}

    def read(self, *a):
        return b""

    def readline(self, *a):
        return b""

    def __iter__(self):
        return iter(())

    def close(self):
        pass


def _capture_payload(monkeypatch, **kw):
    seen = {}

    def fake_open(req, base, timeout):
        seen["data"] = json.loads(req.data.decode())
        return _SseResp()

    monkeypatch.setattr(tui, "_stream_open", fake_open)
    tui.stream_chat_events("hi", "sid", base="http://127.0.0.1:1", token=TOKEN, **kw)
    return seen["data"]


def test_stream_payload_files_only_when_nonempty(monkeypatch):
    assert "files" not in _capture_payload(monkeypatch)
    assert "files" not in _capture_payload(monkeypatch, files=[])
    assert "files" not in _capture_payload(monkeypatch, files=["", "  "])
    assert _capture_payload(monkeypatch, files=["a.txt", "b.png"])["files"] == ["a.txt", "b.png"]
    assert _capture_payload(monkeypatch, files="one.txt")["files"] == ["one.txt"]


# ---- App ----
@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    a = tui.App.__new__(tui.App)
    a.token = TOKEN
    a.base = "http://127.0.0.1:1"
    a.sid = "sid-1"
    a.lines = []
    a.blocks = []
    a.agent_mode = "build"
    a.q = queue.Queue()
    a.history = []
    a.attachments = []
    a.lang = "bs"
    a.config = tui.default_config()
    a._cfg_path = str(tmp_path / "cfg.json")
    for n in ("_persist_sid", "update_statusline"):
        monkeypatch.setattr(a, n, lambda *x, **k: None, raising=False)
    added = []
    monkeypatch.setattr(a, "add", lambda s, *x, **k: added.append(str(s)), raising=False)
    a.added = added
    return a


def _fake_upload(monkeypatch, calls=None, **over):
    def fake(path, sid, token="", base="", timeout=60):
        if calls is not None:
            calls.append((path, sid, token, base))
        r = {"ok": True, "filename": path.split("/")[-1], "size": 3,
             "mime_type": "text/plain", "is_image": False, "is_audio": False}
        r.update(over)
        return r

    monkeypatch.setattr(tui, "upload_attachment", fake)


def test_slash_attach_detach_list(app, monkeypatch):
    calls = []
    _fake_upload(monkeypatch, calls)
    app.handle_slash("/attach /tmp/a.txt")
    app.handle_slash('/prilog "/tmp/b.txt"')
    assert calls[0] == ("/tmp/a.txt", "sid-1", TOKEN, "http://127.0.0.1:1")
    assert calls[1][0] == "/tmp/b.txt"
    assert [a["filename"] for a in app.attachments] == ["a.txt", "b.txt"]
    assert app.status_state()["attachments"] == ["a.txt", "b.txt"]
    app.added.clear()
    app.handle_slash("/attachments")
    assert app.added[0] == "[attachments] 2:" and any("a.txt" in s for s in app.added)
    app.handle_slash("/detach a.txt")
    assert [a["filename"] for a in app.attachments] == ["b.txt"]
    app.handle_slash("/detach zzz")
    assert "nema: zzz" in app.added[-1]
    app.handle_slash("/detach all")
    assert app.attachments == [] and "(1)" in app.added[-1]
    app.handle_slash("/detach")
    assert "nema priloga" in app.added[-1]


def test_slash_attach_reattach_dedupes_and_usage(app, monkeypatch):
    _fake_upload(monkeypatch)
    app.handle_slash("/attach /x/a.txt")
    app.handle_slash("/attach /y/a.txt")
    assert len(app.attachments) == 1
    app.handle_slash("/attach")
    assert "koristi" in app.added[-1]


def test_slash_attach_error_scrubbed(app, monkeypatch):
    _fake_upload(monkeypatch, ok=False, err="denied " + TOKEN)
    app.handle_slash("/attach /tmp/a.txt")
    assert app.attachments == []
    assert "greska" in app.added[-1] and TOKEN not in app.added[-1]


def test_lang_switch_and_persist(app):
    app.handle_slash("/lang")
    assert app.added[-1] == "[lang] bs"
    app.handle_slash("/lang en")
    assert app.lang == "en"
    assert json.load(open(app._cfg_path))["lang"] == "en"
    assert tui.load_config(app._cfg_path)["lang"] == "en"
    app.handle_slash("/detach")
    assert "no attachments" in app.added[-1]
    app.handle_slash("/jezik xx")
    assert "unknown 'xx'" in app.added[-1] and app.lang == "en"
    app.handle_slash("/lang bosanski")
    assert app.lang == "bs" and tui.load_config(app._cfg_path)["lang"] == "bs"


def test_lang_config_defaults_and_invalid(tmp_path):
    assert tui.default_config()["lang"] == "bs"
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"lang": "fr"}))
    assert tui.load_config(str(p))["lang"] == "bs"
    tui.save_config({"lang": "EN"}, str(p))
    assert json.load(open(p))["lang"] == "en"


def test_tr_and_normalize():
    assert tui.normalize_lang("EN_us") == "en" and tui.normalize_lang("x") is None
    assert tui.tr("detach_none", "en") == "[detach] no attachments"
    assert tui.tr("detach_none", "zz") == "[detach] nema priloga"
    assert tui.tr("nope.key", "en") == "nope.key"
    assert tui.tr("detach_all", "en", n=3) == "[detach] all attachments removed (3)"


def test_help_lines():
    assert tui.help_lines("bs") is tui.HELP_LINES
    en = tui.help_lines("en")
    assert en is tui.HELP_LINES_EN and en != tui.HELP_LINES
    assert any("/attach" in x for x in en) and any("/lang" in x for x in en)


def test_palette_lang_labels(app):
    bs = {c[0]: c[1] for c in tui.palette_commands()}
    en = {c[0]: c[1] for c in tui.palette_commands(lang="en")}
    assert {"attach", "attachments", "lang"} <= set(bs)
    assert bs["lang"] == "Jezik bs|en (/lang)" and en["lang"] == "Language bs|en (/lang)"
    assert en["quit"] == "Quit" and bs["quit"] == "Izlaz"
    assert [c[0] for c in tui.palette_commands("lang", lang="en")] == ["lang"]
    app.lang = "en"
    app.palette_filter = "language"
    assert [c[0] for c in app.palette_items()] == ["lang"]


def test_worker_passes_files_and_clears(app, monkeypatch):
    got = {}

    def fake_stream(text, sid, **kw):
        got.update(kw)
        got["text"] = text
        return {"ok": True, "state": {}, "final": ""}

    monkeypatch.setattr(tui, "stream_chat_events", fake_stream)
    app._pending_attach_files = ["a.txt", "b.png"]
    app.worker("hello")
    assert got["files"] == ["a.txt", "b.png"] and got["text"] == "hello"
    assert app._pending_attach_files is None and app.attachments == []


def test_worker_fallback_from_attachments_and_no_files(app, monkeypatch):
    got = {}

    def fake_stream(text, sid, **kw):
        got.clear()
        got.update(kw)
        return {"ok": True, "state": {}, "final": ""}

    monkeypatch.setattr(tui, "stream_chat_events", fake_stream)
    app._pending_attach_files = None
    app.attachments = [{"filename": "c.txt"}]
    app.worker("x")
    assert got["files"] == ["c.txt"] and app.attachments == []
    app.worker("y")
    assert "files" not in got


def test_attachments_cleared_on_sid_changes(app):
    app.attachments = [{"filename": "a.txt", "size": 1, "mime_type": "text/plain"}]
    app._pending_attach_files = ["a.txt"]
    app.new_session()
    assert app.attachments == [] and app._pending_attach_files == []
    app.attachments = [{"filename": "b.txt", "size": 1, "mime_type": "text/plain"}]
    app._pending_attach_files = ["b.txt"]
    app.restore_session("other-sid")
    assert app.sid == "other-sid"
    assert app.attachments == [] and app._pending_attach_files == []
