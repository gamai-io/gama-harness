"""Regression tests for two pre-existing runtime bugs found during slice 4 audit."""
import concurrent.futures
import time

import gama_permissions as perm
import gama_cluster_api as ca


def test_shell_segments_advances_over_newlines():
    segs = perm._shell_segments("echo a\nrm -rf /tmp/x\n&& echo b")
    assert segs == ["echo a", "rm -rf /tmp/x", "echo b"]
    assert perm._shell_segments("a\n\nb") == ["a", "b"]
    assert perm._shell_segments("\n") == [""]  # fallback: segs or [s.strip()]


def test_cluster_call_breaker_does_not_deadlock(monkeypatch):
    monkeypatch.setattr(ca, "token", lambda: "tok")
    monkeypatch.setitem(ca._STATE, "bad_until", time.time() + 60)
    monkeypatch.setitem(ca._STATE, "err", 0)
    monkeypatch.setitem(ca._STATE, "last_err", "")
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        fut = ex.submit(ca._call, [{"role": "user", "content": "hi"}], "m", 10, 0.2, 1)
        assert fut.result(timeout=2) == ""
    assert ca._STATE["err"] == 1
    assert ca._STATE["last_err"] == "breaker aktivan (429)"
