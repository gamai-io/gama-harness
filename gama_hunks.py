"""HUNK_APPROVE_V1 - preview/apply unified diff po hunkovima.

Samostalan modul (ne uvozi gama_harness, bez side-effecta).
  parse(diff_text) -> [ {index, file, header, lines, old_start, old_count, new_start, new_count} ]
  preview(diff_text, select=None) -> {ok, hunks:[{index,file,header,summary,adds,dels}], selected}
  apply(diff_text, select=None, dry_run=False, backup=True)
      -> {ok, applied:[idx], rejected:[idx], errors:[str], skipped, dry_run, backups, files}

- old/new blokovi se grade iz tijela hunka (prefix ' ', '-', '+').
- kontekst se trazi po linijama unutar +/-WINDOW linija oko old_start (fuzzy offset).
- upis je atomski: tempfile u istom direktoriju + os.replace; opcionalni .bak_<ts>.
- path restrikcija: realpath mora biti pod /tmp, /opt/gama-harness/gama_repos ili /opt/gama-harness;
  odbijena su osjetljiva imena (token/secret/password/...) i zasticeni fajlovi.
"""
import contextlib
import os
import re
import tempfile
import time

WINDOW = 20  # fuzzy offset u linijama

ALLOWED_ROOTS = ("/tmp", "/opt/gama-harness/gama_repos", "/opt/gama-harness")
_DENY_SEG = (".ssh", ".aws", ".gnupg", ".kube", ".docker", ".netrc", ".pgpass")
_DENY_NAME = re.compile(
    r"(^|[._-])(token|secret|passwd|password|credentials?|apikey|api_key)s?([._-]|$)",
    re.IGNORECASE,
)
# ekvivalent _FS_DENY_ABS (harness) - ovi fajlovi se ne smiju mijenjati
_PROTECTED_ABS = (
    "/opt/gama-harness/gama_harness.py",
    "/opt/gama-harness/harness.json",
    "/opt/gama-harness/providers.json",
    "/opt/gama-harness/hosts.json",
    "/opt/gama-harness/watchdog_state.json",
    "/opt/gama-harness/_approvals.json",
    "/opt/gama-harness/_approvals.db",
    "/opt/gama-harness/_schedule.json",
    "/opt/gama-harness/gama_sigil_guard.py",
    "/opt/gama-harness/gama_policy.py",
    "/etc/gama-harness.env",
    "/etc/gama-hc-token",
    "/etc/gama-hc-token.txt",
    "/etc/shadow",
    "/etc/gshadow",
    "/opt/gama-harness/.ssh",
    "/opt/gama-harness/.aws",
    "/opt/gama-harness/.gnupg",
    "/opt/gama-harness/.netrc",
    "/opt/gama-harness/.pgpass",
)

_HUNK_RE = re.compile(r"^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@(.*)$")

__all__ = ["ALLOWED_ROOTS", "WINDOW", "apply", "parse", "preview"]


def _strip_ab(p):
    if p.startswith("a/") or p.startswith("b/"):
        return p[2:]
    return p


def parse(diff_text):
    """Vrati listu hunkova; tijelo se cita po old_count/new_count (bez dvosmislenosti '--- ')."""
    hunks = []
    cur_file = None
    pending_old = None
    hunk = None
    idx = 0
    old_rem = new_rem = 0
    for raw in str(diff_text or "").splitlines():
        line = raw.rstrip("\r")
        if old_rem > 0 or new_rem > 0:
            if line.startswith("\\"):
                continue
            if line == "":
                if hunk is not None:
                    hunk["lines"].append(" ")
                old_rem -= 1
                new_rem -= 1
            else:
                tag = line[:1]
                if tag == " ":
                    if hunk is not None:
                        hunk["lines"].append(line)
                    old_rem -= 1
                    new_rem -= 1
                elif tag == "-":
                    if hunk is not None:
                        hunk["lines"].append(line)
                    old_rem -= 1
                elif tag == "+":
                    if hunk is not None:
                        hunk["lines"].append(line)
                    new_rem -= 1
                else:
                    old_rem = new_rem = 0  # nije tijelo -> tretiraj kao header
            old_rem = max(old_rem, 0)
            new_rem = max(new_rem, 0)
            if old_rem > 0 or new_rem > 0:
                continue
        if line.startswith("diff --git"):
            hunk = None
            continue
        if line.startswith("--- "):
            pending_old = line[4:].strip().split("\t")[0]
            continue
        if line.startswith("+++ "):
            new = line[4:].strip().split("\t")[0]
            p = new
            if p in ("/dev/null", "nul", ""):
                p = pending_old
            p = _strip_ab(p or "")
            cur_file = None if p in ("", "/dev/null", "nul") else p
            hunk = None
            continue
        if line.startswith("@@"):
            m = _HUNK_RE.match(line)
            if not m or not cur_file:
                hunk = None
                old_rem = new_rem = 0
                continue
            oc = int(m.group(2)) if m.group(2) is not None else 1
            nc = int(m.group(4)) if m.group(4) is not None else 1
            hunk = {
                "index": idx,
                "file": cur_file,
                "header": line,
                "lines": [],
                "old_start": int(m.group(1)),
                "old_count": oc,
                "new_start": int(m.group(3)),
                "new_count": nc,
            }
            hunks.append(hunk)
            idx += 1
            old_rem, new_rem = oc, nc
            continue
    return hunks


