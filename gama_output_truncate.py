"""Extracted from gama_harness (gama_output_truncate); live harness context resolved at call time."""


def truncate_middle_enabled(harness, ):
    """TRUNCATE_MIDDLE_V1: GAMA_TRUNCATE_MIDDLE=0 iskljucuje novi middle truncate."""
    h = harness
    os = h.os
    try:
        return str(os.environ.get("GAMA_TRUNCATE_MIDDLE", "1")).strip().lower() not in ("0", "false", "off", "no")
    except Exception:
        return True


def truncated_out_dir(harness, ):
    """TRUNCATE_MIDDLE_V1: folder za pune izlaze (default out/truncated, override GAMA_TRUNCATED_DIR)."""
    h = harness
    DATA_DIR = h.DATA_DIR
    os = h.os
    try:
        _d = str(os.environ.get("GAMA_TRUNCATED_DIR") or "").strip()
        if _d:
            return _d
    except Exception:
        pass
    return os.path.join(DATA_DIR, "out", "truncated")


def rotate_truncated_dir(harness, d):
    """TRUNCATED_ROTATE_V1 (Claude review): ogranici out/truncated na max fajlova/starost/bytes."""
    h = harness
    os = h.os
    time = h.time
    try:
        _max_files = int(os.environ.get("GAMA_TRUNCATED_MAX_FILES", "200") or 200)
        _max_age = float(os.environ.get("GAMA_TRUNCATED_MAX_AGE_S", str(7 * 86400)) or (7 * 86400))
        _max_bytes = int(os.environ.get("GAMA_TRUNCATED_MAX_BYTES", str(200 * 1024 * 1024)) or (200 * 1024 * 1024))
        _now = time.time()
        _ents = []
        for _de in os.scandir(d):
            try:
                if not _de.is_file() or not _de.name.endswith(".txt"):
                    continue
                _st = _de.stat()
                _ents.append((_st.st_mtime, _st.st_size, _de.path))
            except Exception:
                continue
        _ents.sort(key=lambda x: x[0])
        # starost
        for _mt, _sz, _pth in list(_ents):
            if _max_age > 0 and (_now - _mt) > _max_age:
                try:
                    os.unlink(_pth)
                except Exception:
                    pass
                _ents.remove((_mt, _sz, _pth))
        while _max_files > 0 and len(_ents) > _max_files:
            _mt, _sz, _pth = _ents.pop(0)
            try:
                os.unlink(_pth)
            except Exception:
                pass
        # ukupna velicina
        _tot = sum(x[1] for x in _ents)
        while _max_bytes > 0 and _tot > _max_bytes and _ents:
            _mt, _sz, _pth = _ents.pop(0)
            try:
                os.unlink(_pth)
            except Exception:
                pass
            _tot -= _sz
    except Exception:
        pass


def save_truncated_output(harness, text):
    """Save full output to out/truncated/<sha256[:16]>.txt (0600, best-effort, without logging content).

    TRUNCATED_REDACT_V1: content is redacted (_redact_secrets) BEFORE writing to disk (e.g.
    `env`/`cat .env` output must not leave secrets in the file); max 2 MB per file; rotation.
    """
    h = harness
    _redact_secrets = h._redact_secrets
    _rotate_truncated_dir = h._rotate_truncated_dir
    _truncated_out_dir = h._truncated_out_dir
    hashlib = h.hashlib
    os = h.os
    threading = h.threading
    try:
        _txt = text if isinstance(text, str) else str(text)
        try:
            _txt = _redact_secrets(_txt)
        except Exception:
            return ""
        _MAX_SAVE = 2 * 1024 * 1024
        if len(_txt) > _MAX_SAVE:
            _om = len(_txt) - _MAX_SAVE
            _txt = _txt[:_MAX_SAVE] + "\n[... truncated at 2MB; %d chars not saved ...]" % _om
        _d = _truncated_out_dir()
        os.makedirs(_d, exist_ok=True)
        try:
            os.chmod(_d, 0o700)
        except Exception:
            pass
        _h = hashlib.sha256(_txt.encode("utf-8", "replace")).hexdigest()[:16]
        _p = os.path.join(_d, "%s.txt" % _h)
        if not os.path.exists(_p):
            _tmp = "%s.%d.%d.tmp" % (_p, os.getpid(), threading.get_ident())
            try:
                with open(_tmp, "w", encoding="utf-8", errors="replace") as _f:
                    _f.write(_txt)
                try:
                    os.chmod(_tmp, 0o600)
                except Exception:
                    pass
                os.replace(_tmp, _p)
            except Exception:
                try:
                    if os.path.exists(_tmp):
                        os.unlink(_tmp)
                except Exception:
                    pass
                raise
        _rotate_truncated_dir(_d)
        return _p
    except Exception:
        return ""


