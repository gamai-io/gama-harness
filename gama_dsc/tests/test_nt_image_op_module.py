"""Offline characterization tests for gama_nt_image_op.nt_image_op and harness wrapper g._nt_image_op."""
import builtins
import os
import sys
import time as _time
import types

import pytest

import gama_nt_image_op as mod
import gama_harness as g


def make_harness(tmp_path, allow=True, out_allowed=True, **over):
    """Fake harness: _nt_in_roots maps path as-is when allowed; records calls."""
    calls = {"in": [], "out_dir": 0}

    def in_roots(path, create=False):
        calls["in"].append((path, create))
        if not path:
            return ""
        if create:
            return path if out_allowed else ""
        return path if allow else ""

    def out_dir():
        calls["out_dir"] += 1
        return str(tmp_path)

    h = types.SimpleNamespace(_nt_in_roots=in_roots, _nt_out_dir=out_dir, os=os, time=_time)
    h.calls = calls
    for k, v in over.items():
        setattr(h, k, v)
    return h


def make_png(path, size=(40, 20), mode="RGB"):
    Image = pytest.importorskip("PIL.Image")
    im = Image.new(mode, size, (200, 10, 10) if mode == "RGB" else (200, 10, 10, 128))
    im.save(str(path), format="PNG")
    return str(path)


# ---------- validation (no PIL needed) ----------

def test_empty_path_is_403(tmp_path):
    h = make_harness(tmp_path)
    r = mod.nt_image_op(h, {})
    assert r == {"ok": False, "code": 403, "err": "image not allowed or does not exist: "}


def test_path_outside_roots_403(tmp_path):
    h = make_harness(tmp_path, allow=False)
    r = mod.nt_image_op(h, {"path": "/etc/x.png"})
    assert r["ok"] is False and r["code"] == 403
    assert "/etc/x.png" in r["err"]


def test_missing_file_404(tmp_path):
    h = make_harness(tmp_path)
    r = mod.nt_image_op(h, {"path": str(tmp_path / "nope.png")})
    assert r["ok"] is False and r["code"] == 404


def test_directory_is_404(tmp_path):
    h = make_harness(tmp_path)
    assert mod.nt_image_op(h, {"path": str(tmp_path)})["code"] == 404


def test_path_is_stripped_and_str_coerced(tmp_path):
    h = make_harness(tmp_path)
    mod.nt_image_op(h, {"path": "  /x/y.png  "})
    assert h.calls["in"][0] == ("/x/y.png", False)


def test_invalid_action(tmp_path):
    f = tmp_path / "a.png"
    f.write_bytes(b"x")
    h = make_harness(tmp_path)
    r = mod.nt_image_op(h, {"path": str(f), "action": "flip"})
    assert r == {"ok": False, "err": "action: resize|crop|rotate|thumb|convert"}
    assert h.calls["out_dir"] == 0


def test_missing_pil(tmp_path, monkeypatch):
    f = tmp_path / "a.png"
    f.write_bytes(b"x")
    real = builtins.__import__

    def fake(name, *a, **k):
        if name == "PIL" or name.startswith("PIL."):
            raise ImportError("no PIL here")
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake)
    h = make_harness(tmp_path)
    r = mod.nt_image_op(h, {"path": str(f), "action": "RESIZE"})
    assert r == {"ok": False, "err": "PIL: no PIL here"}
    assert h.calls["out_dir"] == 0


def test_out_not_allowed(tmp_path):
    make_png(tmp_path / "a.png")
    h = make_harness(tmp_path, out_allowed=False)
    r = mod.nt_image_op(h, {"path": str(tmp_path / "a.png"), "out": "/root/bad.png"})
    assert r == {"ok": False, "code": 403, "err": "out not allowed: /root/bad.png"}
    assert h.calls["out_dir"] == 1


def test_default_out_name(tmp_path):
    make_png(tmp_path / "a.PNG")
    t = types.SimpleNamespace(time=lambda: 1234.5)
    h = make_harness(tmp_path, time=t)
    h.calls["in"].clear()
    # out not allowed so we can inspect the generated name without writing /tmp
    h2 = make_harness(tmp_path, out_allowed=False, time=t)
    r = mod.nt_image_op(h2, {"path": str(tmp_path / "a.PNG"), "action": "rotate"})
    assert h2.calls["in"][-1] == ("/tmp/img_rotate_1234500.png", True)
    assert r["code"] == 403


def test_default_out_convert_forces_png(tmp_path):
    f = tmp_path / "a.jpg"
    make_png(f)
    t = types.SimpleNamespace(time=lambda: 1.0)
    h = make_harness(tmp_path, out_allowed=False, time=t)
    mod.nt_image_op(h, {"path": str(f), "action": "convert"})
    assert h.calls["in"][-1] == ("/tmp/img_convert_1000.png", True)


def test_default_out_no_ext_uses_png(tmp_path):
    f = tmp_path / "noext"
    make_png(f)
    t = types.SimpleNamespace(time=lambda: 2.0)
    h = make_harness(tmp_path, out_allowed=False, time=t)
    mod.nt_image_op(h, {"path": str(f)})  # default action thumb
    assert h.calls["in"][-1] == ("/tmp/img_thumb_2000.png", True)


# ---------- processing (PIL) ----------

def run(tmp_path, args, **kw):
    pytest.importorskip("PIL")
    src = make_png(tmp_path / "src.png", **kw)
    h = make_harness(tmp_path)
    a = {"path": src, "out": str(tmp_path / "out.png")}
    a.update(args)
    return mod.nt_image_op(h, a)


