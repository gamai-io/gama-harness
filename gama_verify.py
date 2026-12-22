#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gama_verify.py — deterministicka verifikacija (evidence gate) rezultata alata.

Svrha: PRIJE nego agent smije reci "gotovo", provjeri da rezultat alata ima
STVARNI dokaz (fajl postoji i nije prazan, exit code 0, SQL ima redove,
HC akcija je verified, brain_write stvarno upisao...).

Self-contained: koristi samo stdlib (+ opcionalno requests, ne obavezno).

Javni API:
    verify(tool, args, result, ctx=None) -> {"ok": bool, "evidence": str, "reason": str}
    has_evidence(tool, result) -> bool
    file_exists(path) -> bool

Primjer integracije u tool-loop (nakon izvrsenja svakog alata):

    from gama_verify import verify
    ...
    res = _exec_tool_timed(name, args, timeout)
    v = verify(name, args, res)
    if not v["ok"]:
        messages.append({"role": "tool", "tool_call_id": tc.get("id", ""),
                         "content": json.dumps(res)})
        messages.append({"role": "system",
            "content": "VERIFY_GATE: alat '%s' nije dao dokaz (%s). "
                       "Ne tvrdi da je uradjeno — provjeri/popravi." % (name, v["reason"])})
        continue
    # tek sada je dozvoljeno reci da je uradjeno

