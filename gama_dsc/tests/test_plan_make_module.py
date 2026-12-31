"""Offline characterization tests for gama_plan_make.plan_make and harness wrapper g._plan_make."""
import os as _os
import re as _real_re
import threading
import time as _real_time
import types

import gama_plan_make as gpm
import gama_harness as g


def make_harness(tmp_path, prune=None, set_steps=None, os_mod=None):
    logs, steps_calls, prune_calls = [], [], []
    plans = str(tmp_path / "plans")

    def _prune():
        prune_calls.append(1)
        if prune:
            raise prune

    def _set_steps(sid, steps):
        steps_calls.append((sid, list(steps)))
        if set_steps:
            raise set_steps

    h = types.SimpleNamespace(
        PLANS_DIR=plans,
        _PLAN_BY_SID={},
        _PLAN_BY_SID_LOCK=threading.Lock(),
        _plan_path=lambda pid: _os.path.join(plans, pid + ".md"),
        _plans_prune=_prune,
        _pv_set_steps=_set_steps,
        _re=_real_re,
        log=lambda msg, lvl="info": logs.append((msg, lvl)),
        os=os_mod or _os,
        time=_real_time,
    )
    h.logs, h.steps_calls, h.prune_calls = logs, steps_calls, prune_calls
    return h


def read(res):
    with open(res["path"], encoding="utf-8") as f:
        return f.read()


def test_basic_result_shape_and_file(tmp_path):
    h = make_harness(tmp_path)
    res = gpm.plan_make(h, "sid1", "Fix bug in /opt/app/main.py; add tests; run suite")
    assert res["ok"] is True
    assert set(res) == {"ok", "plan_id", "path"}
    assert _real_re.fullmatch(r"plan-\d{8}-\d{6}-[0-9a-f]{6}", res["plan_id"])
    assert res["path"] == h._plan_path(res["plan_id"])
    body = read(res)
    assert body.startswith("# Plan %s" % res["plan_id"])
    for sec in ("## Cilj", "## Koraci", "## Fajlovi", "## Rizici", "## Definition of Done"):
        assert sec in body
    assert "- **Sesija:** `sid1`" in body
    assert "Mod:** plan" in body
    assert not _os.path.exists(res["path"] + ".tmp")
    assert h.prune_calls == [1]


def test_goal_whitespace_collapsed_and_truncated(tmp_path):
    h = make_harness(tmp_path)
    res = gpm.plan_make(h, "s", "a   b\n\n c\t d")
    assert "## Cilj\n\na b c d\n" in read(res)
    res = gpm.plan_make(h, "s", "x" * 1000)
    body = read(res)
    assert "x" * 400 in body and "x" * 401 not in body.split("## Koraci")[0]


def test_empty_text_goal_and_default_steps(tmp_path):
    h = make_harness(tmp_path)
    for t in ("", None, "   "):
        res = gpm.plan_make(h, "s", t)
        body = read(res)
        assert "(bez teksta)" in body
        assert "1. Procitati relevantne fajlove" in body
        assert "4. Verifikovati plan" in body
        assert "(nije navedeno; utvrditi citanjem)" in body
    assert len(h.steps_calls[0][1]) == 4


def test_steps_extracted_split_and_filtered(tmp_path):
    h = make_harness(tmp_path)
    text = "- first step here\nsecond step here; third step here. fourth one ok\nabc"
    res = gpm.plan_make(h, "sid", text)
    sid, steps = h.steps_calls[0]
    assert sid == "sid"
    assert steps == ["first step here", "second step here", "third step here.", "fourth one ok"] or \
        steps[:3] == ["first step here", "second step here", "third step here."]
    assert all(len(s) >= 6 for s in steps)
    body = read(res)
    assert "1. first step here" in body
    assert "2. second step here" in body


def test_steps_fewer_than_three_use_defaults(tmp_path):
    h = make_harness(tmp_path)
    gpm.plan_make(h, "s", "only one real step here")
    assert len(h.steps_calls[0][1]) == 4
    assert h.steps_calls[0][1][0].startswith("Procitati")


