"""Offline characterization tests for gama_plan_verify and harness wrappers _pv_*."""
import json
import os
import re
import sys
import types

import pytest

import gama_plan_verify as pv
import gama_harness as g


def _h(tmp_path, **kw):
    ns = types.SimpleNamespace(PV_DIR=str(tmp_path / "pv"), os=os, re=re, _re=re, json=json,
                               time=__import__("time"))
    ns._pv_dir = lambda: pv.pv_dir(ns)
    ns._pv_path = lambda sid: pv.pv_path(ns, sid)
    ns._pv_set_steps = lambda sid, steps: pv.pv_set_steps(ns, sid, steps)
    ns._pv_get = lambda sid: pv.pv_get(ns, sid)
    ns._pv_check = lambda step, traj: pv.pv_check(ns, step, traj)
    ns._PV_VERBS = ("napravi", "testiraj", "procitaj", "kreiraj")
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


# ---- pv_dir / pv_path ----
def test_pv_dir_creates_writable(tmp_path):
    h = _h(tmp_path)
    assert pv.pv_dir(h) == str(tmp_path / "pv")
    assert (tmp_path / "pv").is_dir()


def test_pv_dir_fallback_when_unwritable(tmp_path):
    f = tmp_path / "file"
    f.write_text("x")
    h = _h(tmp_path, PV_DIR=str(f / "sub"))  # makedirs fails
    assert pv.pv_dir(h) == "/tmp/gama_planverify_%d" % os.getuid()


def test_pv_dir_fallback_not_writable_access(tmp_path):
    real = os
    fake = types.SimpleNamespace(makedirs=real.makedirs, access=lambda p, m: False,
                                 path=real.path, getuid=real.getuid)
    h = _h(tmp_path, os=fake)
    assert pv.pv_dir(h).startswith("/tmp/gama_planverify_")


def test_pv_dir_last_resort_tmp(tmp_path):
    def boom(*a, **k):
        raise OSError("no")
    fake = types.SimpleNamespace(makedirs=boom, access=lambda p, m: True, path=os.path,
                                 getuid=os.getuid)
    assert pv.pv_dir(_h(tmp_path, os=fake)) == "/tmp"


def test_pv_path_sanitizes_and_limits(tmp_path):
    h = _h(tmp_path)
    p = pv.pv_path(h, "a/b c:d")
    assert p == os.path.join(str(tmp_path / "pv"), "a_b_c_d.json")
    assert pv.pv_path(h, None).endswith("default.json")
    assert pv.pv_path(h, "").endswith("default.json")
    name = os.path.basename(pv.pv_path(h, "x" * 200))
    assert name == "x" * 80 + ".json"


# ---- set_steps / get ----
def test_set_steps_persists_and_limits(tmp_path):
    h = _h(tmp_path)
    steps = ["  a  ", "", "   ", "b" * 500] + ["s%d" % i for i in range(30)]
    assert pv.pv_set_steps(h, "sid", steps) is True
    d = pv.pv_get(h, "sid")
    assert d["sid"] == "sid" and d["last"] is None
    assert len(d["steps"]) == 20
    assert d["steps"][0] == "a"
    assert len(d["steps"][1]) == 300
    assert not os.path.exists(pv.pv_path(h, "sid") + ".tmp")


def test_set_steps_empty_returns_false(tmp_path):
    h = _h(tmp_path)
    assert pv.pv_set_steps(h, "s", []) is False
    assert pv.pv_set_steps(h, "s", None) is False
    assert pv.pv_set_steps(h, "s", [" ", ""]) is False
    assert pv.pv_get(h, "s") == {}


def test_set_steps_keeps_last_if_same_steps(tmp_path):
    h = _h(tmp_path)
    pv.pv_set_steps(h, "s", ["one"])
    p = pv.pv_path(h, "s")
    d = json.load(open(p))
    d["last"] = {"x": 1}
    json.dump(d, open(p, "w"))
    pv.pv_set_steps(h, "s", ["one"])
    assert pv.pv_get(h, "s")["last"] == {"x": 1}
    pv.pv_set_steps(h, "s", ["two"])
    assert pv.pv_get(h, "s")["last"] is None


def test_set_steps_corrupt_old_file_overwritten(tmp_path):
    h = _h(tmp_path)
    p = pv.pv_path(h, "s")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write("{not json")
    assert pv.pv_set_steps(h, "s", ["a"]) is True
    assert pv.pv_get(h, "s")["steps"] == ["a"]


def test_set_steps_exception_returns_false(tmp_path):
    h = _h(tmp_path)
    h._pv_dir = lambda: (_ for _ in ()).throw(RuntimeError("x"))
    assert pv.pv_set_steps(h, "s", ["a"]) is False


