# -*- coding: utf-8 -*-
import gama_acp as acp


def test_quota_exhausted_recognizes_provider_shapes():
    assert acp._quota_exhausted({"err": "quota exhausted"})
    assert acp._quota_exhausted({"error": {"status": 429}})
    assert acp._quota_exhausted({"message": "token-cost budget exceeded"})
    assert not acp._quota_exhausted({"ok": False, "err": "temporary network error"})


def test_run_prompt_returns_jsonrpc_quota_error(monkeypatch):
    sent = []

    class Capture:
        def notify(self, *args):
            pass

        def error(self, *args):
            sent.append(args)

        def result(self, *args):
            sent.append(("result",) + args)

    monkeypatch.setattr(acp, "OUT", Capture())
    monkeypatch.setattr(acp, "_chat_stream",
                        lambda *args, **kwargs: (True, 429, {"ok": False,
                            "err": "provider quota exceeded; token=secret"}))
    session = {"sid": "acp:test", "busy": False, "cancelled": False}

    acp.run_prompt(7, session, "hello")

    assert sent == [(7, -32003, "quota exhausted", {"http": 429, "reason": "quota_exhausted"})]
    assert session["busy"] is False
