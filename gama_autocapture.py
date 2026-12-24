#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gama_autocapture.py — automatic capture of durable lessons after a harness task.

Self-contained module (does NOT touch any other file). After every task/session
it extracts a durable, verifiable lesson and writes it to our shared memory
(claude-mem style, without agent effort).

Flow:
  1. if `llm_call` is given, asks it for STRICT JSON {"lesson","kind","topic"}
     from the task + outcome (only if there is something durable/verifiable);
  2. POST to our brain MCP (default http://127.0.0.1:8065/write,
     body {"topic","fact","kind"}) if available;
     otherwise append to ~/.agents/memory/<dir>/<YYYY-MM-DD>.md as
     `- [date] [harness]: <lesson>`;
  3. dedup (skip if the same lesson is already recorded);
  4. NEVER writes secrets (regex guard for keys/tokens/passwords).

Dependencies: pure stdlib + optional `requests`.

Note on memory path:
  GAMA memory plugin indexes `~/.agents/memory/transakcije/`, so that is the DEFAULT
  (so lessons actually enter shared memory). Can be changed via
  env `GAMA_MEM_DIRNAME` (e.g. `transactions`), or `GAMA_MEM_ROOT` for the root.

Running self-test:
  python3 gama_autocapture.py --self-test
"""

import hashlib
import json
import os
import re
import sys
import threading
import urllib.error
import urllib.request
from datetime import datetime

try:
    import requests  # opciono
except Exception:
    requests = None

try:
    import gama_brain_auth as _brain_auth
except Exception:  # pragma: no cover
    try:
        _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import gama_brain_auth as _brain_auth
    except Exception:
        _brain_auth = None


# ----------------------------------------------------------------------------
# Konfiguracija (env-overridable)
# ----------------------------------------------------------------------------
MEM_ROOT = os.path.expanduser(os.environ.get("GAMA_MEM_ROOT", "~/.agents/memory"))
MEM_DIRNAME = os.environ.get("GAMA_MEM_DIRNAME", "transakcije")
memory_write_URL = os.environ.get("GAMA_memory_write", "http://127.0.0.1:8065/write")

HTTP_TIMEOUT = float(os.environ.get("GAMA_AUTOCAPTURE_TIMEOUT", "4"))
MAX_PROMPT_FIELD = 1500
MAX_LESSON_LEN = 600


# ----------------------------------------------------------------------------
# ----------------------------------------------------------------------------
SECRET_PATTERNS = [
    # imenovani kredencijali: key=..., token: ..., password ..., bearer ...
    re.compile(r"(?i)\b(api[_-]?key|secret|token|password|passwd|pwd|bearer|authorization|"
               r"client[_-]?secret|private[_-]?key|access[_-]?key)\b\s*[:=]\s*\S+"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{8,}"),
    # poznati prefiksi kljuceva
    re.compile(r"\bsk-[A-Za-z0-9._\-]{16,}"),          # OpenAI / opencode zen
    re.compile(r"\boc_sk_[A-Za-z0-9._\-]{10,}"),       # opencode-go
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),       # GitHub
    re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}"),    # Slack
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),               # AWS
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),         # Google API
    re.compile(r"\bKGAT_[A-Za-z0-9]{10,}"),            # Kaggle
    # JWT
    re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{4,}"),
    # PEM privatni kljuc
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    # dugi hex/base64 blokovi (tipicno tajne/hash-evi)
    re.compile(r"\b[0-9a-fA-F]{32,}\b"),
    re.compile(r"\b[A-Za-z0-9+/]{40,}={0,2}\b"),
]


def has_secret(text):
    """Return (True, sample_name) if the text contains a secret, otherwise (False, None)."""
    if not text:
        return False, None
    for i, pat in enumerate(SECRET_PATTERNS):
        m = pat.search(text)
        if m:
            return True, "pattern_%d" % i
    return False, None


# ----------------------------------------------------------------------------
# Putanje + dedup
# ----------------------------------------------------------------------------
def _mem_dir():
    return os.path.join(MEM_ROOT, MEM_DIRNAME)


def _today_file(now=None):
    day = (now or datetime.now()).strftime("%Y-%m-%d")
    return os.path.join(_mem_dir(), "%s.md" % day)


def _seen_path():
    return os.path.join(_mem_dir(), ".autocapture_seen")


def _norm(text):
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


def _lesson_hash(text):
    return hashlib.sha1(_norm(text).encode("utf-8")).hexdigest()


def _is_duplicate(lesson):
    """Dedup: hash index + direktan tekst u danasnjem fajlu."""
    h = _lesson_hash(lesson)
    seen = _seen_path()
    try:
        if os.path.exists(seen):
            with open(seen, "r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip() == h:
                        return True
    except OSError:
        pass
    # fallback: substring u danasnjem fajlu
    fp = _today_file()
    try:
        if os.path.exists(fp):
            with open(fp, "r", encoding="utf-8", errors="replace") as fh:
                if _norm(lesson)[:80] and _norm(lesson)[:80] in _norm(fh.read()):
                    return True
    except OSError:
        pass
    return False


def _mark_seen(lesson):
    d = _mem_dir()
    os.makedirs(d, exist_ok=True)
    try:
        with open(_seen_path(), "a", encoding="utf-8") as fh:
            fh.write(_lesson_hash(lesson) + "\n")
    except OSError:
        pass


def _append_memory(lesson, topic, kind, agent="harness", now=None):
    """Safe append to memory file; creates parent folders."""
    d = _mem_dir()
    os.makedirs(d, exist_ok=True)
    day = (now or datetime.now()).strftime("%Y-%m-%d")
    line = "- [%s] [%s]: %s\n" % (day, agent, lesson.strip())
    with open(_today_file(now), "a", encoding="utf-8") as fh:
        fh.write(line)
    return _today_file(now)


# ----------------------------------------------------------------------------
# LLM call (liberal toward signature)
# ----------------------------------------------------------------------------
_PROMPT_TMPL = """Ti izvlacis TRAJNE, PROVJERLJIVE lekcije iz zadatka agenta,
da bi se spremile u zajednicko pamcenje.

