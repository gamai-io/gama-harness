"""Offline characterization tests for gama_update_worker.update_worker and harness wrapper g._update_worker."""
import hashlib
import os
import subprocess as real_subprocess
import types
import urllib.parse

import pytest

import gama_update_worker as uw


class _Resp:
    def __init__(self, chunks=(b"data",), headers=None, ok=True, text="", status_err=None):
        self._chunks = list(chunks)
        self.headers = headers if headers is not None else {}
        self.ok = ok
        self.text = text
        self._err = status_err

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        if self._err:
            raise self._err

    def iter_content(self, chunk_size=0):
        return iter(self._chunks)


class _Popen:
    calls = []

    def __init__(self, args, **kw):
        _Popen.calls.append((args, kw))
        self.pid = 4242


def _info(**kw):
    d = {"ok": True, "update_available": True, "latest": "2.0", "current": "1.0", "platform": "linux",
         "assets": {"linux_tar": "https://x.example/dl/gama-2.0.tar.gz",
                    "windows_portable": "https://x.example/dl/gama-2.0.zip"}}
    d.update(kw)
    return d


def _make(tmp_path, info=None, resp=None, get=None, **over):
    jobs, logs = [], []
    inst = tmp_path / "inst"
    inst.mkdir(exist_ok=True)
    bundle = tmp_path / "bundle"
    bundle.mkdir(exist_ok=True)
    (bundle / "VERSION").write_text("2.0")
    ns = types.SimpleNamespace()
    ns.jobs, ns.logs, ns.inst, ns.bundle = jobs, logs, inst, bundle
    ns.extracted = []
    ns._update_check = lambda force=False: info if info is not None else _info()
    ns._update_expected_sha = lambda text, name: ""
    ns._update_find_bundle = lambda d: str(bundle)
    ns._update_install_root = lambda: str(inst)
    ns._update_job_set = lambda **kw: jobs.append(kw)
    ns._update_safe_extract_tar = lambda a, b: ns.extracted.append(("tar", a, b))
    ns._update_safe_extract_zip = lambda a, b: ns.extracted.append(("zip", a, b))
    ns._update_sha256_file = lambda p: "a" * 64
    ns._update_write_script = lambda tmp, b, i, p: "/tmp/script.sh"
    ns._version = lambda: "0.9"
    ns.log = lambda *a, **k: logs.append(a)
    ns.os = os
    ns.requests = types.SimpleNamespace(get=get or (lambda *a, **k: resp or _Resp()))
    _Popen.calls = []
    ns.subprocess = types.SimpleNamespace(Popen=_Popen, DEVNULL=real_subprocess.DEVNULL)
    ns.urllib = urllib
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


def _states(ns):
    return [j.get("state") for j in ns.jobs if "state" in j]


def test_check_failure_with_err():
    ns = types.SimpleNamespace(
        _update_check=lambda force=False: {"ok": False, "err": "boom"}, _update_job_set=lambda **k: ns.j.append(k),
        j=[], log=lambda *a, **k: None, _version=lambda: "1", os=os, requests=None, subprocess=None, urllib=urllib)
    for n in ("_update_expected_sha", "_update_find_bundle", "_update_install_root", "_update_safe_extract_tar",
              "_update_safe_extract_zip", "_update_sha256_file", "_update_write_script"):
        setattr(ns, n, None)
    uw.update_worker(ns)
    assert ns.j[0]["state"] == "checking" and ns.j[0]["percent"] == 5
    assert ns.j[-1]["state"] == "error" and ns.j[-1]["error"] == "boom"


def test_check_failure_default_message(tmp_path):
    ns = _make(tmp_path, info={"ok": False})
    uw.update_worker(ns)
    assert ns.jobs[-1]["error"] == "update check failed"


def test_no_update(tmp_path):
    ns = _make(tmp_path, info=_info(update_available=False))
    uw.update_worker(ns)
    assert ns.jobs[-1] == {"state": "uptodate", "latest": "2.0", "msg": "GAMACODE is already up to date",
                           "percent": 100}
    assert not _Popen.calls


def test_unsupported_platform(tmp_path):
    ns = _make(tmp_path, info=_info(platform="darwin"))
    uw.update_worker(ns)
    assert ns.jobs[-1]["state"] == "error" and "Self-update" in ns.jobs[-1]["error"]
    assert ns.jobs[-1]["msg"] == "Self-update not supported on this platform"