def looks_like_raw_json(harness, s):
    """True only if the entire string is a valid JSON object/array (so we don't cut JSON outside a dict)."""
    h = harness
    json = h.json
    try:
        _t = str(s or "").lstrip()
        if not _t or _t[0] not in "[{":
            return False
        if len(_t) > 5000000:
            return False  # preveliko za provjeru; fallback na staro ponasanje
        json.loads(_t)
        return True
    except Exception:
        return False


def truncate_middle(harness, text, cap, save=True):
    """TRUNCATE_MIDDLE_V1: keep head (~40%) and tail (~60%), replace the middle with a marker.

    Full output is (best-effort) saved to out/truncated/<hash>.txt and the path goes into the marker.
    GAMA_TRUNCATE_MIDDLE=0 -> old behavior (head + [TRUNCATED N chars], no file).
    Fail-open: any error returns the old behavior; content is never logged.
    """
    h = harness
    _save_truncated_output = h._save_truncated_output
    _truncate_middle_enabled = h._truncate_middle_enabled
    if not isinstance(text, str):
        try:
            text = str(text)
        except Exception:
            return text
    try:
        cap = int(cap)
    except Exception:
        cap = 200000
    if cap <= 0 or len(text) <= cap:
        return text
    if not _truncate_middle_enabled():
        return text[:cap] + "\n... [TRUNCATED %d chars]" % (len(text) - cap)
    try:
        _path = _save_truncated_output(text) if save else ""

        def _mk_marker(_om):
            if _path:
                return "\n[... TRUNCATED %d chars omitted; full output saved: %s ...]\n" % (_om, _path)
            return "\n[... TRUNCATED %d chars omitted; full output not saved ...]\n" % _om

        _head = int(cap * 0.4)
        _tail = cap - _head
        _marker = _mk_marker(len(text) - cap)
        for _ in range(5):
            _room = cap - len(_marker)
            if _room < 2:
                _head = _tail = 0
                break
            _nh = int(_room * 0.4)
            _nt = _room - _nh
            _nm = _mk_marker(len(text) - _nh - _nt)
            if _nh == _head and _nt == _tail and _nm == _marker:
                break
            _head, _tail, _marker = _nh, _nt, _nm
        _marker = _mk_marker(len(text) - _head - _tail)
        _out = text[:_head] + _marker + (text[-_tail:] if _tail else "")
        if len(_out) > cap:
            _ex = len(_out) - cap
            if _ex <= _tail:
                _tail -= _ex
            else:
                _head = max(0, _head - (_ex - _tail))
                _tail = 0
            _marker = _mk_marker(len(text) - _head - _tail)
            _out = text[:_head] + _marker + (text[-_tail:] if _tail else "")
            if len(_out) > cap:
                return _out[:cap]
        return _out
    except Exception:
        return text[:cap] + "\n... [TRUNCATED %d chars]" % (len(text) - cap)


def truncate(harness, s, n=2000):
    """TRUNC_STRUCT_V1: for dict/list return VALID JSON (truncated+preview+keys)."""
    h = harness
    _truncate_middle = h._truncate_middle
    _truncate_middle_enabled = h._truncate_middle_enabled
    json = h.json
    if isinstance(s, (dict, list)):
        try:
            full = json.dumps(s, ensure_ascii=False)
        except Exception:
            full = str(s)
        if len(full) <= n:
            return full
        base = {"truncated": True, "orig_chars": len(full), "preview": ""}
        if isinstance(s, dict):
            base["keys"] = [str(k) for k in list(s.keys())[:25]]
        overhead = len(json.dumps(base, ensure_ascii=False)) + 30
        _room = max(100, n - overhead)
        _head = int(_room * 0.55)
        _tail = max(80, _room - _head - 20)
        base["preview"] = full[:_head]
        base["tail"] = full[-_tail:]  # TRUNC_DICT_TAIL_V1: errors/rc are at the end
        out = json.dumps(base, ensure_ascii=False)
        if len(out) <= n:
            return out
        base.pop("tail", None)
        base["preview"] = full[:max(80, n - overhead)]
        return json.dumps(base, ensure_ascii=False)
    s = s if isinstance(s, str) else str(s)
    if len(s) <= n:
        return s
    # TRUNC_MIDDLE_V1 (PLE lesson): keep START and END (errors/rc are at the end)
    try:
        _n = max(200, int(n))
        if _truncate_middle_enabled():
            # TRUNCATE_LOG_NOFILE_V1: _truncate is also used in log() messages -> no file write
            return _truncate_middle(s, _n, save=False)
        # GAMA_TRUNCATE_MIDDLE=0: staro ponasanje (head 60% + tail)
        _head = int(_n * 0.6)
        _tail = max(120, _n - _head - 40)
        _cut = len(s) - _head - _tail
        return s[:_head] + "\n...[skraceno %d znakova]...\n" % max(0, _cut) + s[-_tail:]
    except Exception:
        return s[:n] + "...[skraceno]"