Vrati STROGI JSON i NISTA osim JSON-a (bez teksta, bez code fences):
{{"lesson": "<1-2 recenice, ili prazan string ako nema nista trajno>",
 "kind": "lesson" | "fact",
 "topic": "<kratki-slug-teme>"}}

Pravila:
- Upisi lekciju SAMO ako je trajna i provjerljiva (rezultat, nadjen broj/procedura, konkretan fix).
  Ako je zadatak trivijalan/nejasan/pao bez iskoristivog uvida -> "lesson": "".
- kind="fact" za trajne konstante/brojeve/procedure; "lesson" za jednokratni uvid.
- NIKAD ne ukljuci tajne, kredencijale, tokene, lozinke ni privatne podatke.

ZADATAK:
{task}

ISHOD: ok={ok}
RECENO (say):
{say}

TRAJEKTORIJA (alati/koraci):
{traj}
"""


def _build_prompt(task_text, trajectory, say, ok):
    return _PROMPT_TMPL.format(
        task=str(task_text)[:MAX_PROMPT_FIELD],
        ok=bool(ok),
        say=str(say)[:MAX_PROMPT_FIELD],
        traj=str(trajectory)[:MAX_PROMPT_FIELD],
    )


def _call_llm(llm_call, prompt):
    """Call llm_call in a liberal way. Return raw result or None."""
    if llm_call is None:
        return None
    attempts = (
        lambda: llm_call(prompt),
        lambda: llm_call(prompt=prompt),
        lambda: llm_call([{"role": "user", "content": prompt}]),
        lambda: llm_call(messages=[{"role": "user", "content": prompt}]),
    )
    for attempt in attempts:
        try:
            return attempt()
        except TypeError:
            continue
        except Exception:
            return None
    return None


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def _parse_strict_json(raw):
    """Extract the first balanced JSON object from any response."""
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    s = str(raw).strip()
    m = _FENCE.search(s)
    if m:
        s = m.group(1).strip()
    start = s.find("{")
    if start == -1:
        return {}
    depth = 0
    for i in range(start, len(s)):
        c = s[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(s[start:i + 1])
                except Exception:
                    return {}
    return {}


def _slug(text, fallback="harness"):
    s = re.sub(r"[^a-z0-9]+", "-", _norm(text)).strip("-")
    return (s[:60] or fallback)


# ----------------------------------------------------------------------------
# Brain MCP POST
# ----------------------------------------------------------------------------
def _post_brain(url, topic, fact, kind, timeout=None):
    """POST {"topic","fact","kind"} to brain MCP. True if 2xx."""
    payload = {"topic": topic, "fact": fact, "kind": kind}
    to = timeout or HTTP_TIMEOUT
    hdrs = {"Content-Type": "application/json"}
    if _brain_auth is not None:
        hdrs.update(_brain_auth.brain_headers())
    try:
        if requests is not None:
            r = requests.post(url, json=payload, timeout=to, headers=hdrs)
            return 200 <= r.status_code < 300
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data,
            headers=hdrs,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=to) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


# ----------------------------------------------------------------------------
# GLAVNA FUNKCIJA
# ----------------------------------------------------------------------------
def capture(task_text, trajectory, say, ok, llm_call=None, memory_write_url=None):
    """Extract and write a durable lesson.

    Return dict: {written, via, reason, lesson, topic, kind, file?}
    """
    result = {
        "written": False, "via": None, "reason": None,
        "lesson": None, "topic": None, "kind": None,
    }

    if llm_call is None:
        result["reason"] = "no_llm"
        return result

    prompt = _build_prompt(task_text, trajectory, say, ok)
    raw = _call_llm(llm_call, prompt)
    parsed = _parse_strict_json(raw)

    lesson = str(parsed.get("lesson") or "").strip()
    if not lesson:
        result["reason"] = "nothing_durable"
        return result

    if len(lesson) > MAX_LESSON_LEN:
        lesson = lesson[:MAX_LESSON_LEN].rstrip()

    if _is_duplicate(lesson):
        result["lesson"] = lesson
        result["reason"] = "duplicate"
        return result

    # tajne NIKAD
    secret, pname = has_secret(lesson)
    if secret:
        result["lesson"] = lesson
        result["reason"] = "secret_guard:%s" % pname
        return result

    kind = parsed.get("kind")
    if kind not in ("lesson", "fact"):
        kind = "lesson"
    topic = _slug(parsed.get("topic") or "", fallback="harness")

    result.update({"lesson": lesson, "topic": topic, "kind": kind})

    url = memory_write_url or memory_write_URL
    if _post_brain(url, topic, lesson, kind):
        result.update({"written": True, "via": "brain"})
    else:
        fp = _append_memory(lesson, topic, kind)
        result.update({"written": True, "via": "file", "file": fp})

    _mark_seen(lesson)
    return result


# ----------------------------------------------------------------------------
# SELF-TEST
# ----------------------------------------------------------------------------
class _BrainStub(object):
    """Small HTTP server that mimics brain MCP /write and records received bodies."""

    def __init__(self):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        self.received = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                ln = int(self.headers.get("Content-Length", "0") or 0)
                body = self.rfile.read(ln) if ln else b""
                try:
                    outer.received.append(json.loads(body.decode("utf-8")))
                except Exception:
                    outer.received.append({"_raw": body.decode("utf-8", "replace")})
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')

            def log_message(self, *a):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.url = "http://127.0.0.1:%d/write" % self.port
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        try:
            self.httpd.shutdown()
        except Exception:
            pass
        try:
            self.httpd.server_close()
        except Exception:
            pass


def _self_test():
    global MEM_ROOT, MEM_DIRNAME
    import tempfile

    failures = []
    checks = []

    def check(name, cond, extra=""):
        ok = bool(cond)
        checks.append((name, ok, extra))
        if not ok:
            failures.append(name)

    tmp = tempfile.mkdtemp(prefix="gama_autocap_")
    old_root, old_dir = MEM_ROOT, MEM_DIRNAME
    MEM_ROOT, MEM_DIRNAME = tmp, "transakcije"

    def fake_llm_factory(payload):
        return lambda *a, **k: json.dumps(payload)

    try:
        # 1) sretan put -> brain
        with _BrainStub() as brain:
            r = capture(
                "koliko iznosi PDV u BiH",
                trajectory=[{"tool": "sql", "ok": True}],
                say="PDV u BiH iznosi 17%.",
                ok=True,
                llm_call=fake_llm_factory(
                    {"lesson": "PDV u BiH iznosi 17%.", "kind": "fact", "topic": "pdv"}),
                memory_write_url=brain.url,
            )
            check("memory_write_ok", r.get("written") and r.get("via") == "brain", str(r))
            check("brain_payload",
                  brain.received and brain.received[0].get("topic") == "pdv"
                  and brain.received[0].get("fact") == "PDV u BiH iznosi 17%."
                  and brain.received[0].get("kind") == "fact",
                  str(brain.received))

        r2 = capture(
            "koliko iznosi PDV u BiH", trajectory=[], say="", ok=True,
            llm_call=fake_llm_factory(
                {"lesson": "PDV u BiH iznosi 17%.", "kind": "fact", "topic": "pdv"}),
            memory_write_url="http://127.0.0.1:9/write",
        )
        check("dedup", (not r2.get("written")) and r2.get("reason") == "duplicate", str(r2))

        # 3) tajna -> guard
        r3 = capture(
            "postavi kljuc", [], "", True,
            llm_call=fake_llm_factory(
                {"lesson": "API key je [REDACTED].", "kind": "lesson", "topic": "keys"}),
            memory_write_url="http://127.0.0.1:9/write",
        )
        check("secret_guard", (not r3.get("written")) and str(r3.get("reason", "")).startswith("secret_guard"),
              str(r3))

        # 4) nista trajno -> skip
        r4 = capture(
            "cao", [], "cao", True,
            llm_call=fake_llm_factory({"lesson": "", "kind": "lesson", "topic": ""}),
            memory_write_url="http://127.0.0.1:9/write",
        )
        check("nothing_durable", (not r4.get("written")) and r4.get("reason") == "nothing_durable", str(r4))

        r5 = capture(
            "popravi vLLM nt.py shadow", [{"tool": "bash", "ok": True}],
            "Uzrok je ~/.gamacode/nt.py koji shadowa stdlib nt.", True,
            llm_call=fake_llm_factory(
                {"lesson": "vLLM pad na startu: ~/.gamacode/nt.py shadowa stdlib 'nt' modul.",
                 "kind": "lesson", "topic": "vllm-shadow"}),
            memory_write_url="http://127.0.0.1:9/write",
        )
        check("file_fallback", r5.get("written") and r5.get("via") == "file", str(r5))
        fp = r5.get("file")
        check("file_exists", fp and os.path.exists(fp), str(fp))
        content = ""
        if fp and os.path.exists(fp):
            with open(fp, "r", encoding="utf-8") as fh:
                content = fh.read()
        today = datetime.now().strftime("%Y-%m-%d")
        want_prefix = "- [%s] [harness]: " % today
        check("file_format", want_prefix in content, repr(content))
        check("file_has_lesson", "shadowa stdlib 'nt'" in content, repr(content))

        # 6) received JSON string with code fence is still parsed
        r6 = capture(
            "x", [], "", True,
            llm_call=lambda *a, **k: '```json\n{"lesson": "Fence test lekcija 123.", "kind": "lesson", "topic": "fence"}\n```',
            memory_write_url="http://127.0.0.1:9/write",
        )
        check("fenced_json", r6.get("written") and r6.get("via") == "file", str(r6))

        # 7) llm_call as second signature (messages=[...])
        def llm_messages(*a, **k):
            if k.get("messages"):
                return {"lesson": "Drugi potpis lekcija 456.", "kind": "lesson", "topic": "sig"}
            raise TypeError("no")
        r7 = capture("y", [], "", True, llm_call=llm_messages,
                     memory_write_url="http://127.0.0.1:9/write")
        check("alt_signature", r7.get("written") and r7.get("via") == "file", str(r7))

        # 8) llm_call None -> no_llm
        r8 = capture("z", [], "", True, llm_call=None)
        check("no_llm", (not r8.get("written")) and r8.get("reason") == "no_llm", str(r8))

    finally:
        MEM_ROOT, MEM_DIRNAME = old_root, old_dir
        try:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
        except Exception:
            pass

    passed = sum(1 for _, ok, _ in checks if ok)
    total = len(checks)
    print("=" * 60)
    print("gama_autocapture self-test: %d/%d PASS" % (passed, total))
    print("=" * 60)
    for name, ok, extra in checks:
        mark = "PASS" if ok else "FAIL"
        print("  [%s] %s" % (mark, name))
        if not ok and extra:
            print("        -> %s" % extra)
    if failures:
        print("FAILURES: %s" % ", ".join(failures))
        return 1
    print("ALL OK")
    return 0


# ----------------------------------------------------------------------------
if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(_self_test())
    # demo CLI: capture iz stdin JSON-a (opciono, korisno za rucne testove)
    sys.stderr.write(
        "gama_autocapture: importuj i pozovi capture(...), ili pokreni --self-test\n"
    )
    sys.exit(0)