def test_get_missing_and_corrupt(tmp_path):
    h = _h(tmp_path)
    assert pv.pv_get(h, "none") == {}
    p = pv.pv_path(h, "bad")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write("garbage")
    assert pv.pv_get(h, "bad") == {}


# ---- pv_check ----
def _t(tool, ok=True, cmd=None, out=""):
    d = {"tool": tool, "ok": ok, "out": out}
    if cmd is not None:
        d["args"] = {"cmd": cmd}
    return d


def test_check_existing_paths(tmp_path):
    h = _h(tmp_path)
    f = tmp_path / "a.txt"
    f.write_text("x")
    ok, ev = pv.pv_check(h, "napravi %s" % f, [])
    assert ok and "a.txt" in ev


def test_check_missing_path_create_verb(tmp_path):
    h = _h(tmp_path)
    ok, ev = pv.pv_check(h, "napravi %s/nope.txt" % tmp_path, [])
    assert not ok and ev.startswith("nedostaje") and "nope.txt" in ev


def test_check_missing_path_no_create_verb_falls_through(tmp_path):
    h = _h(tmp_path)
    # avoid "pytest" substring in tmp_path (pv_check treats test-like step words as test steps)
    ok, ev = pv.pv_check(h, "gledaj /var/tmp/nope_batch23.txt", [_t("fs_read")])
    assert ok and "izvrseno 1 alata" in ev


def test_check_test_step_success(tmp_path):
    h = _h(tmp_path)
    ok, ev = pv.pv_check(h, "pokreni pytest", [_t("run", cmd="pytest -q", out="3 passed in 0.1s")])
    assert ok and ev.startswith("provjera prosla: pytest")


def test_check_test_step_bad_output_or_failed(tmp_path):
    h = _h(tmp_path)
    ok, ev = pv.pv_check(h, "testiraj", [_t("run", cmd="pytest", out="1 passed\nTraceback")])
    assert not ok and "nema uspjesne" in ev
    ok, _ = pv.pv_check(h, "testiraj", [_t("run", ok=False, cmd="pytest", out="3 passed")])
    assert not ok
    ok, _ = pv.pv_check(h, "testiraj", [_t("run", cmd="ls", out="3 passed")])
    assert not ok
    ok, _ = pv.pv_check(h, "testiraj", [_t("fs_read")])
    assert not ok


def test_check_compile_evidence_out_tail_and_command_key(tmp_path):
    h = _h(tmp_path)
    traj = [{"tool": "shell", "ok": True, "arg": {"command": "python -m py_compile x.py"},
             "out_tail": "compiled"}]
    ok, ev = pv.pv_check(h, "kompajliraj", traj)
    assert ok and "py_compile" in ev


def test_check_trajectory_verbs(tmp_path):
    h = _h(tmp_path)
    traj = [_t("fs_read"), _t("fs_read"), _t("fs_edit"), _t("fs_edit", ok=False)]
    ok, ev = pv.pv_check(h, "procitaj fajl", traj)
    assert ok and ev == "izvrseno citanje/pretraga (3 alata ok)"
    ok, ev = pv.pv_check(h, "izmijeni nesto", traj)
    assert ok and ev == "izvrseno 3 alata (npr. fs_read, fs_read, fs_edit)"
    ok, ev = pv.pv_check(h, "procitaj", [_t("fs_edit")])
    assert ok and ev.startswith("izvrseno 1 alata")


def test_check_no_success(tmp_path):
    h = _h(tmp_path)
    assert pv.pv_check(h, "nesto", []) == (False, "nema nijednog uspjesnog alata")
    assert pv.pv_check(h, "nesto", [_t("x", ok=False), "junk", None])[0] is False
    assert pv.pv_check(h, None, None)[0] is False


def test_check_exception_path(tmp_path):
    h = _h(tmp_path)
    h._re = None
    ok, ev = pv.pv_check(h, "x", [])
    assert ok is False


# ---- auto steps ----
def test_auto_steps_derivation(tmp_path):
    h = _h(tmp_path)
    n = pv.pv_auto_steps(h, "Napravi fajl a.txt i onda testiraj sve; zatim procitaj log", "s")
    assert n == 3
    assert pv.pv_get(h, "s")["steps"] == ["Napravi fajl a.txt", "testiraj sve", "procitaj log"]


def test_auto_steps_sentence_split_and_dedupe(tmp_path):
    h = _h(tmp_path)
    n = pv.pv_auto_steps(h, "Kreiraj mapu data. Kreiraj mapu data. Testiraj kod!", "s")
    assert n == 2


