"""Extracted from gama_harness (gama_update_check); live harness context resolved at call time."""


def update_check(harness, force=False):
    """UPDATE_CHECK_V1: compare current VERSION with our https://gamai.io/update.json (GitHub fallback)."""
    h = harness
    _UPDATE_CACHE = h._UPDATE_CACHE
    _update_version_tuple = h._update_version_tuple
    _version = h._version
    os = h.os
    requests = h.requests
    sys = h.sys
    time = h.time
    try:
        _now = time.time()
        if (not force) and _UPDATE_CACHE.get("data") and (_now - float(_UPDATE_CACHE.get("ts") or 0)) < 300:
            return dict(_UPDATE_CACHE["data"])
        _cur = _version()
        _src = str(os.environ.get("GAMA_UPDATE_URL") or "https://gamai.io/update.json").strip()
        _data = None; _used = ""
        if requests is not None and _src:
            try:
                _r = requests.get(_src, timeout=float(os.environ.get("GAMA_UPDATE_TIMEOUT", "6")),
                                  headers={"User-Agent": "GAMACODE/%s" % _cur, "Accept": "application/json"})
                if _r.ok:
                    _j = _r.json()
                    if isinstance(_j, dict) and (_j.get("latest") or _j.get("version")):
                        _data = _j; _used = _src
            except Exception:
                pass
        if _data is None and requests is not None:
            try:
                _gh = "https://api.github.com/repos/gamai-io/gama-harness/releases/latest"
                _r2 = requests.get(_gh, timeout=float(os.environ.get("GAMA_UPDATE_TIMEOUT", "6")),
                                   headers={"User-Agent": "GAMACODE/%s" % _cur, "Accept": "application/vnd.github+json"})
                if _r2.ok:
                    _g = _r2.json() or {}
                    _assets = {}
                    for _a in (_g.get("assets") or []):
                        _nm = str(_a.get("name") or ""); _u = str(_a.get("browser_download_url") or "")
                        if _nm.startswith("GAMACODE-Setup-") and _nm.endswith(".exe"):
                            _assets["windows_setup"] = _u
                        elif _nm.startswith("GAMACODE-") and _nm.endswith("-portable.zip"):
                            _assets["windows_portable"] = _u
                        elif _nm.endswith(".deb"):
                            _assets["linux_deb"] = _u
                        elif _nm.endswith("-linux-amd64.tar.gz"):
                            _assets["linux_tar"] = _u
                        elif _nm.endswith(".dmg"):
                            _assets["macos_dmg"] = _u
                        elif _nm.endswith(".pkg"):
                            _assets["macos_pkg"] = _u
                        elif _nm == "SHA256SUMS":
                            _assets["checksums"] = _u
                    _data = {"latest": _g.get("tag_name") or _g.get("name"),
                             "release_url": _g.get("html_url"),
                             "published_at": _g.get("published_at"),
                             "notes": _g.get("body") or "",
                             "assets": _assets}
                    _used = _gh
            except Exception:
                pass
        if not isinstance(_data, dict):
            return {"ok": False, "current": _cur,
                    "err": "update source unavailable (check internet connection)",
                    "source": _src}
        _latest = str(_data.get("latest") or _data.get("version") or "").strip()
        _assets = _data.get("assets") if isinstance(_data.get("assets"), dict) else {}
        try:
            import platform as _pf
            _sys = str(sys.platform or "").lower()
            if os.name == "nt" or _sys.startswith("win"):
                _plat = "windows"; _dl = _assets.get("windows_setup") or _assets.get("windows_portable") or ""
            elif _sys == "darwin":
                _plat = "macos"; _dl = _assets.get("macos_dmg") or _assets.get("macos_pkg") or ""
            else:
                _plat = "linux"; _dl = _assets.get("linux_deb") or _assets.get("linux_tar") or ""
        except Exception:
            _plat = "unknown"; _dl = ""
        _rel = str(_data.get("release_url") or _data.get("html_url") or "")
        if not _rel and _latest:
            _rel = "https://github.com/gamai-io/gama-harness/releases/tag/%s" % (_latest if _latest.startswith("v") else "v" + _latest)
        _avail = bool(_latest and _update_version_tuple(_latest) > _update_version_tuple(_cur))
        _out = {"ok": True, "current": _cur, "latest": _latest, "update_available": _avail,
                "platform": _plat, "download_url": _dl, "release_url": _rel,
                "download_page": str(_data.get("download_page") or "https://gamai.io/gamacode-en.html#download"),
                "published_at": _data.get("published_at") or "",
                "notes": str(_data.get("notes") or "")[:2000],
                "assets": _assets, "source": _used,
                "self_update": bool(getattr(sys, "frozen", False)) and _plat in ("windows", "linux")}
        _UPDATE_CACHE["ts"] = _now; _UPDATE_CACHE["data"] = dict(_out)
        return _out
    except Exception as _ue:
        return {"ok": False, "current": _version(), "err": "update check error: %s" % str(_ue)[:160]}