def _hunk_blocks(h):
    old, new = [], []
    for ln in h.get("lines") or []:
        tag = ln[:1]
        body = ln[1:]
        if tag == " ":
            old.append(body)
            new.append(body)
        elif tag == "-":
            old.append(body)
        elif tag == "+":
            new.append(body)
    return old, new


def _summary(h, adds, dels):
    first = ""
    for ln in h.get("lines") or []:
        if ln[:1] in ("+", "-") and ln[1:].strip():
            first = ln[1:].strip()
            break
    s = "+%d/-%d" % (adds, dels)
    if first:
        s += " " + first[:60]
    return s


def preview(diff_text, select=None):
    hunks = parse(diff_text)
    items = []
    for h in hunks:
        adds = sum(1 for ln in h["lines"] if ln[:1] == "+")
        dels = sum(1 for ln in h["lines"] if ln[:1] == "-")
        items.append({
            "index": h["index"],
            "file": h["file"],
            "header": h["header"],
            "summary": _summary(h, adds, dels),
            "adds": adds,
            "dels": dels,
        })
    if select is None:
        selected = [h["index"] for h in hunks]
    else:
        if isinstance(select, int):
            select = [select]
        selected = []
        for s in select:
            try:
                si = int(s)
            except (TypeError, ValueError):
                continue
            if 0 <= si < len(hunks) and si not in selected:
                selected.append(si)
    return {"ok": True, "hunks": items, "selected": selected, "count": len(items)}


def _deny(resolved):
    parts = [p for p in resolved.split("/") if p]
    if any(p in _DENY_SEG for p in parts):
        return "osjetljiv segment (%s)" % resolved
    base = os.path.basename(resolved)
    if base in (".env", ".netrc", ".pgpass", "credentials", "authorized_keys"):
        return "osjetljivo ime (%s)" % base
    if base.startswith(("id_rsa", "id_ed25519")) or base.endswith((".pem", ".key", ".kdbx")):
        return "osjetljiv kljuc (%s)" % base
    if _DENY_NAME.search(base):
        return "osjetljivo ime - token/secret/password (%s)" % base
    for a in _PROTECTED_ABS:
        if resolved == a or resolved.startswith(a.rstrip("/") + "/"):
            return "zasticen fajl (%s)" % a
    return None


def _under_roots(resolved):
    for root in ALLOWED_ROOTS:
        rr = os.path.realpath(root)
        if resolved == rr or resolved.startswith(rr.rstrip("/") + "/"):
            return True
    return False


def _resolve_raw(raw):
    p = str(raw or "").strip()
    if not p:
        return ""
    p = os.path.expanduser(p)
    if not os.path.isabs(p):
        for root in ALLOWED_ROOTS:
            cand = os.path.join(root, p)
            if os.path.exists(cand):
                return cand
        p = os.path.join("/tmp", p)
    return p


def _safe_path(raw):
    p = _resolve_raw(raw)
    if not p:
        return None, "prazna putanja"
    rp = os.path.realpath(p)
    why = _deny(rp) or _deny(p.replace("\\", "/"))
    if why:
        return None, why
    if not _under_roots(rp):
        return None, "putanja van dozvoljenih korijena (/tmp,/opt/gama-harness/gama_repos,/opt/gama-harness)"
    return rp, None


def _find_position(cur, old_lines, expected, window=WINDOW):
    n = len(old_lines)
    if n == 0:
        # old_count==0 => cist insert; unified diff: ubaci NAKON linije old_start
        # (expected je old_start-1, pa +1 vraca na tacnu poziciju)
        return max(0, min(len(cur), expected + 1))
    if n > len(cur):
        return None
    lo = max(0, expected - window)
    hi = min(len(cur) - n, expected + window)
    if hi < lo:
        return None
    for p in sorted(range(lo, hi + 1), key=lambda x: (abs(x - expected), x)):
        if cur[p:p + n] == old_lines:
            return p
    return None