def test_auto_steps_rejects(tmp_path):
    h = _h(tmp_path)
    assert pv.pv_auto_steps(h, "kratko", "s") == 0
    assert pv.pv_auto_steps(h, None, "s") == 0
    assert pv.pv_auto_steps(h, "x" * 1501, "s") == 0
    assert pv.pv_auto_steps(h, "napravi nesto veliko danas", "s") == 0  # one step
    assert pv.pv_auto_steps(h, "kako si danas, sta radis sad", "s") == 0
    assert pv.pv_get(h, "s") == {}


def test_auto_steps_caps_at_8_and_200(tmp_path):
    h = _h(tmp_path)
    text = ";".join("napravi k%d xy" % i for i in range(12))
    assert pv.pv_auto_steps(h, text, "s") == 8
    assert all(len(s) <= 200 for s in pv.pv_get(h, "s")["steps"])


def test_auto_steps_exception(tmp_path):
    h = _h(tmp_path)
    h._pv_set_steps = lambda *a: (_ for _ in ()).throw(RuntimeError())
    assert pv.pv_auto_steps(h, "napravi jedan; testiraj drugi", "s") == 0


# ---- pv_run ----
def test_run_no_plan_returns_none(tmp_path):
    h = _h(tmp_path)
    assert pv.pv_run(h, "s", {}) is None
    assert pv.pv_run(h, "s", None) is None


def test_run_builds_result_and_updates_plan(tmp_path):
    h = _h(tmp_path)
    pv.pv_set_steps(h, "s", ["procitaj fajl", "testiraj"])
    out = {"trajectory": [_t("fs_read")]}
    r = pv.pv_run(h, "s", out)
    assert r["ok"] is False and r["total"] == 2 and r["verified_steps"] == 1 and r["unverified"] == 1
    assert r["steps"][0] == {"step": "procitaj fajl", "ok": True,
                             "evidence": "izvrseno citanje/pretraga (1 alata ok)"}
    assert r["steps"][1]["ok"] is False
    last = pv.pv_get(h, "s")["last"]
    assert last["result"] == r and "ts" in last


def test_run_all_ok(tmp_path):
    h = _h(tmp_path)
    pv.pv_set_steps(h, "s", ["radi nesto"])
    r = pv.pv_run(h, "s", {"trajectory": [_t("fs_edit")]})
    assert r["ok"] is True and r["unverified"] == 0


def test_run_persist_failure_still_returns(tmp_path):
    h = _h(tmp_path)
    pv.pv_set_steps(h, "s", ["radi nesto"])
    # keep get() working, make save json.dump raise
    h.json = types.SimpleNamespace(load=json.load, dumps=json.dumps,
                                   dump=lambda *a, **k: (_ for _ in ()).throw(OSError("ro")))
    r = pv.pv_run(h, "s", {"trajectory": [_t("a")]})
    assert r and r["ok"]


def test_run_exception_returns_none(tmp_path):
    h = _h(tmp_path)
    h._pv_get = lambda sid: (_ for _ in ()).throw(RuntimeError())
    assert pv.pv_run(h, "s", {}) is None


# ---- harness wrappers / live seams ----
@pytest.fixture
def live(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "PV_DIR", str(tmp_path / "gpv"))
    return tmp_path


def test_wrapper_dir_path_live(live):
    assert g._pv_dir() == str(live / "gpv")
    assert g._pv_path("a b") == str(live / "gpv" / "a_b.json")


def test_wrapper_set_get_check_run_roundtrip(live):
    assert g._pv_set_steps("sid1", ["procitaj fajl", "radi dalje"]) is True
    assert g._pv_get("sid1")["steps"] == ["procitaj fajl", "radi dalje"]
    assert g._pv_check("procitaj", [_t("fs_grep")])[0] is True
    r = g._pv_run("sid1", {"trajectory": [_t("fs_read")]})
    assert r["ok"] and r["total"] == 2
    assert g._pv_get("sid1")["last"]["result"]["ok"] is True


def test_wrapper_auto_steps_live_verbs(live, monkeypatch):
    assert g._pv_auto_steps("zzz qqq jedan; zzz qqq dva", "s") == 0
    monkeypatch.setattr(g, "_PV_VERBS", ("zzz",))
    assert g._pv_auto_steps("zzz qqq jedan; zzz qqq dva", "s") == 2
    assert len(g._pv_get("s")["steps"]) == 2


def test_wrapper_delegates(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_pv_get_core", lambda h, sid: calls.append((h, sid)) or {"z": 1})
    assert g._pv_get("q") == {"z": 1}
    assert calls == [(sys.modules["gama_harness"], "q")]


def test_wrapper_live_harness_override(live, monkeypatch):
    monkeypatch.setattr(g, "_pv_get", lambda sid: {"steps": ["procitaj x"]})
    monkeypatch.setattr(g, "_pv_path", lambda sid: str(live / "gone" / "x.json"))
    r = g._pv_run("s", {"trajectory": [_t("fs_read")]})
    assert r["ok"] and r["total"] == 1