def test_missing_asset(tmp_path):
    ns = _make(tmp_path, info=_info(assets={}))
    uw.update_worker(ns)
    assert ns.jobs[-1]["msg"] == "Update asset missing"
    ns = _make(tmp_path, info=_info(assets="notadict"))
    uw.update_worker(ns)
    assert ns.jobs[-1]["msg"] == "Update asset missing"


def test_download_failure(tmp_path):
    ns = _make(tmp_path, resp=_Resp(status_err=RuntimeError("HTTP 404")))
    uw.update_worker(ns)
    assert "downloading" in _states(ns)
    last = ns.jobs[-1]
    assert last["state"] == "error" and last["msg"] == "Update failed" and "HTTP 404" in last["error"]
    assert any("UPDATE_APPLY_V1 error" in a[0] for a in ns.logs)
    assert not _Popen.calls


def test_request_exception(tmp_path):
    def bad(*a, **k):
        raise ConnectionError("net down")
    ns = _make(tmp_path, get=bad)
    uw.update_worker(ns)
    assert ns.jobs[-1]["error"] == "update error: net down"


def test_log_failure_swallowed(tmp_path):
    def bad(*a, **k):
        raise ConnectionError("x")

    def badlog(*a, **k):
        raise RuntimeError("log dead")
    ns = _make(tmp_path, get=bad, log=badlog)
    uw.update_worker(ns)
    assert ns.jobs[-1]["state"] == "error"


def test_success_linux_no_checksum(tmp_path):
    ns = _make(tmp_path, resp=_Resp(chunks=[b"abc", b"", b"def"], headers={"Content-Length": "6"}))
    uw.update_worker(ns)
    assert _states(ns) == ["checking", "downloading", "verifying", "extracting", "installing", "installing"]
    assert ns.extracted[0][0] == "tar"
    assert os.path.basename(ns.extracted[0][1]) == "gama-2.0.tar.gz"
    assert (ns.inst / ".update_pending_version").read_text() == "2.0"
    args, kw = _Popen.calls[0]
    assert args == ["sh", "/tmp/script.sh"] and kw["start_new_session"] is True
    last = ns.jobs[-1]
    assert last["percent"] == 100 and last["pid"] == 4242 and last["from_"] == "1.0" and last["latest"] == "2.0"
    assert any("UPDATE_APPLY_V1: 1.0 -> 2.0 (linux, sha_ok=False)" in a[0] for a in ns.logs)
    pcts = [j["percent"] for j in ns.jobs if set(j) == {"percent"}]
    assert pcts and all(15 <= p <= 70 for p in pcts)


def test_success_windows_zip(tmp_path):
    ns = _make(tmp_path, info=_info(platform="windows"))
    uw.update_worker(ns)
    assert ns.extracted[0][0] == "zip"
    args, kw = _Popen.calls[0]
    assert args[0] == "powershell.exe" and args[-1] == "/tmp/script.sh"
    assert kw["creationflags"] == 0x08000000 | 0x00000200
    assert ns.jobs[-1]["pid"] == 4242


def test_from_defaults_to_version(tmp_path):
    ns = _make(tmp_path, info=_info(current=""))
    uw.update_worker(ns)
    assert ns.jobs[-1]["from_"] == "0.9"


def test_asset_name_fallback(tmp_path):
    info = _info(assets={"linux_tar": "https://x.example/"})
    ns = _make(tmp_path, info=info)
    uw.update_worker(ns)
    assert os.path.basename(ns.extracted[0][1]) == "gamacode-update.tar.gz"


def test_headers_passed(tmp_path):
    seen = []

    def get(url, **kw):
        seen.append((url, kw))
        return _Resp()
    ns = _make(tmp_path, get=get)
    uw.update_worker(ns)
    assert seen[0][1]["headers"] == {"User-Agent": "GAMACODE/1.0"}
    assert seen[0][1]["stream"] is True and seen[0][1]["timeout"] == 90


def _sha_ns(tmp_path, exp, act, sha_ok=True, raises=False):
    info = _info(assets={"linux_tar": "https://x.example/a.tar.gz", "checksums": "https://x.example/SUMS"})

    def get(url, **kw):
        if url.endswith("SUMS"):
            if raises:
                raise RuntimeError("sums down")
            return _Resp(ok=sha_ok, text="sums")
        return _Resp()
    return _make(tmp_path, info=info, get=get,
                 _update_expected_sha=lambda t, n: exp, _update_sha256_file=lambda p: act)


