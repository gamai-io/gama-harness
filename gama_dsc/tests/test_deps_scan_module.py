"""Offline characterization tests for gama_deps_scan.deps_scan and harness wrapper g._deps_scan."""
import json as _json
import os
import re
import types

import pytest

import gama_deps_scan as ds
import gama_harness as g


class _Resp:
    def __init__(self, status=200, payload=None, bad_json=False):
        self.status_code = status
        self._payload = payload if payload is not None else {}
        self._bad = bad_json

    def json(self):
        if self._bad:
            raise ValueError("bad json")
        return self._payload


class _Sess:
    def __init__(self, handler):
        self.handler = handler
        self.calls = []
        self.trust_env = True

    def post(self, url, **kw):
        self.calls.append((url, kw))
        return self.handler(url, kw)


class _Requests:
    def __init__(self, handler):
        self.sess = _Sess(handler)

    def Session(self):
        return self.sess


class _Time:
    def __init__(self, ticks=None):
        self.t = 1000.0
        self.ticks = ticks

    def monotonic(self):
        if self.ticks is not None:
            return self.ticks.pop(0) if self.ticks else self.t
        return self.t


def _ns(tmp_path, handler=None, allow=True, deny=False, time_mod=None):
    handler = handler or (lambda u, kw: _Resp(200, {}))
    req = _Requests(handler)

    def in_roots(p):
        return os.path.realpath(p) if allow else None

    return types.SimpleNamespace(
        WORKDIR=str(tmp_path),
        _fs_deny_name=lambda p: deny,
        _nt_in_roots=in_roots,
        _re=re,
        json=_json,
        os=os,
        requests=req,
        time=time_mod or _Time(),
    )


def test_path_not_in_roots(tmp_path):
    h = _ns(tmp_path, allow=False)
    r = ds.deps_scan(h, {"path": "/x" * 200})
    assert r["ok"] is False
    assert r["err"].startswith("path not allowed: ")
    assert len(r["err"]) == len("path not allowed: ") + 200


def test_path_denied(tmp_path):
    h = _ns(tmp_path, deny=True)
    r = ds.deps_scan(h, {"path": str(tmp_path)})
    assert r == {"ok": False, "err": "path not allowed: %s" % tmp_path}


def test_no_files_no_pkgs(tmp_path):
    h = _ns(tmp_path)
    r = ds.deps_scan(h, None)
    assert r["ok"] is False and r["err"].startswith("no pinned packages")
    assert h.requests.sess.calls == []


def test_nonexistent_path(tmp_path):
    h = _ns(tmp_path)
    r = ds.deps_scan(h, {"path": str(tmp_path / "nope")})
    assert r["ok"] is False and "no pinned" in r["err"]


def test_requirements_pinned_unpinned(tmp_path):
    (tmp_path / "requirements.txt").write_text(
        "requests==2.0.0\nflask>=1.0\n  Django == 3.1 # c\nnumpy==1.2;python_version>'3'\n"
        "-r other.txt\n# foo==1.0\nbad==abc\npkg_x.y-z==0.1\n"
    )
    h = _ns(tmp_path)
    r = ds.deps_scan(h, {})
    assert r["ok"] is True
    assert r["scanned"] == 4
    got = [(c[1]["json"]["package"]["name"], c[1]["json"]["version"]) for c in h.requests.sess.calls]
    assert got == [("requests", "2.0.0"), ("Django", "3.1"), ("numpy", "1.2"), ("pkg_x.y-z", "0.1")]
    assert r["files"] == [os.path.realpath(str(tmp_path / "requirements.txt"))]
    assert r["count"] == 0 and r["vulnerabilities"] == [] and r["errors"] == []


def test_package_json_parsing(tmp_path):
    (tmp_path / "package.json").write_text(_json.dumps({
        "dependencies": {"a": "^1.2.3", "b": "~2.0.1", "c": ">=3.4.5", "d": "latest", "e": "1.x", "f": ">= 4.5.6-beta"},
        "devDependencies": {"g": "5.6.7", "h": "git+https://x"},
    }))
    h = _ns(tmp_path)
    r = ds.deps_scan(h, {"path": str(tmp_path)})
    assert r["scanned"] == 5
    got = [(c[1]["json"]["package"], c[1]["json"]["version"]) for c in h.requests.sess.calls]
    assert got == [
        ({"name": "a", "ecosystem": "npm"}, "1.2.3"),
        ({"name": "b", "ecosystem": "npm"}, "2.0.1"),
        ({"name": "c", "ecosystem": "npm"}, "3.4.5"),
        ({"name": "f", "ecosystem": "npm"}, "4.5.6"),
        ({"name": "g", "ecosystem": "npm"}, "5.6.7"),
    ]