def test_resize_both(tmp_path):
    r = run(tmp_path, {"action": "resize", "w": 10, "h": 5})
    assert r["ok"] is True
    assert r["path"] == str(tmp_path / "out.png")
    assert (r["action"], r["format"], r["from"]) == ("resize", "PNG", [40, 20])
    assert (r["width"], r["height"]) == (10, 5)
    assert r["bytes"] == os.path.getsize(r["path"])


def test_resize_only_w_keeps_ratio(tmp_path):
    r = run(tmp_path, {"action": "resize", "w": 20})
    assert (r["width"], r["height"]) == (20, 10)


def test_resize_only_h_keeps_ratio(tmp_path):
    r = run(tmp_path, {"action": "resize", "h": 10})
    assert (r["width"], r["height"]) == (20, 10)


def test_resize_without_dims(tmp_path):
    assert run(tmp_path, {"action": "resize"}) == {"ok": False, "err": "resize trazi w i/ili h"}


def test_resize_invalid_numbers_default_zero(tmp_path):
    r = run(tmp_path, {"action": "resize", "w": "abc", "h": None})
    assert r["err"] == "resize trazi w i/ili h"


def test_resize_string_numbers(tmp_path):
    r = run(tmp_path, {"action": "resize", "w": "8", "h": "4"})
    assert (r["width"], r["height"]) == (8, 4)


def test_thumb_default_keeps_small_image(tmp_path):
    r = run(tmp_path, {})
    assert r["action"] == "thumb" and (r["width"], r["height"]) == (40, 20)


def test_thumb_shrinks_preserving_ratio(tmp_path):
    r = run(tmp_path, {"action": "thumb", "w": 10, "h": 10})
    assert (r["width"], r["height"]) == (10, 5)


def test_thumb_nonpositive_clamped(tmp_path):
    r = run(tmp_path, {"action": "thumb", "w": -5, "h": 0})
    assert r["ok"] is True and r["width"] >= 1 and r["height"] >= 1


def test_crop(tmp_path):
    r = run(tmp_path, {"action": "crop", "x": 5, "y": 2, "w": 10, "h": 8})
    assert (r["width"], r["height"], r["from"]) == (10, 8, [40, 20])


def test_crop_requires_dims(tmp_path):
    assert run(tmp_path, {"action": "crop", "w": 10}) == {"ok": False, "err": "crop trazi x,y,w,h"}
    assert run(tmp_path, {"action": "crop", "w": 0, "h": 5})["ok"] is False


def test_rotate_expands(tmp_path):
    r = run(tmp_path, {"action": "rotate", "angle": 90})
    assert (r["width"], r["height"]) == (20, 40)


def test_rotate_angle_falls_back_to_w(tmp_path):
    r = run(tmp_path, {"action": "rotate", "w": 90})
    assert (r["width"], r["height"]) == (20, 40)


def test_rotate_requires_angle(tmp_path):
    assert run(tmp_path, {"action": "rotate"}) == {"ok": False, "err": "rotate trazi angle (ili w)"}
    assert run(tmp_path, {"action": "rotate", "angle": "x"})["ok"] is False


def test_convert_to_jpg_rgba_flattened(tmp_path):
    r = run(tmp_path, {"action": "convert", "out": str(tmp_path / "o.jpg")}, mode="RGBA")
    assert r["ok"] is True and r["format"] == "JPEG"
    assert (r["width"], r["height"]) == (40, 20)
    from PIL import Image
    assert Image.open(r["path"]).format == "JPEG"


def test_convert_jpeg_ext_and_upper_action(tmp_path):
    r = run(tmp_path, {"action": " Convert ", "out": str(tmp_path / "o.jpeg")})
    assert r["format"] == "JPEG" and r["action"] == "convert"


def test_convert_to_gif(tmp_path):
    r = run(tmp_path, {"action": "convert", "out": str(tmp_path / "o.gif")})
    assert r["ok"] is True and r["format"] == "GIF"


def test_out_without_ext_defaults_png_format_error(tmp_path):
    # "noext" -> format "PNG" fallback, PIL saves fine with explicit format
    r = run(tmp_path, {"action": "convert", "out": str(tmp_path / "noext")})
    assert r["ok"] is True and r["format"] == "PNG"


def test_unknown_format_reports_error(tmp_path):
    r = run(tmp_path, {"action": "convert", "out": str(tmp_path / "o.zzz")})
    assert r["ok"] is False
    assert r["err"].startswith("image_op convert: ")


def test_corrupt_image_error(tmp_path):
    pytest.importorskip("PIL")
    f = tmp_path / "bad.png"
    f.write_bytes(b"not an image")
    h = make_harness(tmp_path)
    r = mod.nt_image_op(h, {"path": str(f), "out": str(tmp_path / "o.png"), "action": "resize", "w": 5})
    assert r["ok"] is False and r["err"].startswith("image_op resize: ")
    assert len(r["err"]) <= len("image_op resize: ") + 200


def test_out_created_with_create_flag(tmp_path):
    r = run(tmp_path, {"action": "thumb"})
    assert r["ok"]


# ---------- wrapper ----------

def test_wrapper_forwards_live_harness(monkeypatch):
    seen = {}

    def fake(h, args):
        seen["h"], seen["args"] = h, args
        return {"ok": "sentinel"}

    monkeypatch.setattr(g, "_nt_image_op_core", fake)
    a = {"path": "x"}
    assert g._nt_image_op(a) == {"ok": "sentinel"}
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["args"] is a


def test_wrapper_live_validation():
    r = g._nt_image_op({"path": ""})
    assert r["ok"] is False and r["code"] in (403, 404)
