"""Extracted from gama_harness (gama_update_worker); live harness context resolved at call time."""


def update_worker(harness, ):
    h = harness
    _update_check = h._update_check
    _update_expected_sha = h._update_expected_sha
    _update_find_bundle = h._update_find_bundle
    _update_install_root = h._update_install_root
    _update_job_set = h._update_job_set
    _update_safe_extract_tar = h._update_safe_extract_tar
    _update_safe_extract_zip = h._update_safe_extract_zip
    _update_sha256_file = h._update_sha256_file
    _update_write_script = h._update_write_script
    _version = h._version
    log = h.log
    os = h.os
    requests = h.requests
    subprocess = h.subprocess
    urllib = h.urllib
    import tempfile as _tempfile
    _tmp = ""
    try:
        _update_job_set(state="checking", msg="Checking for updates...", error="", percent=5)
        _info = _update_check(force=True)
        if not _info.get("ok"):
            _update_job_set(state="error", error=str(_info.get("err") or "update check failed"), msg="Update check failed")
            return
        if not _info.get("update_available"):
            _update_job_set(state="uptodate", latest=str(_info.get("latest") or ""),
                            msg="GAMACODE is already up to date", percent=100)
            return
        _latest = str(_info.get("latest") or "").strip()
        _from = str(_info.get("current") or _version())
        _plat = str(_info.get("platform") or "")
        _assets = _info.get("assets") if isinstance(_info.get("assets"), dict) else {}
        if _plat == "windows":
            _asset_url = str(_assets.get("windows_portable") or "")
            _ext = ".zip"
        elif _plat == "linux":
            _asset_url = str(_assets.get("linux_tar") or "")
            _ext = ".tar.gz"
        else:
            _update_job_set(state="error", error="Self-update is supported on the Windows and Linux desktop builds. Use Download update on this platform.",
                            msg="Self-update not supported on this platform")
            return
        if not _asset_url:
            _update_job_set(state="error", error="No update download URL for this platform in update manifest",
                            msg="Update asset missing")
            return
        _asset_name = os.path.basename(urllib.parse.urlsplit(_asset_url).path) or ("gamacode-update" + _ext)
        _tmp = _tempfile.mkdtemp(prefix="gamacode_update_")
        _dl = os.path.join(_tmp, _asset_name)
        _update_job_set(state="downloading", latest=_latest, msg=("Downloading GAMACODE %s..." % _latest),
                        percent=15, error="")
        _hdr = {"User-Agent": "GAMACODE/%s" % _from}
        with requests.get(_asset_url, stream=True, timeout=90, headers=_hdr) as _r:
            _r.raise_for_status()
            _total = int(_r.headers.get("Content-Length") or 0)
            _got = 0
            _lastpct = -1
            with open(_dl, "wb") as _f:
                for _chunk in _r.iter_content(chunk_size=1024 * 128):
                    if not _chunk:
                        continue
                    _f.write(_chunk)
                    _got += len(_chunk)
                    if _total:
                        _pct = 15 + int(55.0 * _got / _total)
                        if _pct != _lastpct and (_pct - _lastpct >= 5):
                            _lastpct = _pct
                            _update_job_set(percent=max(15, min(70, _pct)))
        _update_job_set(state="verifying", msg="Verifying download...", percent=72)
        _sha_url = str(_assets.get("checksums") or "")
        _sha_ok = False
        if _sha_url:
            try:
                _sr = requests.get(_sha_url, timeout=30, headers=_hdr)
                if _sr.ok:
                    _exp = _update_expected_sha(_sr.text, _asset_name)
                    if _exp:
                        _act = _update_sha256_file(_dl)
                        if _exp != _act:
                            _update_job_set(state="error", msg="Checksum mismatch",
                                            error="SHA256 mismatch for %s (expected %s..., got %s...)" % (_asset_name, _exp[:12], _act[:12]))
                            return
                        _sha_ok = True
            except Exception:
                pass
        _update_job_set(state="extracting", msg="Extracting update...", percent=78)
        _extract = os.path.join(_tmp, "extract")
        os.makedirs(_extract, exist_ok=True)
        if _ext == ".zip":
            _update_safe_extract_zip(_dl, _extract)
        else:
            _update_safe_extract_tar(_dl, _extract)
        _bundle = _update_find_bundle(_extract)
        if not _bundle:
            _update_job_set(state="error", msg="Bad update package", error="Update archive does not contain GAMACODE bundle")
            return
        _inst = _update_install_root()
        try:
            _shutil = __import__("shutil")
            _shutil.copy2(os.path.join(_bundle, "VERSION"), os.path.join(_inst, ".update_pending_version"))
        except Exception:
            pass
        _update_job_set(state="installing", msg=("Installing GAMACODE %s and restarting..." % _latest), percent=90)
        _script = _update_write_script(_tmp, _bundle, _inst, _plat)
        if _plat == "windows":
            # UPDATE_LAUNCH_FIX_V1: DETACHED_PROCESS (combined with CREATE_NO_WINDOW) made PowerShell 5.1
            # exit immediately on Windows (updater script never ran). CREATE_NO_WINDOW + NEW_PROCESS_GROUP works.
            _cf = 0x08000000 | 0x00000200  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
            _p = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                   "-WindowStyle", "Hidden", "-File", _script],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, creationflags=_cf, close_fds=True)
        else:
            _p = subprocess.Popen(["sh", _script], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  start_new_session=True, close_fds=True)
        _update_job_set(state="installing", msg=("Restarting GAMACODE %s..." % _latest), percent=100,
                        latest=_latest, from_=_from, pid=_p.pid)
        log("UPDATE_APPLY_V1: %s -> %s (%s, sha_ok=%s) script=%s" % (_from, _latest, _plat, _sha_ok, _script))
    except Exception as _ue:
        try:
            log("UPDATE_APPLY_V1 error: %s" % str(_ue)[:200], "warn")
        except Exception:
            pass
        _update_job_set(state="error", msg="Update failed", error="update error: %s" % str(_ue)[:240])


