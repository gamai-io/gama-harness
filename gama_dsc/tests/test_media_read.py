# -*- coding: utf-8 -*-
import base64

import gama_media_read as media


def test_media_kind_and_info_for_header_files(tmp_path, monkeypatch):
    png = tmp_path / "sample.bin"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x")
    wav = tmp_path / "sample.wav"
    wav.write_bytes(b"RIFF" + b"\x00" * 4 + b"WAVE" + b"fmt ")
    mp4 = tmp_path / "sample.mp4"
    mp4.write_bytes(b"\x00\x00\x00\x18ftypisom" + b"x")
    unknown = tmp_path / "sample.dat"
    unknown.write_bytes(b"plain")
    monkeypatch.setattr(media, "_duration", lambda path: None)

    assert media.media_kind(png) == "image"
    assert media.media_kind(wav) == "audio"
    assert media.media_kind(mp4) == "video"
    assert media.media_kind(unknown) == "other"
    assert media.media_kind(tmp_path / "missing.mp4") is None
    assert media.media_info(wav)["mime"] == "audio/wav"
    assert media.media_info(mp4)["bytes"] == mp4.stat().st_size


def test_media_data_url_limit_and_token_estimate(tmp_path):
    png = tmp_path / "image.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\nabc")
    result = media.media_data_url(png)
    assert result["ok"] and result["data_url"].startswith("data:image/png;base64,")
    assert base64.b64decode(result["data_url"].split(",", 1)[1]) == png.read_bytes()
    assert not media.media_data_url(png, max_bytes=1)["ok"]
    assert not media.media_data_url(tmp_path / "nope.png")["ok"]
    assert media.media_tokens_estimate({"type": "image", "data": "x"}) == 1000
    assert media.media_tokens_estimate({"type": "audio", "bytes": 20_000_000}) == 4000
    assert media.media_tokens_estimate({"content": [{"type": "video", "bytes": 1_000_000}]}) == 500
