"""Offline characterization tests for gama_mandate.mandate and harness wrapper g._mandate."""
import json as _json
import os as _os
import subprocess as _sp
import types

import gama_mandate as gm
import gama_harness as g

TMP = "/tmp/mandate_intent_4242.json"


class FakeOS:
    """os stand-in: fake path probes, real tmp file ops."""

    def __init__(self, files=(), dirs=(), exec_ok=True):
        self.files, self.dirs, self.exec_ok = set(files), set(dirs), exec_ok
        self.unlinked = []
        self.X_OK = _os.X_OK
        self.path = types.SimpleNamespace(isfile=self._isfile, isdir=lambda p: p in self.dirs)

    def _isfile(self, p):
        return p in self.files or (p == TMP and _os.path.isfile(p))

    def access(self, p, mode):
        return self.exec_ok

    def getpid(self):
        return 4242

    def unlink(self, p):
        self.unlinked.append(p)
        _os.unlink(p)


def make_harness(which="/bin/mandate", run=None, fos=None):
    calls = []

    def _run(cmd, **kw):
        calls.append((cmd, kw))
        if isinstance(run, Exception):
            raise run
        if callable(run):
            return run(cmd, **kw)
        return types.SimpleNamespace(returncode=0, stdout="OUT", stderr="")

    return types.SimpleNamespace(
        json=_json,
        os=fos or FakeOS(),
        shutil=types.SimpleNamespace(which=lambda n: which),
        subprocess=types.SimpleNamespace(run=_run),
        calls=calls,
    )


def rc(code, out="o", err="e"):
    return lambda c, **k: types.SimpleNamespace(returncode=code, stdout=out, stderr=err)


def test_default_action_version():
    h = make_harness()
    assert gm.mandate(h, None) == {"ok": True, "rc": 0, "action": "version", "out": "OUT", "err": ""}
    cmd, kw = h.calls[0]
    assert cmd == ["/bin/mandate", "version"]
    assert kw == {"capture_output": True, "text": True, "timeout": 25, "cwd": None}


def test_action_case_insensitive_and_empty_default():
    h = make_harness()
    assert gm.mandate(h, {"action": "VERSION"})["action"] == "version"
    assert gm.mandate(h, {"action": ""})["action"] == "version"


def test_not_installed():
    h = make_harness(which=None)
    assert gm.mandate(h, {}) == {"ok": False, "err": "mandate is not installed (pip install gama-mandate)"}
    assert h.calls == []


def test_fallback_executable_discovery():
    h = make_harness(which=None, fos=FakeOS(files={"/var/lib/gama/shared/mandate/bin/mandate"}))
    assert gm.mandate(h, {})["ok"] is True
    assert h.calls[0][0][0] == "/var/lib/gama/shared/mandate/bin/mandate"


def test_fallback_order_and_non_exec_skipped():
    h = make_harness(which=None, fos=FakeOS(files={"/usr/local/bin/mandate", "workspace/.local/bin/mandate"}))
    gm.mandate(h, {})
    assert h.calls[0][0][0] == "/usr/local/bin/mandate"
    h = make_harness(which=None, fos=FakeOS(files={"/usr/local/bin/mandate"}, exec_ok=False))
    assert gm.mandate(h, {})["ok"] is False


def test_cwd_selection():
    h = make_harness(fos=FakeOS(dirs={"/var/lib/gama/shared/mandate", "workspace/mandate"}))
    gm.mandate(h, {})
    assert h.calls[0][1]["cwd"] == "/var/lib/gama/shared/mandate"
    h = make_harness(fos=FakeOS(dirs={"workspace/mandate"}))
    gm.mandate(h, {})
    assert h.calls[0][1]["cwd"] == "workspace/mandate"


def test_signers_args():
    h = make_harness()
    gm.mandate(h, {"action": "signers"})
    gm.mandate(h, {"action": "signers", "signers": "s.json"})
    assert h.calls[0][0] == ["/bin/mandate", "signers"]
    assert h.calls[1][0] == ["/bin/mandate", "signers", "--signers", "s.json"]


def test_chain_and_policy_args():
    h = make_harness()
    gm.mandate(h, {"action": "chain", "ledger": "l.jsonl"})
    gm.mandate(h, {"action": "chain"})
    gm.mandate(h, {"action": "policy"})
    assert h.calls[0][0] == ["/bin/mandate", "chain", "--ledger", "l.jsonl"]
    assert h.calls[1][0] == ["/bin/mandate", "chain"]
    assert h.calls[2][0] == ["/bin/mandate", "policy"]


def test_check_with_path_and_policy():
    h = make_harness(fos=FakeOS(files={"i.json"}))
    r = gm.mandate(h, {"action": "check", "path": "i.json", "policy": "p.yml"})
    assert r["ok"] is True and r["action"] == "check"
    assert h.calls[0][0] == ["/bin/mandate", "check", "--intent", "i.json", "--policy", "p.yml"]