def test_steps_capped_at_eight_raw_and_220_chars(tmp_path):
    h = make_harness(tmp_path)
    text = "\n".join("step number %d" % i for i in range(20))
    gpm.plan_make(h, "s", text)
    steps = h.steps_calls[0][1]
    assert len(steps) == 8 and steps[-1] == "step number 7"
    h2 = make_harness(tmp_path)
    gpm.plan_make(h2, "s", "\n".join(["y" * 300, "second step", "third step"]))
    assert h2.steps_calls[0][1][0] == "y" * 220


def test_short_steps_skipped_in_raw_window(tmp_path):
    h = make_harness(tmp_path)
    text = "ab\ncd\nlonger step one\nlonger step two\nlonger step three"
    gpm.plan_make(h, "s", text)
    assert h.steps_calls[0][1] == ["longer step one", "longer step two", "longer step three"]


def test_files_extraction_sorted_unique_capped(tmp_path):
    h = make_harness(tmp_path)
    text = "edit /opt/app/z.py and /opt/app/a.py plus main.py main.py README.md and gama_harness.py"
    res = gpm.plan_make(h, "s", text)
    body = read(res)
    fsec = body.split("## Fajlovi")[1].split("## Rizici")[0]
    found = [l for l in fsec.splitlines() if l.startswith("- `")]
    names = [l[3:-1] for l in found]
    assert names == sorted(set(names))
    assert "/opt/app/a.py" in names and "/opt/app/z.py" in names
    assert "main.py" in names and "README.md" in names
    assert names.count("main.py") == 1
    assert "(nije navedeno" not in fsec

    many = " ".join("f%02d.py" % i for i in range(30))
    res = gpm.plan_make(h, "s", many)
    fsec = read(res).split("## Fajlovi")[1].split("## Rizici")[0]
    assert len([l for l in fsec.splitlines() if l.startswith("- `")]) == 12


def test_risks_and_dod_static_text(tmp_path):
    h = make_harness(tmp_path)
    body = read(gpm.plan_make(h, "s", "x"))
    assert "- Nejasni dijelovi zahtjeva mogu promijeniti obim." in body
    assert "- Write alati su blokirani u plan modu" in body
    assert "- Svi navedeni koraci izvrseni i verifikovani dokazom." in body
    assert "- Nema tajni u izlazu" in body
    assert body.endswith("- Nema tajni u izlazu; promjene su minimalne i ciljane.\n")


def test_sid_none_stringified_and_cache_key(tmp_path):
    h = make_harness(tmp_path)
    res = gpm.plan_make(h, None, "text")
    assert "`None`" in read(res)
    assert "" in h._PLAN_BY_SID  # str(None or "") -> ""
    res2 = gpm.plan_make(h, "x" * 300, "text")
    assert ("x" * 120) in h._PLAN_BY_SID
    assert len(next(k for k in h._PLAN_BY_SID if k.startswith("x"))) == 120
    assert "`%s`" % ("x" * 300) in read(res2)


def test_cache_entry_shape(tmp_path):
    h = make_harness(tmp_path)
    t0 = _real_time.time()
    res = gpm.plan_make(h, "sidA", "hello world text")
    e = h._PLAN_BY_SID["sidA"]
    assert set(e) == {"plan_id", "path", "ts"}
    assert e["plan_id"] == res["plan_id"] and e["path"] == res["path"]
    assert t0 <= e["ts"] <= _real_time.time()


def test_cache_overwrites_same_sid(tmp_path):
    h = make_harness(tmp_path)
    r1 = gpm.plan_make(h, "s", "one")
    r2 = gpm.plan_make(h, "s", "two")
    assert len(h._PLAN_BY_SID) == 1
    assert h._PLAN_BY_SID["s"]["plan_id"] == r2["plan_id"] != r1["plan_id"]


def test_cache_pruned_over_500_oldest_removed(tmp_path):
    h = make_harness(tmp_path)
    for i in range(500):
        h._PLAN_BY_SID["old%d" % i] = {"plan_id": "p", "path": "x", "ts": float(i + 1)}
    gpm.plan_make(h, "new", "text")
    assert len(h._PLAN_BY_SID) == 500
    assert "new" in h._PLAN_BY_SID
    assert "old0" not in h._PLAN_BY_SID
    assert "old1" in h._PLAN_BY_SID