def _backup_path(path, ts):
    base = "%s.bak_%s" % (path, ts)
    if not os.path.exists(base):
        return base
    n = 1
    while True:
        cand = "%s_%d" % (base, n)
        if not os.path.exists(cand):
            return cand
        n += 1


def apply(diff_text, select=None, dry_run=False, backup=True):
    hunks = parse(diff_text)
    errors = []
    if not hunks:
        return {"ok": False, "applied": [], "rejected": [], "skipped": [],
                "errors": ["nema parsiranih hunkova"], "dry_run": bool(dry_run),
                "backups": {}, "files": []}

    if select is None:
        sel = [h["index"] for h in hunks]
    else:
        if isinstance(select, int):
            select = [select]
        sel = []
        for s in select:
            try:
                si = int(s)
            except (TypeError, ValueError):
                errors.append("neispravan indeks: %r" % (s,))
                continue
            if si < 0 or si >= len(hunks):
                errors.append("indeks van opsega: %d" % si)
                continue
            if si not in sel:
                sel.append(si)
    selset = set(sel)
    skipped = [h["index"] for h in hunks if h["index"] not in selset]

    by_file = {}
    order = []
    for h in hunks:
        if h["index"] in selset:
            f = h["file"]
            if f not in by_file:
                by_file[f] = []
                order.append(f)
            by_file[f].append(h)

    ts = time.strftime("%Y%m%d_%H%M%S")
    applied, rejected, files_changed, backups = [], [], [], {}
    plan = []  # (path, file, orig, newtext, [indices])

    for f in order:
        hs = by_file[f]
        path, why = _safe_path(f)
        if not path:
            for h in hs:
                rejected.append(h["index"])
                errors.append("%s: %s" % (f, why))
            continue
        exists = os.path.exists(path)
        if exists:
            try:
                with open(path, encoding="utf-8", errors="surrogateescape") as fh:
                    orig = fh.read()
            except Exception as e:
                for h in hs:
                    rejected.append(h["index"])
                errors.append("%s: citanje palo (%s)" % (f, str(e)[:120]))
                continue
        else:
            orig = ""
        had_nl = orig.endswith("\n")
        cur = orig.splitlines()
        drift = 0
        file_ok = True
        file_err = None
        for h in hs:
            old, new = _hunk_blocks(h)
            if not exists and old:
                file_ok = False
                file_err = "hunk %d: fajl ne postoji" % h["index"]
                break
            expected = int(h.get("old_start") or 1) - 1 + drift
            pos = _find_position(cur, old, expected, WINDOW)
            if pos is None:
                file_ok = False
                file_err = "hunk %d: kontekst nije nadjen u +/-%d linija" % (h["index"], WINDOW)
                break
            cur[pos:pos + len(old)] = new
            drift += len(new) - len(old)
        if not file_ok:
            for h in hs:
                rejected.append(h["index"])
            errors.append("%s: %s" % (f, file_err))
            continue
        newtext = "\n".join(cur)
        if had_nl or (not orig and cur):
            newtext += "\n"
        plan.append((path, f, orig, newtext, [h["index"] for h in hs]))

    if dry_run:
        for path, _f, _orig, _newtext, idxs in plan:
            applied.extend(idxs)
            files_changed.append(path)
        return {
            "ok": (len(rejected) == 0 and len(errors) == 0),
            "applied": sorted(set(applied)),
            "rejected": sorted(set(rejected)),
            "errors": errors,
            "skipped": sorted(skipped),
            "dry_run": True,
            "backups": {},
            "files": files_changed,
        }

    for path, f, orig, newtext, idxs in plan:
        try:
            if backup:
                bak = _backup_path(path, ts)
                with open(bak, "w", encoding="utf-8", errors="surrogateescape") as bf:
                    bf.write(orig)
                backups[f] = bak
            d = os.path.dirname(path) or "."
            fd, tmp = tempfile.mkstemp(prefix=".hunk_", dir=d)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape") as tf:
                    tf.write(newtext)
                with contextlib.suppress(Exception):
                    os.chmod(tmp, os.stat(path).st_mode)
                os.replace(tmp, path)
            except Exception:
                try:
                    if os.path.exists(tmp):
                        os.unlink(tmp)
                except Exception:
                    pass
                raise
            applied.extend(idxs)
            files_changed.append(path)
        except Exception as e:
            for i in idxs:
                rejected.append(i)
            errors.append("%s: upis pao (%s)" % (f, str(e)[:120]))

    return {
        "ok": (len(rejected) == 0 and len(errors) == 0),
        "applied": sorted(set(applied)),
        "rejected": sorted(set(rejected)),
        "errors": errors,
        "skipped": sorted(skipped),
        "dry_run": False,
        "backups": backups,
        "files": files_changed,
    }
