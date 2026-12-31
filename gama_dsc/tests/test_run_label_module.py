"""Offline characterization tests for gama_run_label.run_label and harness wrapper."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_run_label as m  # noqa: E402


class FakeHarness:
    pass


H = FakeHarness()
OKT = {"ok": True}
BADT = {"ok": False}


def L(out):
    return m.run_label(H, out)


def test_ok_verified():
    assert L({"ok": True, "verified": True}) == "ok_verified"


def test_ok_unverified():
    assert L({"ok": True}) == "ok_unverified"
    assert L({"ok": True, "verified": False}) == "ok_unverified"


def test_ok_precedes_stopped():
    assert L({"ok": 1, "stopped": True}) == "ok_unverified"


def test_stopped():
    assert L({"stopped": True, "probe_flail": True}) == "stopped"


def test_probe_flail():
    assert L({"probe_flail": 1, "timeout": True}) == "probe_flail"


@pytest.mark.parametrize("note", ["max_steps_final", "max_steps_partial"])
def test_max_steps(note):
    assert L({"note": note, "timeout": True}) == "max_steps"


def test_other_note_not_max_steps():
    assert L({"note": "max_steps_x", "trajectory": [OKT]}) == "other"


def test_timeout():
    assert L({"timeout": True, "missing": ["x"]}) == "timeout"


def test_missing():
    assert L({"missing": ["a"], "trajectory": [BADT]}) == "unverified_claim"


def test_tools_failed():
    assert L({"trajectory": [BADT, {}]}) == "tools_failed"


def test_no_tool():
    assert L({}) == "no_tool"
    assert L({"trajectory": []}) == "no_tool"
    assert L({"trajectory": None}) == "no_tool"


def test_trajectory_nondict_entries_filtered():
    assert L({"trajectory": ["a", 1, None]}) == "no_tool"
    assert L({"trajectory": ["a", OKT]}) == "other"


def test_failstreak():
    assert L({"trajectory": [OKT], "engine": "failstreak_best_effort"}) == "failstreak"


def test_other():
    assert L({"trajectory": [OKT], "engine": "x"}) == "other"


@pytest.mark.parametrize("out", [None, "", "text", b"bytes", [], 0, "héllo ✓", ["ok"]])
def test_non_dict_shapes(out):
    assert L(out) == "no_tool"


def test_unicode_note():
    assert L({"note": "максимум ✓", "trajectory": [OKT]}) == "other"


def test_malformed_trajectory_not_iterable_returns_unknown():
    assert L({"trajectory": 5}) == "unknown"


def test_malformed_note_str_raises_unknown():
    class Bad:
        def __str__(self):
            raise ValueError("x")

    assert L({"note": Bad()}) == "unknown"


def test_harness_ignored():
    assert m.run_label(None, {"ok": True, "verified": 1}) == "ok_verified"


def test_wrapper_forwards(monkeypatch):
    import gama_harness as gh

    calls = []

    def fake(h, out):
        calls.append((h, out))
        return "sentinel"

    monkeypatch.setattr(gh, "_run_label_core", fake)
    o = {"ok": True}
    assert gh._run_label(o) == "sentinel"
    assert calls == [(gh, o)]


def test_wrapper_real():
    import gama_harness as gh

    assert gh._run_label({"ok": True, "verified": True}) == "ok_verified"
    assert gh._run_label(None) == "no_tool"
