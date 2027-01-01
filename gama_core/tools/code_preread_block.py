"""Extracted from gama_harness (gama_code_preread_block); live harness context resolved at call time."""


def code_preread_block(harness, text):
    """Return (system_message, meta) with repo contents, or (None, {})."""
    h = harness
    _CODE_PREREAD_RE = h._CODE_PREREAD_RE
    _PREREAD_EXT = h._PREREAD_EXT
    _PREREAD_MAX_FILES = h._PREREAD_MAX_FILES
    _PREREAD_MAX_FILE_BYTES = h._PREREAD_MAX_FILE_BYTES
    _PREREAD_MAX_TOTAL = h._PREREAD_MAX_TOTAL
    _PREREAD_SKIP_DIRS = h._PREREAD_SKIP_DIRS
    _fs_deny_name = h._fs_deny_name
    _nt_in_roots = h._nt_in_roots
    _profile_code = h._profile_code
    log = h.log
    os = h.os
    try:
        if str(os.environ.get("GAMA_CODE_PREREAD", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None, {}
        if not _profile_code():
            return None, {}
        m = _CODE_PREREAD_RE.search(str(text or ""))
        if not m:
            return None, {}
        root = os.path.realpath(str(m.group(1)).strip().rstrip(".,;)"))
        if not root or not os.path.isdir(root):
            return None, {}
        try:  # same allowed roots as fs_* tools + ban on sensitive segments
            if not _nt_in_roots(root):
                return None, {}
            if _fs_deny_name(root):
                return None, {}
        except Exception:
            return None, {}
        files = []
        for dp, dn, fn in os.walk(root):
            dn[:] = sorted(d for d in dn if d not in _PREREAD_SKIP_DIRS and not d.startswith("."))
            for f in sorted(fn):
                p = os.path.join(dp, f)
                if not f.endswith(_PREREAD_EXT) and f not in ("Makefile", "Dockerfile"):
                    continue
                try:
                    st = os.stat(p)
                except Exception:
                    continue
                if st.st_size <= 0 or st.st_size > _PREREAD_MAX_FILE_BYTES:
                    continue
                if _fs_deny_name(p):
                    continue
                files.append((p, st.st_size))
        if not files:
            return None, {}
        _prio = {".py": 0, ".ts": 1, ".tsx": 1, ".js": 1, ".go": 2, ".rs": 2, ".sh": 3, ".sql": 4}
        files.sort(key=lambda x: (_prio.get(os.path.splitext(x[0])[1], 5), x[1], x[0]))
        chunks, total, used = [], 0, 0
        for p, sz in files:
            if used >= _PREREAD_MAX_FILES or total + sz > _PREREAD_MAX_TOTAL:
                break
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as fh:
                    body = fh.read()
            except Exception:
                continue
            chunks.append("--- FILE: %s (%d B) ---\n%s" % (os.path.relpath(p, root), sz, body))
            total += sz
            used += 1
        if not chunks:
            return None, {}
        head = ("REPO CONTEXT (CODE_PREREAD_V1): procitao sam repo za tebe; ovo je TRENUTNO stanje fajlova. "
                "NE pozivaj fs_read/fs_glob za ove fajlove (sadrzaj je vec ovdje). Ako ti treba drugi dio fajla, "
                "tek tada fs_read.\n"
                "WORKFLOW: (1) izmijeni potrebne fajlove (fs_write/fs_edit/multi_file_edit), "
                "(2) ODMAH pokreni test_run, (3) ako padne — fs_edit i ponovi; NE citaj ponovo fajl koji si upravo napisao.\n")
        return head + "\n".join(chunks), {"root": root, "files": used, "bytes": total,
                                          "total_found": len(files)}
    except Exception as _cpr:
        try:
            log("CODE_PREREAD_V1 skip: %s" % str(_cpr)[:160])
        except Exception:
            pass
        return None, {}