def test_cache_prune_tolerates_none_entries(tmp_path):
    h = make_harness(tmp_path)
    for i in range(500):
        h._PLAN_BY_SID["n%d" % i] = None
    gpm.plan_make(h, "new", "text")
    assert "new" in h._PLAN_BY_SID
    assert len(h._PLAN_BY_SID) == 500


def test_prune_exception_swallowed(tmp_path):
    h = make_harness(tmp_path, prune=RuntimeError("boom"))
    res = gpm.plan_make(h, "s", "text")
    assert res["ok"] is True and h.prune_calls == [1]


def test_pv_set_steps_exception_swallowed(tmp_path):
    h = make_harness(tmp_path, set_steps=ValueError("bad"))
    res = gpm.plan_make(h, "s", "text")
    assert res["ok"] is True
    assert len(h.steps_calls) == 1


def test_write_failure_returns_error_and_logs(tmp_path):
    h = make_harness(tmp_path)
    # PLANS_DIR is a file -> makedirs fails
    (tmp_path / "plans").write_text("x")
    res = gpm.plan_make(h, "s", "text")
    assert res["ok"] is False
    assert res["err"].startswith("plan write: ")
    assert len(res["err"]) <= len("plan write: ") + 140
    assert len(h.logs) == 1
    msg, lvl = h.logs[0]
    assert msg.startswith("PLAN_MODE_V1: upis plana pao: ") and lvl == "error"
    assert h._PLAN_BY_SID == {}


def test_write_failure_error_truncated(tmp_path):
    class BadOS:
        path = _os.path
        urandom = staticmethod(_os.urandom)

        @staticmethod
        def makedirs(*a, **k):
            raise OSError("e" * 500)

    h = make_harness(tmp_path, os_mod=BadOS)
    res = gpm.plan_make(h, "s", "text")
    assert res == {"ok": False, "err": "plan write: " + "e" * 140}
    assert h.logs[0][0] == "PLAN_MODE_V1: upis plana pao: " + "e" * 140


def test_creates_plans_dir_and_replace_atomic(tmp_path):
    h = make_harness(tmp_path)
    assert not _os.path.isdir(h.PLANS_DIR)
    res = gpm.plan_make(h, "s", "text")
    assert _os.listdir(h.PLANS_DIR) == [res["plan_id"] + ".md"]


def test_unique_plan_ids(tmp_path):
    h = make_harness(tmp_path)
    ids = {gpm.plan_make(h, "s", "t")["plan_id"] for _ in range(5)}
    assert len(ids) == 5


def test_no_logging_on_success(tmp_path):
    h = make_harness(tmp_path)
    gpm.plan_make(h, "s", "text")
    assert h.logs == []


def test_wrapper_forwards_live_harness(monkeypatch, tmp_path):
    calls = []

    def fake_core(harness, sid, text):
        calls.append((harness, sid, text))
        return {"ok": True, "plan_id": "P", "path": "/p"}

    monkeypatch.setattr(g, "_plan_make_core", fake_core)
    assert g._plan_make("S", "T") == {"ok": True, "plan_id": "P", "path": "/p"}
    assert calls == [(g, "S", "T")]
    assert calls[0][0] is __import__("sys").modules[g.__name__]


def test_wrapper_end_to_end_with_live_globals(monkeypatch, tmp_path):
    plans = str(tmp_path / "plans")
    monkeypatch.setattr(g, "PLANS_DIR", plans)
    monkeypatch.setattr(g, "_PLAN_BY_SID", {})
    monkeypatch.setattr(g, "_plans_prune", lambda: None)
    seen = []
    monkeypatch.setattr(g, "_pv_set_steps", lambda sid, st: seen.append((sid, st)))
    res = g._plan_make("wsid", "Update /srv/x/y.py; write tests; verify")
    assert res["ok"] is True
    assert _os.path.isfile(res["path"])
    assert g._PLAN_BY_SID["wsid"]["plan_id"] == res["plan_id"]
    assert seen and seen[0][0] == "wsid"