Pokreni samotest:  python3 gama_verify.py
"""

import os
import re
import json
import urllib.parse

# ---------------------------------------------------------------------------
# Klasifikacija alata po tipu dokaza
# ---------------------------------------------------------------------------

FILE_TOOLS = {
    # dokumenti / tabele / PDF
    "make_doc", "doc", "make_docx", "make_pdf", "pdf", "make_xlsx", "xlsx",
    "make_pptx", "pptx", "report_make", "report", "gama_doc", "gama_report",
    # mediji
    "image", "img", "slika", "generate_image", "video", "generate_video",
    "tts", "voice", "speak", "qr", "media", "media_make",
    # poslovno
    "ponuda", "offer", "quote", "gama_ponuda",
} | {
    # MCP/opencode varijante
    "gama_media", "gama-media", "create_offer",
}

RUN_TOOLS = {
    "run", "shell", "bash", "sh", "zsh", "exec", "execute", "cmd",
    "powershell", "ps", "ssh", "gama_run", "gama_script", "script",
    "machine_run", "shell_run", "local_bash", "local_shell",
    "gama-local_bash",
}

SQL_TOOLS = {
    "sql", "query", "db_query", "gama_sql", "brain_sql", "sql_query",
    "run_sql", "select",
}

HC_TOOLS = {
    # HC / ekran / GUI akcije
    "hc", "hc_cmd", "screenshot", "screenshots", "shot", "shot_fast",
    "screenshot_b64", "shot_region", "som", "uiact", "uia", "uiatree",
    "ui_list", "ui_set", "ui_click", "type", "type_text", "tap", "click",
    "smartclick", "smarttype", "key", "press_key", "key_combo", "open",
    "open_app", "open_app_smart", "clean_popups", "find", "find_text",
    "find_region", "ocr", "ocr_text", "ocr_win", "activate", "focus",
    "windows", "watch_text", "mouse_move", "mouse_drag", "mouse_scroll",
    "drag", "scroll", "vision_ask", "see", "observe_screen",
}

BRAIN_TOOLS = {
    "brain_write", "brain-memory_write", "brain_write_fact", "write_memory",
    "memory_write", "remember", "mem_save", "cognee_remember",
}

DEFAULT_EVIDENCE_MAX = 240


# ---------------------------------------------------------------------------
# Pomocne funkcije
# ---------------------------------------------------------------------------

def _trunc(s, n=DEFAULT_EVIDENCE_MAX):
    if s is None:
        return ""
    s = str(s)
    return s if len(s) <= n else s[: n - 3] + "..."


def file_exists(path):
    """True ako putanja postoji i to je fajl (ne direktorij)."""
    if not path or not isinstance(path, str):
        return False
    try:
        return os.path.isfile(path)
    except (OSError, ValueError):
        return False


def _looks_like_path(s):
    """Grubi filter da se string interpretira kao putanja (ima / ili \\ ili C:)."""
    if not isinstance(s, str):
        return False
    s = s.strip()
    if len(s) < 2:
        return False
    if re.match(r"^[A-Za-z]:[\\/]", s):          # C:\... ili C:/...
        return True
    if s.startswith("\\\\"):                      # UNC
        return True
    if "/" in s:                                  # /opt/gama-harness/x.png, out/f.pdf
        return True
    if "\\" in s:
        return True
    return False


def _clean_path(p):
    """Izvuci cistu putanju iz stringa: [FILE: x], /download?path=x, navodnici."""
    if not isinstance(p, str):
        return None
    p = p.strip().strip('"').strip("'")
    m = re.search(r"\[FILE:\s*(.+?)\]", p)
    if m:
        p = m.group(1).strip()
    if "download?path=" in p:
        try:
            q = urllib.parse.urlparse(p).query
            vals = urllib.parse.parse_qs(q).get("path")
            if vals:
                p = vals[0]
        except Exception:
            pass
    p = p.strip().strip('"').strip("'")
    if not p or p in ("-", "None", "null"):
        return None
    return p


def _is_remote(p):
    """Remote (van ove masine) — po specifikaciji: /home/... ili Windows C:\\."""
    if not p:
        return False
    if p.startswith("/home"):
        return True
    if re.match(r"^[A-Za-z]:", p):
        return True
    if p.startswith("\\\\"):
        return True
    return False


_PATH_KEYS = (
    "path", "file", "filepath", "file_path", "file_marker", "local",
    "local_path", "out", "output", "pdf", "docx", "xlsx", "img", "image",
    "video", "audio", "download", "result_path", "saved", "location",
)


def _extract_paths(result, args, ctx=None):
    """Skupi sve kandidat-putanje iz rezultata i argumenata (dedup, redoslijed)."""
    found = []

    def add(v):
        c = _clean_path(v)
        if c and _looks_like_path(c) and c not in found:
            found.append(c)

    if isinstance(result, dict):
        for k in _PATH_KEYS:
            add(result.get(k))
        # iz "say"/teksta: [FILE: ...]
        for k in ("say", "text", "message", "content"):
            v = result.get(k)
            if isinstance(v, str):
                for m in re.findall(r"\[FILE:\s*([^\]]+)\]", v):
                    add(m)
        # ugnijezdeni objekti
        for k in ("data", "result", "response", "meta"):
            sub = result.get(k)
            if isinstance(sub, dict):
                for p in _extract_paths(sub, {}):
                    if p not in found:
                        found.append(p)
    elif isinstance(result, str):
        for m in re.findall(r"\[FILE:\s*([^\]]+)\]", result):
            add(m)
        if _looks_like_path(result.strip()):
            add(result.strip())

    if isinstance(args, dict):
        for k in ("out", "path", "file", "output", "save_to", "save"):
            add(args.get(k))

    if isinstance(ctx, dict):
        for k in ("path", "out", "file"):
            add(ctx.get(k))

    return found


def _stringify(result):
    """Sve tekstualne dijelove rezultata spoji za heuristiku."""
    parts = []
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        for k in ("out", "stdout", "stderr", "err", "say", "raw", "output",
                  "text", "message", "detail", "reason"):
            v = result.get(k)
            if isinstance(v, str):
                parts.append(v)
    return "\n".join(parts)


def _field(result, keys):
    if not isinstance(result, dict):
        return None
    for k in keys:
        if k in result and result.get(k) not in (None, ""):
            return result.get(k)
    return None


def _obviously_missing(result):
    """Da li rezultat sam po sebi kaze da fajl ne postoji / da je pao."""
    if not isinstance(result, dict):
        return False
    if result.get("ok") is False:
        return True
    b = result.get("bytes", result.get("size"))
    if isinstance(b, int) and b == 0:
        return True
    txt = _stringify(result).lower()
    for bad in ("ne postoji", "not found", "no such file", "nenadjen",
                "nije nadjen", "missing file"):
        if bad in txt:
            return True
    return False


def _res(ok, evidence="", reason=""):
    return {"ok": bool(ok), "evidence": _trunc(evidence), "reason": _trunc(reason)}


# ---------------------------------------------------------------------------
# Verifikatori po tipu alata
# ---------------------------------------------------------------------------

def _verify_file(tool, args, result, ctx):
    paths = _extract_paths(result, args, ctx)
    if not paths:
        return _res(False, "", "%s: nema putanje u rezultatu (nista nije proizvedeno)" % tool)

    good = []
    missing = []
    for p in paths:
        if file_exists(p):
            try:
                sz = os.path.getsize(p)
            except OSError:
                sz = 0
            if sz > 0:
                good.append("%s (%dB)" % (p, sz))
            else:
                return _res(False, "", "%s: fajl postoji ali je PRAZAN (0B): %s" % (tool, p))
        elif _is_remote(p):
            if _obviously_missing(result):
                return _res(False, "", "%s: remote fajl se navodi kao nepostojeci: %s" % (tool, p))
            good.append("remote:%s" % p)
        else:
            missing.append(p)

    if good:
        ev = "; ".join(good)
        reason = "dokaz: %d fajl(ova) OK" % len(good)
        if missing:
            reason += " | nedostaju: %s" % ", ".join(missing[:3])
        return _res(True, ev, reason)
    return _res(False, "", "%s: ni jedan navedeni fajl ne postoji: %s" % (tool, ", ".join(missing[:3])))


def _verify_run(tool, args, result, ctx):
    if result is None:
        return _res(False, "", "%s: nema rezultata" % tool)
    if isinstance(result, dict) and result.get("ok") is False:
        return _res(False, "", "%s: ok=false: %s" % (tool, _trunc(result.get("err"))))

    rc = _field(result, ("exit", "exit_code", "rc", "returncode", "code"))
    if isinstance(rc, int) and rc != 0:
        return _res(False, "exit=%d" % rc, "%s: ne-nulti exit code %d" % (tool, rc))

    txt = _stringify(result)
    if "Traceback" in txt:
        return _res(False, "", "%s: Traceback u izlazu" % tool)
    if re.search(r"(^|[\s\[\":])(error|greska|greška|exception)([\s\]\":]|$)", txt, re.I):
        return _res(False, "", "%s: 'error'/'exception' u izlazu" % tool)

    ev = _field(result, ("out", "stdout", "raw", "output", "say", "text")) or ""
    return _res(True, _trunc(ev), "%s: exit 0 / ok, bez greske" % tool)


def _verify_sql(tool, args, result, ctx):
    if not isinstance(result, dict):
        return _res(False, "", "%s: nema strukturiranog rezultata" % tool)

    rows = _field(result, ("rows", "data", "records", "result", "results", "values"))
    if isinstance(rows, list):
        if len(rows) > 0:
            return _res(True, "%d redova" % len(rows), "%s: upit vratio %d redova" % (tool, len(rows)))
        if result.get("ok") is True:
            return _res(True, "ok (0 redova)", "%s: eksplicitno ok, 0 redova" % tool)
        return _res(False, "0 redova", "%s: upit vratio 0 redova i nema eksplicitnog ok" % tool)

    if result.get("ok") is True:
        return _res(True, _trunc(_stringify(result)), "%s: eksplicitno ok" % tool)

    return _res(False, "", "%s: nema redova ni ok flag" % tool)


def _verify_hc(tool, args, result, ctx):
    if not isinstance(result, dict):
        return _res(False, "", "%s: nema rezultata" % tool)

    if result.get("verified") is True:
        return _res(True, "verified=true", "%s: potvrdjeno (verified)" % tool)

    if result.get("ok") is True:
        for k in ("file", "path", "png_b64", "image", "img", "say", "text",
                  "result", "raw", "data"):
            v = result.get(k)
            if v not in (None, "", [], {}):
                return _res(True, "%s=%s" % (k, _trunc(v, 80)),
                            "%s: ok=true sa dokazom '%s'" % (tool, k))
        return _res(False, "", "%s: ok=true ali bez ikakvog dokaza (prazno)" % tool)

    return _res(False, "", "%s: nema verified ni ok" % tool)


def _verify_brain(tool, args, result, ctx):
    if not isinstance(result, dict):
        return _res(False, "", "%s: nema rezultata" % tool)
    if result.get("ok") is False:
        return _res(False, "", "%s: ok=false" % tool)

    txt = json.dumps(result, ensure_ascii=False)
    m = re.search(r"(Zapam\w*|zapam\w*|written|saved|upisano|sacuvano)", txt)
    if result.get("ok") is True or m:
        ev = m.group(1) if m else "ok=true"
        return _res(True, ev, "%s: potvrden upis (%s)" % (tool, ev))
    return _res(False, "", "%s: nema potvrde upisa (ni ok ni 'Zapam'/'written')" % tool)


def _verify_default(tool, args, result, ctx):
    if isinstance(result, dict):
        ok = result.get("ok", None)
        if ok is None:
            ok = bool(result) and not any(k in result for k in ("err", "error", "reason", "detail", "failed", "timeout"))
        ev = _trunc(_stringify(result)) or _trunc(result.get("err"))
        return _res(bool(ok), ev if ok else "", "" if ok else "%s: ok=false" % tool)
    if isinstance(result, str):
        return _res(bool(result.strip()), _trunc(result), "")
    return _res(bool(result), _trunc(result), "")


_DISPATCH = [
    (FILE_TOOLS, _verify_file),
    (RUN_TOOLS, _verify_run),
    (SQL_TOOLS, _verify_sql),
    (HC_TOOLS, _verify_hc),
    (BRAIN_TOOLS, _verify_brain),
]


# ---------------------------------------------------------------------------
# Javni API
# ---------------------------------------------------------------------------

def verify(tool, args, result, ctx=None):
    """
    Deterministicki provjeri rezultat alata.

    Vraca {"ok": bool, "evidence": str, "reason": str}.
    """
    t = (tool or "").strip().lower()
    if ctx is not None and not isinstance(ctx, dict):
        ctx = {"value": ctx}

    for names, fn in _DISPATCH:
        if t in names:
            try:
                return fn(t, args or {}, result, ctx)
            except Exception as e:  # verifikator nikad ne smije srusiti loop
                return _res(False, "", "verifier greska (%s): %s" % (t, _trunc(e)))

    try:
        return _verify_default(t, args or {}, result, ctx)
    except Exception as e:
        return _res(False, "", "verifier greska (%s): %s" % (t, _trunc(e)))


def has_evidence(tool, result):
    """Kratki boolean: ima li rezultat dokaz (bez argumenata)."""
    return verify(tool, {}, result).get("ok", False)


# ---------------------------------------------------------------------------
# Samotest
# ---------------------------------------------------------------------------

def _self_test():
    import tempfile

    tmpdir = tempfile.mkdtemp(prefix="gama_verify_")
    good_doc = os.path.join(tmpdir, "dokument.docx")
    with open(good_doc, "wb") as f:
        f.write(b"PK\x03\x04 dummy docx content")
    empty_file = os.path.join(tmpdir, "prazan.pdf")
    open(empty_file, "wb").close()

    cases = []

    # 1) make_doc, lokalni fajl postoji i nije prazan -> PASS
    cases.append(("make_doc OK (lokalni, neprazan)",
                  "make_doc", {}, {"ok": True, "path": good_doc,
                                   "bytes": os.path.getsize(good_doc)}, True))

    # 2) make_doc, putanja ne postoji -> FAIL
    cases.append(("make_doc FAIL (nema fajla)",
                  "make_doc", {},
                  {"ok": True, "path": os.path.join(tmpdir, "nema.docx")}, False))

    # 3) make_doc, prazan fajl -> FAIL
    cases.append(("make_doc FAIL (0B)",
                  "make_doc", {}, {"ok": True, "path": empty_file, "bytes": 0}, False))

    # 4) make_doc, putanja iz [FILE: ...] markera -> PASS
    cases.append(("make_doc OK ([FILE:] marker)",
                  "make_doc", {},
                  {"ok": True, "say": "Dokument napravljen.\n\n[FILE: %s]" % good_doc}, True))

    # 5) make_doc, remote (/home/...) -> PASS (evidence=remote)
    cases.append(("make_doc OK (remote /home)",
                  "ponuda", {}, {"ok": True, "file_marker": "[FILE: /home/ubuntu/ponuda.pdf]",
                                 "file": "/home/ubuntu/ponuda.pdf"}, True))

    # 6) run, exit 0 -> PASS
    cases.append(("run OK (exit 0)",
                  "run", {}, {"ok": True, "exit": 0, "out": "sve uredu"}, True))

    # 7) run, exit 1 -> FAIL
    cases.append(("run FAIL (exit 1)",
                  "run", {}, {"ok": True, "exit": 1, "stderr": "greska"}, False))

    # 8) run, Traceback -> FAIL
    cases.append(("run FAIL (Traceback)",
                  "shell", {}, {"ok": True, "exit": 0,
                                "out": "Traceback (most recent call last):"}, False))

    # 9) sql, ima redove -> PASS
    cases.append(("sql OK (redovi)",
                  "sql", {}, {"ok": True, "rows": [{"konto": "2111176"}]}, True))

    # 10) sql, bez redova i bez ok -> FAIL
    cases.append(("sql FAIL (0 redova, bez ok)",
                  "sql", {}, {"rows": []}, False))

    # 11) hc, verified -> PASS
    cases.append(("hc OK (verified)",
                  "uiact", {}, {"ok": True, "verified": True}, True))

    # 12) hc, ok ali bez dokaza -> FAIL
    cases.append(("hc FAIL (ok, prazno)",
                  "type", {}, {"ok": True}, False))

    # 13) brain_write, ok + 'Zapam..' -> PASS
    cases.append(("brain_write OK",
                  "brain_write", {}, {"ok": True, "say": "Zapamceno."}, True))

    # 14) default, ok false -> FAIL
    cases.append(("default FAIL (ok=false)",
                  "nepoznat_alat", {}, {"ok": False, "err": "x"}, False))

    passed = failed = 0
    print("gama_verify self-test (tmp=%s)" % tmpdir)
    print("-" * 72)
    for name, tool, args, result, expected in cases:
        v = verify(tool, args, result)
        ok = (v["ok"] == expected)
        flag = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        else:
            failed += 1
        print("[%s] %-34s tool=%-12s => ok=%s (ocekivano=%s) ev=%s" %
              (flag, name, tool, v["ok"], expected, v["evidence"][:48]))
        if not ok:
            print("        reason: %s" % v["reason"])

    # has_evidence smoke-test
    hb1 = has_evidence("sql", {"rows": [1, 2, 3]})
    hb2 = has_evidence("sql", {"rows": []})
    print("-" * 72)
    print("has_evidence: sql(3 reda)=%s  sql(0)=%s" % (hb1, hb2))
    print("-" * 72)
    print("REZULTAT: %d/%d PASS, %d FAIL" % (passed, passed + failed, failed))
    return failed == 0


if __name__ == "__main__":
    import sys
    sys.exit(0 if _self_test() else 1)