def test_check_intent_string_path():
    h = make_harness(fos=FakeOS(files={"i.json"}))
    gm.mandate(h, {"action": "check", "intent": "i.json"})
    assert h.calls[0][0] == ["/bin/mandate", "check", "--intent", "i.json"]


def test_check_missing_file():
    h = make_harness()
    err = {"ok": False, "err": "intent file does not exist"}
    assert gm.mandate(h, {"action": "check", "path": "nope"}) == err
    assert gm.mandate(h, {"action": "check"}) == err
    assert h.calls == []


def test_check_intent_dict_written_to_tmp_and_removed():
    seen = {}

    def run(cmd, **kw):
        pth = cmd[cmd.index("--intent") + 1]
        seen["path"] = pth
        with open(pth, encoding="utf-8") as f:
            seen["data"] = _json.load(f)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    h = make_harness(run=run)
    assert gm.mandate(h, {"action": "check", "intent": {"a": 1}})["ok"] is True
    assert seen == {"path": TMP, "data": {"a": 1}}
    assert h.os.unlinked == [TMP]
    assert not _os.path.exists(TMP)


def test_check_intent_json_string_parsed():
    seen = {}

    def run(cmd, **kw):
        with open(cmd[cmd.index("--intent") + 1], encoding="utf-8") as f:
            seen["data"] = _json.load(f)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    h = make_harness(run=run)
    gm.mandate(h, {"action": "check", "intent": ' {"x": [1]}'})
    assert seen["data"] == {"x": [1]}


def test_check_invalid_json_string_treated_as_path():
    h = make_harness()
    assert gm.mandate(h, {"action": "check", "intent": "{bad"}) == {"ok": False, "err": "intent file does not exist"}


def test_verify_args_and_missing():
    h = make_harness()
    gm.mandate(h, {"action": "verify", "grant": "g", "intent": "i"})
    assert h.calls[0][0] == ["/bin/mandate", "verify", "--grant", "g", "--intent", "i"]
    for a in ({"action": "verify"}, {"action": "verify", "grant": "g"}, {"action": "verify", "intent": "i"}):
        assert gm.mandate(h, a) == {"ok": False, "err": "grant i intent su obavezni (putanje)"}
    assert len(h.calls) == 1


def test_unknown_action():
    h = make_harness()
    assert gm.mandate(h, {"action": "Bogus"}) == {"ok": False, "err": "unknown action: bogus"}
    assert h.calls == []


def test_returncode_semantics():
    assert gm.mandate(make_harness(run=rc(10)), {"action": "policy"})["ok"] is True
    assert gm.mandate(make_harness(run=rc(1)), {"action": "policy"})["ok"] is False
    assert gm.mandate(make_harness(run=rc(2)), {"action": "version"}) == {
        "ok": False, "rc": 2, "action": "version", "out": "o", "err": "e"}
    v = {"action": "verify", "grant": "g", "intent": "i"}
    assert gm.mandate(make_harness(run=rc(10)), v)["ok"] is False
    assert gm.mandate(make_harness(run=rc(0)), v)["ok"] is True


def test_output_truncated_and_none_handled():
    h = make_harness(run=rc(0, "x" * 5000 + "TAIL", "y" * 1000 + "E"))
    r = gm.mandate(h, {})
    assert len(r["out"]) == 3000 and r["out"].endswith("TAIL")
    assert len(r["err"]) == 800 and r["err"].endswith("E")
    r = gm.mandate(make_harness(run=rc(0, None, None)), {})
    assert r["out"] == "" and r["err"] == ""


def test_timeout_and_exception():
    r = gm.mandate(make_harness(run=_sp.TimeoutExpired("mandate", 25)), {})
    assert r["ok"] is False and r["err"].startswith("mandate: ")
    r = gm.mandate(make_harness(run=RuntimeError("b" * 500)), {})
    assert r["err"] == "mandate: " + "b" * 200


def test_tmp_removed_even_on_failure():
    h = make_harness(run=RuntimeError("boom"))
    assert gm.mandate(h, {"action": "check", "intent": {"a": 1}})["err"] == "mandate: boom"
    assert h.os.unlinked == [TMP]
    assert not _os.path.exists(TMP)


def test_unlink_failure_swallowed():
    class BadOS(FakeOS):
        def unlink(self, p):
            raise OSError("no")

    h = make_harness(fos=BadOS())
    assert gm.mandate(h, {"action": "check", "intent": {"a": 1}})["ok"] is True
    if _os.path.exists(TMP):
        _os.unlink(TMP)


def test_wrapper_forwards_live_module(monkeypatch):
    got = {}

    def fake(h, a):
        got["h"], got["a"] = h, a
        return {"ok": "sentinel"}

    monkeypatch.setattr(g, "_mandate_core", fake)
    assert g._mandate({"action": "chain"}) == {"ok": "sentinel"}
    assert got["h"] is g and got["a"] == {"action": "chain"}


def test_wrapper_real_not_installed(monkeypatch):
    monkeypatch.setattr(g.shutil, "which", lambda n: None)
    monkeypatch.setattr(g.os.path, "isfile", lambda p: False)
    assert g._mandate({})["err"].startswith("mandate is not installed")
