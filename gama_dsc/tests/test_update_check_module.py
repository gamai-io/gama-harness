"""Offline characterization tests for gama_update_check.update_check and harness wrapper g._update_check."""
import os
import types

import pytest

import gama_update_check as guc
import gama_harness as g


class _Resp:
    def __init__(self, ok=True, payload=None, raises=False):
        self.ok = ok
        self._p = payload
        self._raises = raises

    def json(self):
        if self._raises:
            raise ValueError("bad json")
        return self._p


class _Requests:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, timeout=None, headers=None):
        self.calls.append({"url": url, "timeout": timeout, "headers": headers})
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class _Time:
    def __init__(self, t=1000.0):
        self.t = t

    def time(self):
        return self.t


GH = "https://api.github.com/repos/gamai-io/gama-harness/releases/latest"
DEFAULT = "https://gamai.io/update.json"


def _vt(s):
    return tuple(int(x) for x in str(s).lstrip("v").split(".") if x.isdigit())


def _ns(responses=(), cache=None, version="1.0.0", env=None, platform="linux", frozen=False,
        osname="posix", requests="default", t=1000.0):
    env = dict(env or {})
    osm = types.SimpleNamespace(environ=env, name=osname)
    sysm = types.SimpleNamespace(platform=platform)
    if frozen:
        sysm.frozen = True
    req = _Requests(responses) if requests == "default" else requests
    return types.SimpleNamespace(
        _UPDATE_CACHE={} if cache is None else cache,
        _update_version_tuple=_vt,
        _version=lambda: version,
        os=osm, requests=req, sys=sysm, time=_Time(t),
    )


def test_primary_success_shape_and_cache_update():
    payload = {"latest": "1.2.0", "release_url": "https://r", "notes": "n" * 3000,
               "assets": {"linux_deb": "http://deb", "linux_tar": "http://tar"},
               "published_at": "2026-01-01"}
    ns = _ns([_Resp(payload=payload)])
    out = guc.update_check(ns)
    assert out["ok"] is True
    assert out["current"] == "1.0.0" and out["latest"] == "1.2.0"
    assert out["update_available"] is True
    assert out["platform"] == "linux" and out["download_url"] == "http://deb"
    assert out["release_url"] == "https://r"
    assert out["download_page"] == "https://gamai.io/gamacode-en.html#download"
    assert out["published_at"] == "2026-01-01"
    assert len(out["notes"]) == 2000
    assert out["source"] == DEFAULT
    assert out["self_update"] is False
    assert set(out) == {"ok", "current", "latest", "update_available", "platform", "download_url",
                        "release_url", "download_page", "published_at", "notes", "assets",
                        "source", "self_update"}
    assert ns._UPDATE_CACHE["ts"] == 1000.0
    assert ns._UPDATE_CACHE["data"] == out
    assert ns._UPDATE_CACHE["data"] is not out
    call = ns.requests.calls[0]
    assert call["url"] == DEFAULT and call["timeout"] == 6.0
    assert call["headers"] == {"User-Agent": "GAMACODE/1.0.0", "Accept": "application/json"}


def test_cache_hit_returns_copy_without_request():
    cached = {"ok": True, "latest": "9"}
    ns = _ns([], cache={"ts": 900.0, "data": cached}, t=1000.0)
    out = guc.update_check(ns)
    assert out == cached and out is not cached
    assert ns.requests.calls == []


def test_cache_expired_refetches():
    ns = _ns([_Resp(payload={"latest": "1.0.0"})], cache={"ts": 600.0, "data": {"ok": True}}, t=1000.0)
    out = guc.update_check(ns)
    assert out["latest"] == "1.0.0"
    assert len(ns.requests.calls) == 1
    assert ns._UPDATE_CACHE["ts"] == 1000.0


def test_force_bypasses_cache():
    ns = _ns([_Resp(payload={"version": "2.0"})], cache={"ts": 999.0, "data": {"ok": True, "x": 1}})
    out = guc.update_check(ns, force=True)
    assert out["latest"] == "2.0" and "x" not in out
    assert len(ns.requests.calls) == 1


def test_cache_without_data_not_hit():
    ns = _ns([_Resp(payload={"latest": "1.0.1"})], cache={"ts": 999.0, "data": None})
    assert guc.update_check(ns)["latest"] == "1.0.1"


def test_env_url_and_timeout_override():
    ns = _ns([_Resp(payload={"latest": "1.0.0"})],
             env={"GAMA_UPDATE_URL": "  http://example/u.json ", "GAMA_UPDATE_TIMEOUT": "2.5"})
    out = guc.update_check(ns)
    assert out["source"] == "http://example/u.json"
    assert ns.requests.calls[0]["url"] == "http://example/u.json"
    assert ns.requests.calls[0]["timeout"] == 2.5


def test_fallback_to_github_on_primary_exception_with_asset_mapping():
    gh = {"tag_name": "v3.0.0", "html_url": "http://gh", "published_at": "p", "body": "notes",
          "assets": [
              {"name": "GAMACODE-Setup-3.exe", "browser_download_url": "ws"},
              {"name": "GAMACODE-3-portable.zip", "browser_download_url": "wp"},
              {"name": "x.deb", "browser_download_url": "deb"},
              {"name": "y-linux-amd64.tar.gz", "browser_download_url": "tar"},
              {"name": "z.dmg", "browser_download_url": "dmg"},
              {"name": "z.pkg", "browser_download_url": "pkg"},
              {"name": "SHA256SUMS", "browser_download_url": "sums"},
              {"name": "other.txt", "browser_download_url": "no"},
          ]}
    ns = _ns([RuntimeError("boom"), _Resp(payload=gh)])
    out = guc.update_check(ns)
    assert out["ok"] is True and out["source"] == GH
    assert out["latest"] == "v3.0.0" and out["release_url"] == "http://gh"
    assert out["assets"] == {"windows_setup": "ws", "windows_portable": "wp", "linux_deb": "deb",
                             "linux_tar": "tar", "macos_dmg": "dmg", "macos_pkg": "pkg",
                             "checksums": "sums"}
    assert out["download_url"] == "deb"
    assert out["notes"] == "notes"
    assert ns.requests.calls[1]["headers"]["Accept"] == "application/vnd.github+json"


