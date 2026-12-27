# -*- coding: utf-8 -*-
import copy
from gama_media_recovery import (is_media_limit_error, estimate_media_bytes,
                                 trim_old_media, recover_payload)


def img(n=1000):
    return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * n}}


def msgs():
    return [
        {"role": "user", "content": [{"type": "text", "text": "old"}, img()]},
        {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                                                               "function": {"name": "f", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "c1", "content": [img(500)]},
        {"role": "user", "content": [{"type": "text", "text": "new"}, img(200),
                                     {"type": "image_url", "image_url": {"url": "https://x/y.png"}}]},
    ]


def test_error_detection():
    assert is_media_limit_error(413, "")
    assert is_media_limit_error(400, "Too many images in request")
    assert is_media_limit_error(400, "payload size exceeded")
    assert not is_media_limit_error(400, "invalid json")
    assert not is_media_limit_error(500, "image")
    assert not is_media_limit_error(None, "image")


def test_estimate_ignores_remote_urls():
    assert estimate_media_bytes(msgs()) > 1700
    assert estimate_media_bytes([{"role": "user", "content": "hi"}]) == 0


def test_trim_keeps_pairing_and_text_no_mutation():
    m = msgs()
    orig = copy.deepcopy(m)
    new, removed, saved = trim_old_media(m, keep_last=1)
    assert m == orig
    assert removed == 2 and saved > 1500
    assert new[0]["content"][0]["text"] == "old"
    assert new[1]["tool_calls"] == m[1]["tool_calls"]
    assert new[2]["tool_call_id"] == "c1" and new[2]["content"]
    assert new[3] == m[3]


def test_anthropic_and_audio_parts():
    m = [{"role": "user", "content": [{"type": "image", "source": {"type": "base64", "data": "zz"}},
                                      {"type": "input_audio", "input_audio": {"data": "qq", "format": "wav"}}]},
         {"role": "user", "content": "plain"}]
    new, removed, _ = trim_old_media(m, keep_last=0)
    assert removed == 2 and all(p["type"] == "text" for p in new[0]["content"])


def test_recover_payload():
    r = recover_payload(msgs(), 413, "")
    assert r["recovered"] and r["removed"] == 2
    r = recover_payload(msgs(), 400, "bad json")
    assert not r["recovered"] and r["removed"] == 0
    r = recover_payload(msgs(), 413, "", keep_last=1, max_bytes=10)
    assert r["removed"] == 3