def test_checksum_mismatch(tmp_path):
    ns = _sha_ns(tmp_path, "e" * 64, "f" * 64)
    uw.update_worker(ns)
    last = ns.jobs[-1]
    assert last["state"] == "error" and last["msg"] == "Checksum mismatch"
    assert "SHA256 mismatch for a.tar.gz" in last["error"] and "e" * 12 in last["error"]
    assert not ns.extracted and not _Popen.calls


def test_checksum_ok(tmp_path):
    ns = _sha_ns(tmp_path, "a" * 64, "a" * 64)
    uw.update_worker(ns)
    assert any("sha_ok=True" in a[0] for a in ns.logs)


def test_checksum_fetch_error_ignored(tmp_path):
    ns = _sha_ns(tmp_path, "a" * 64, "b" * 64, raises=True)
    uw.update_worker(ns)
    assert any("sha_ok=False" in a[0] for a in ns.logs) and _Popen.calls


def test_checksum_not_ok_response_and_no_entry(tmp_path):
    ns = _sha_ns(tmp_path, "a" * 64, "b" * 64, sha_ok=False)
    uw.update_worker(ns)
    assert _Popen.calls
    ns = _sha_ns(tmp_path, "", "b" * 64)
    uw.update_worker(ns)
    assert any("sha_ok=False" in a[0] for a in ns.logs)


def test_real_sha_helper_shape(tmp_path):
    # downloaded _Resp chunk is b"data"; hash the actual downloaded file
    ns = _sha_ns(tmp_path, hashlib.sha256(b"data").hexdigest(), "")
    ns._update_sha256_file = lambda path: hashlib.sha256(open(path, "rb").read()).hexdigest()
    uw.update_worker(ns)
    assert any("sha_ok=True" in a[0] for a in ns.logs)


def test_extract_error(tmp_path):
    def bad(a, b):
        raise ValueError("unsafe path")
    ns = _make(tmp_path, _update_safe_extract_tar=bad)
    uw.update_worker(ns)
    assert ns.jobs[-1]["error"] == "update error: unsafe path"
    assert not _Popen.calls


def test_bundle_not_found(tmp_path):
    ns = _make(tmp_path, _update_find_bundle=lambda d: "")
    uw.update_worker(ns)
    assert ns.jobs[-1] == {"state": "error", "msg": "Bad update package",
                           "error": "Update archive does not contain GAMACODE bundle"}
    assert not _Popen.calls


def test_version_copy_failure_ignored(tmp_path):
    (tmp_path / "bundle" / "VERSION").unlink() if (tmp_path / "bundle" / "VERSION").exists() else None
    ns = _make(tmp_path)
    (ns.bundle / "VERSION").unlink()
    uw.update_worker(ns)
    assert not (ns.inst / ".update_pending_version").exists()
    assert _Popen.calls and ns.jobs[-1]["percent"] == 100


def test_popen_error(tmp_path):
    def boom(*a, **k):
        raise OSError("no sh")
    ns = _make(tmp_path)
    ns.subprocess = types.SimpleNamespace(Popen=boom, DEVNULL=-3)
    uw.update_worker(ns)
    assert ns.jobs[-1]["error"] == "update error: no sh" and ns.jobs[-1]["state"] == "error"


def test_write_script_args(tmp_path):
    seen = []
    ns = _make(tmp_path, _update_write_script=lambda t, b, i, p: seen.append((t, b, i, p)) or "/s.sh")
    uw.update_worker(ns)
    t, b, i, p = seen[0]
    assert os.path.basename(t).startswith("gamacode_update_")
    assert b == str(ns.bundle) and i == str(ns.inst) and p == "linux"


def test_long_error_truncated(tmp_path):
    def bad(*a, **k):
        raise RuntimeError("x" * 1000)
    ns = _make(tmp_path, get=bad)
    uw.update_worker(ns)
    assert len(ns.jobs[-1]["error"]) == len("update error: ") + 240


def test_harness_wrapper_delegates(monkeypatch):
    import sys
    import gama_harness as g
    seen = []
    monkeypatch.setattr(g, "_update_worker_core", lambda h: seen.append(h) or "r")
    assert g._update_worker() == "r"
    assert seen == [sys.modules["gama_harness"]]