def test_package_json_bad_json_and_null_sections(tmp_path):
    (tmp_path / "package.json").write_text("{not json")
    h = _ns(tmp_path)
    assert ds.deps_scan(h, {})["ok"] is False
    (tmp_path / "package.json").write_text('{"dependencies": null, "devDependencies": {"z": "1.0.0"}}')
    r = ds.deps_scan(_ns(tmp_path), {})
    assert r["scanned"] == 1


def test_single_file_path_and_both_files(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0\n")
    (tmp_path / "package.json").write_text('{"dependencies": {"b": "2.0.0"}}')
    r = ds.deps_scan(_ns(tmp_path), {"path": str(tmp_path)})
    assert r["scanned"] == 2 and len(r["files"]) == 2
    assert r["files"][0].endswith("requirements.txt") and r["files"][1].endswith("package.json")
    r2 = ds.deps_scan(_ns(tmp_path), {"path": str(tmp_path / "package.json")})
    assert r2["scanned"] == 1
    # custom requirements-dev.txt as a file path
    (tmp_path / "requirements-dev.txt").write_text("c==3.0\n")
    r3 = ds.deps_scan(_ns(tmp_path), {"path": str(tmp_path / "requirements-dev.txt")})
    assert r3["scanned"] == 1
    # unrelated file name: no parsing
    (tmp_path / "other.txt").write_text("c==3.0\n")
    r4 = ds.deps_scan(_ns(tmp_path), {"path": str(tmp_path / "other.txt")})
    assert r4["ok"] is False


def test_dedup_and_limit_50(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0\na==1.0\n" + "".join("p%d==1.0\n" % i for i in range(80)))
    h = _ns(tmp_path)
    r = ds.deps_scan(h, {})
    assert r["scanned"] == 50
    assert len(h.requests.sess.calls) == 50
    names = [c[1]["json"]["package"]["name"] for c in h.requests.sess.calls]
    assert names[0] == "a" and names.count("a") == 1


def test_dedup_across_ecosystems_kept(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0.0\n")
    (tmp_path / "package.json").write_text('{"dependencies": {"a": "1.0.0"}}')
    r = ds.deps_scan(_ns(tmp_path), {})
    assert r["scanned"] == 2


def test_request_shape_and_session(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0\n")
    h = _ns(tmp_path)
    ds.deps_scan(h, {})
    sess = h.requests.sess
    assert sess.trust_env is False
    url, kw = sess.calls[0]
    assert url == "https://api.osv.dev/v1/query"
    assert kw == {"json": {"package": {"name": "a", "ecosystem": "PyPI"}, "version": "1.0"},
                  "timeout": (3, 4), "allow_redirects": False}


def test_trust_env_assignment_failure_ignored(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0\n")
    h = _ns(tmp_path)

    class _Locked(_Sess):
        def __init__(self, handler):
            self.handler = handler
            self.calls = []
            self._trust_env = True

        @property
        def trust_env(self):
            return True

        @trust_env.setter
        def trust_env(self, v):
            raise RuntimeError("no")

    h.requests.sess = _Locked(lambda u, kw: _Resp(200, {}))
    assert ds.deps_scan(h, {})["ok"] is True


def test_vulns_result_shape(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0\nb==2.0\n")
    payload = {"vulns": [
        {"id": "GHSA-1", "summary": "S" * 300, "database_specific": {"severity": "HIGH"}},
        {"id": "CVE-2", "summary": None, "database_specific": None},
        {"id": "X-3", "database_specific": {"severity": None}},
    ]}

    def handler(u, kw):
        return _Resp(200, payload if kw["json"]["package"]["name"] == "a" else {"vulns": None})

    r = ds.deps_scan(_ns(tmp_path, handler), {})
    assert r["ok"] is True and r["scanned"] == 2 and r["count"] == 3
    v = r["vulnerabilities"]
    assert v[0] == {"package": "a", "version": "1.0", "ecosystem": "PyPI", "id": "GHSA-1",
                    "summary": "S" * 200, "severity": "HIGH", "url": "https://osv.dev/vulnerability/GHSA-1"}
    assert v[1]["summary"] == "" and v[1]["severity"] == ""
    assert v[2]["severity"] == "" and v[2]["url"].endswith("/X-3")
    assert set(r) == {"ok", "scanned", "files", "count", "vulnerabilities", "errors"}


def test_vuln_without_id_url(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0\n")
    r = ds.deps_scan(_ns(tmp_path, lambda u, kw: _Resp(200, {"vulns": [{}]})), {})
    assert r["vulnerabilities"][0]["id"] is None
    assert r["vulnerabilities"][0]["url"] == "https://osv.dev/vulnerability/None"


def test_http_error_status(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0\nb==2.0\n")
    r = ds.deps_scan(_ns(tmp_path, lambda u, kw: _Resp(500)), {})
    assert r["ok"] is True and r["count"] == 0
    assert r["errors"] == ["a: HTTP 500", "b: HTTP 500"]


def test_exception_and_timeout(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0\nb==2.0\n")

    def handler(u, kw):
        if kw["json"]["package"]["name"] == "a":
            raise TimeoutError("t" * 200)
        raise ConnectionError("down")

    r = ds.deps_scan(_ns(tmp_path, handler), {})
    assert r["ok"] is True
    assert r["errors"][0] == "a: " + "t" * 80
    assert r["errors"][1] == "b: down"


def test_bad_json_response(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0\n")
    r = ds.deps_scan(_ns(tmp_path, lambda u, kw: _Resp(200, bad_json=True)), {})
    assert r["ok"] is True and r["count"] == 0
    assert r["errors"] == ["a: bad json"]


def test_errors_capped_at_10(tmp_path):
    (tmp_path / "requirements.txt").write_text("".join("p%d==1.0\n" % i for i in range(15)))
    r = ds.deps_scan(_ns(tmp_path, lambda u, kw: _Resp(503)), {})
    assert len(r["errors"]) == 10 and r["scanned"] == 15


def test_deadline(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0\nb==2.0\nc==3.0\n")
    # first call sets deadline (1000+90), then per-package checks
    tm = _Time(ticks=[1000.0, 1001.0, 1200.0])
    h = _ns(tmp_path, time_mod=tm)
    r = ds.deps_scan(h, {})
    assert len(h.requests.sess.calls) == 1
    assert r["errors"] == ["deadline 90s: prekinuto"]
    assert r["scanned"] == 3


def test_unreadable_file_skipped(tmp_path):
    d = tmp_path / "requirements.txt"
    d.mkdir()  # isdir, not isfile -> not discovered
    r = ds.deps_scan(_ns(tmp_path), {})
    assert r["ok"] is False


def test_open_failure_skipped(tmp_path, monkeypatch):
    (tmp_path / "requirements.txt").write_text("a==1.0\n")
    import builtins
    real = builtins.open

    def bad(*a, **k):
        raise OSError("x")

    monkeypatch.setattr(builtins, "open", bad)
    try:
        r = ds.deps_scan(_ns(tmp_path), {})
    finally:
        monkeypatch.setattr(builtins, "open", real)
    assert r["ok"] is False and "no pinned" in r["err"]


def test_default_path_is_workdir(tmp_path):
    (tmp_path / "requirements.txt").write_text("a==1.0\n")
    r = ds.deps_scan(_ns(tmp_path), {"path": ""})
    assert r["scanned"] == 1


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(h, a):
        seen["h"] = h
        seen["a"] = a
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "_deps_scan_core", fake)
    assert g._deps_scan({"path": "p"}) == {"ok": True, "sentinel": 1}
    assert seen["a"] == {"path": "p"}
    assert seen["h"] is g


def test_wrapper_live_harness_denied(monkeypatch):
    monkeypatch.setattr(g, "_nt_in_roots", lambda p: None)
    r = g._deps_scan({"path": "/nowhere"})
    assert r["ok"] is False and r["err"].startswith("path not allowed")


def test_wrapper_live_harness_scan(tmp_path, monkeypatch):
    (tmp_path / "requirements.txt").write_text("a==1.0\n")
    monkeypatch.setattr(g, "_nt_in_roots", lambda p: os.path.realpath(p))
    monkeypatch.setattr(g, "_fs_deny_name", lambda p: False)
    req = _Requests(lambda u, kw: _Resp(200, {"vulns": [{"id": "V1"}]}))
    monkeypatch.setattr(g, "requests", req, raising=False)
    r = g._deps_scan({"path": str(tmp_path)})
    assert r["ok"] is True and r["count"] == 1 and r["vulnerabilities"][0]["id"] == "V1"
