# -*- coding: utf-8 -*-
"""Regression: green harness auto-test must clear stale trajectory test_failed gate.

Live bench9_2181 parse_duration (sid bench-f7e9bda2-parse_duration): model fixed app.py,
ran `python -m unittest test_app.py` -> rc=5 / NO TESTS RAN, then harness CODE_AUTO_VERIFY_V1
ran `python3 -m pytest -q` on the final files -> rc=0 PASS. The PASS was only appended to
`say`, not recorded in `traj`, so gama_verifier/P1B still returned gate=test_failed.
"""
from pathlib import Path

import gama_harness as g
import gama_verifier as v

ROOT = Path(__file__).resolve().parents[2]


def _stale_traj(tmp_path):
    app = tmp_path / "app.py"
    app.write_text(
        "def parse_duration(text):\n"
        "    if not text or len(text) < 2:\n"
        "        raise ValueError(text)\n"
        "    suffix = text[-1]\n"
        "    value = int(text[:-1])\n"
        "    if suffix == 's':\n"
        "        return value\n"
        "    if suffix == 'm':\n"
        "        return value * 60\n"
        "    if suffix == 'h':\n"
        "        return value * 3600\n"
        "    raise ValueError(suffix)\n",
        encoding="utf-8",
    )
    (tmp_path / "test_app.py").write_text(
        "from app import parse_duration\n\n"
        "def test_case():\n"
        "    assert parse_duration('90s') == 90\n"
        "    assert parse_duration('2m') == 120\n"
        "    assert parse_duration('1h') == 3600\n",
        encoding="utf-8",
    )
    return [
        {"tool": "fs_edit", "args": {"path": str(app)}, "ok": True},
        {"tool": "test_run", "args": {"cmd": "python -m unittest test_app.py", "cwd": str(tmp_path)},
         "ok": False, "rc": 5, "out": "Ran 0 tests in 0.000s\n\nNO TESTS RAN"},
    ]


def test_auto_verify_entry_clears_stale_test_failed_gate(tmp_path):
    traj = _stale_traj(tmp_path)
    text = "Fix parse_duration in app.py and verify with python3 test_app.py"

    assert g._failed_test_after_last_green(traj) is True
    before = v.verify(text, traj, {"verified": False}, code_task=True, write_intent=True)
    assert before["status"] == "failed"
    assert before["gate"] == "test_failed"

    vr = {"ok": True, "rc": 0, "cmd": "/usr/bin/python3 -m pytest -q",
          "out": "1 passed in 0.02s", "ms": 790}
    entry = g._auto_verify_traj_entry(str(tmp_path), vr)
    assert entry is not None
    assert entry["tool"] == "test_run" and entry["ok"] is True and entry["rc"] == 0
    assert "pytest" in entry["args"]["cmd"]
    traj.append(entry)

    assert g._failed_test_after_last_green(traj) is False
    after = v.verify(text, traj, {"verified": False}, code_task=True, write_intent=True)
    assert after["status"] == "verified"
    assert after["gate"] == ""
    ev = g._evidence_verify(text, traj)
    assert ev["verified"] is True
    assert ev["rc"] == 0


def test_auto_verify_entry_rejects_unverified_or_empty_results(tmp_path):
    bad = [
        {"ok": False, "rc": 1, "cmd": "/usr/bin/python3 -m pytest -q", "out": "1 failed"},
        {"ok": True, "rc": 1, "cmd": "/usr/bin/python3 -m pytest -q", "out": "1 failed"},
        {"ok": True, "rc": 0, "cmd": "", "out": "1 passed"},
        {"ok": None, "rc": 5, "cmd": "/usr/bin/python3 -m pytest -q", "out": "NO TESTS RAN"},
        "not-a-dict",
    ]
    for vr in bad:
        assert g._auto_verify_traj_entry(str(tmp_path), vr) is None
    traj = _stale_traj(tmp_path)
    assert g._auto_verify_traj_entry(str(tmp_path), bad[0]) is None
    # rejected auto-verify must not manufacture evidence
    assert g._failed_test_after_last_green(traj) is True


def test_code_auto_verify_hook_records_traj_evidence_and_keeps_anchors():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8") + "\n" + (
        ROOT / "gama_core" / "agent" / "run_agent_core.py").read_text(encoding="utf-8")
    block = src[src.index('if _vr.get("ok"):'):src.index('AUTO_VERIFY_OK: test je prosao')]
    assert "_auto_verify_traj_entry(_proj, _vr)" in block
    assert "traj.append(_ave)" in block
    assert "**Auto-test:**" in block
    assert "def _probe_local_cdp" in src
    assert "def _cdp_script" in src
    brain_hdr_src = (ROOT / "gama_core" / "memory" / "brain_hdr.py").read_text(encoding="utf-8")
    assert "/etc/memory.token" in brain_hdr_src