@pytest.mark.parametrize("resp", [
    _Resp(ok=False),
    _Resp(raises=True),
    _Resp(payload=["list"]),
    _Resp(payload={"foo": "bar"}),
])
def test_primary_bad_falls_back(resp):
    ns = _ns([resp, _Resp(payload={"tag_name": "v1.0.0"})])
    out = guc.update_check(ns)
    assert out["source"] == GH and out["latest"] == "v1.0.0"
    assert len(ns.requests.calls) == 2


def test_github_name_fallback_and_empty_json():
    ns = _ns([_Resp(ok=False), _Resp(payload={"name": "rel"})])
    assert guc.update_check(ns)["latest"] == "rel"
    ns = _ns([_Resp(ok=False), _Resp(payload=None)])
    out = guc.update_check(ns)
    # None -> {} -> data dict with latest None -> latest ""
    assert out["ok"] is True and out["latest"] == "" and out["update_available"] is False


def test_both_sources_fail_and_cache_not_updated():
    ns = _ns([TimeoutError("t"), _Resp(ok=False)])
    out = guc.update_check(ns)
    assert out == {"ok": False, "current": "1.0.0",
                   "err": "update source unavailable (check internet connection)", "source": DEFAULT}
    assert ns._UPDATE_CACHE == {}


def test_requests_none_unavailable():
    ns = _ns(requests=None)
    out = guc.update_check(ns)
    assert out["ok"] is False and out["source"] == DEFAULT


def test_version_comparison():
    for latest, cur, exp in [("1.2.0", "1.1.9", True), ("1.0.0", "1.0.0", False),
                             ("0.9", "1.0", False), ("v2.0.0", "1.9.9", True)]:
        ns = _ns([_Resp(payload={"latest": latest})], version=cur)
        assert guc.update_check(ns)["update_available"] is exp, (latest, cur)


def test_release_url_derived():
    ns = _ns([_Resp(payload={"latest": "1.5"})])
    assert guc.update_check(ns)["release_url"] == "https://github.com/gamai-io/gama-harness/releases/tag/v1.5"
    ns = _ns([_Resp(payload={"latest": "v1.5"})])
    assert guc.update_check(ns)["release_url"].endswith("/tag/v1.5")
    ns = _ns([_Resp(payload={"latest": "1.5", "html_url": "http://h"})])
    assert guc.update_check(ns)["release_url"] == "http://h"


def test_platform_windows_macos_and_self_update():
    assets = {"windows_setup": "ws", "windows_portable": "wp", "macos_pkg": "pkg", "linux_tar": "tar"}
    ns = _ns([_Resp(payload={"latest": "2", "assets": assets})], platform="win32", frozen=True)
    out = guc.update_check(ns)
    assert out["platform"] == "windows" and out["download_url"] == "ws" and out["self_update"] is True
    ns = _ns([_Resp(payload={"latest": "2", "assets": assets})], osname="nt", platform="linux")
    assert guc.update_check(ns)["platform"] == "windows"
    ns = _ns([_Resp(payload={"latest": "2", "assets": assets})], platform="darwin", frozen=True)
    out = guc.update_check(ns)
    assert out["platform"] == "macos" and out["download_url"] == "pkg" and out["self_update"] is False
    ns = _ns([_Resp(payload={"latest": "2", "assets": assets})], platform="linux", frozen=True)
    out = guc.update_check(ns)
    assert out["platform"] == "linux" and out["download_url"] == "tar" and out["self_update"] is True


def test_non_dict_assets_ignored():
    ns = _ns([_Resp(payload={"latest": "2", "assets": ["x"]})])
    out = guc.update_check(ns)
    assert out["assets"] == {} and out["download_url"] == ""


def test_internal_error_returns_error_dict():
    def bad(_s):
        raise RuntimeError("tuple fail")

    ns = _ns([_Resp(payload={"latest": "2"})])
    ns._update_version_tuple = bad
    out = guc.update_check(ns)
    assert out == {"ok": False, "current": "1.0.0", "err": "update check error: tuple fail"}


def test_error_message_truncated():
    ns = _ns([_Resp(payload={"latest": "2"})])

    def bad(_s):
        raise RuntimeError("x" * 500)

    ns._update_version_tuple = bad
    assert len(guc.update_check(ns)["err"]) == len("update check error: ") + 160


def test_wrapper_default_and_force_forwarding(monkeypatch):
    seen = []

    def fake(h, force=False):
        seen.append((h, force))
        return {"ok": True}

    monkeypatch.setattr(g, "_update_check_core", fake)
    assert g._update_check() == {"ok": True}
    assert g._update_check(force=True) == {"ok": True}
    assert seen[0][0] is g and seen[0][1] is False
    assert seen[1][1] is True


def test_wrapper_live_context_uses_harness_namespace(monkeypatch):
    ns = _ns([_Resp(payload={"latest": "7.7.7"})])
    for k in ("_UPDATE_CACHE", "_update_version_tuple", "_version", "os", "requests", "time"):
        monkeypatch.setattr(g, k, getattr(ns, k))
    out = g._update_check(force=True)
    assert out["latest"] == "7.7.7" and out["current"] == "1.0.0"
