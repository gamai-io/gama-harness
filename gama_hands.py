# -*- coding: utf-8 -*-
"""GAMA Hands (GAMA_HANDS_V1) — paralelne "ruke".

Kad zadatak treba VISE radnji, izvrsi ih PARALELNO na vise ruku odjednom
("kao metak"), pametno rasporedjeno (ThreadPoolExecutor).

Ruke (hands) — ALL_HANDS_V1 (prosireno na SVE ruke):
  - hc            : HC komanda na cvoru flote (fleet_hc; lokalni cvor -> hc())
  - shell         : lokalna shell komanda (subprocess, shell=True); ako host nije
                    lokalni -> preko fleet_shell (fleet most)
  - opencode      : lokalni opencode CLI agent (puna GAMA moc)
  - llm           : vLLM bulk (gama_resources.pick_bulk) ili llm_chat fallback
  - vast          : Vast tmux radnici preko /opt/gama-harness/gama_zadatak.sh -> inbox/out
                    (kind: "vast"; grupa: mx_v|mx_go|mx_free|pi_v|pi_go)
  - browser       : Browser AI (chatgpt/gemini/perplexity) na Oracle :8790
                    (kind: "browser"; svc: gemini|chatgpt|codex|perplexity)
  - opencode_serve: opencode web sesija (POST /session + /session/<sid>/message)
                    (kind: "opencode_serve"; url default http://127.0.0.1:4096)

Bez obaveznih zavisnosti: gama_harness se ucitava lazy (nema cirkularnog importa).
"""
import os
import re
import json
import time
import base64
import urllib.parse
import urllib.request
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTS_FILE = os.path.join(HERE, "hosts.json")

try:  # OVERLOAD_GUARD_V1 (07.10.2026)
    import gama_resources as RES
except Exception:
    RES = None

SELF = "contabo"          # ova masina (Contabo) je lokalna ruka
LOCAL_ALIASES = {"local", "localhost", "127.0.0.1", "self", "ovaj", "ova", "ovo",
                 "lokalno", "tu", "contabo", "contabou"}


def _load_harness():
    """Lazy import gama_harness + garantuj da je CONFIG ucitan (import daje DEFAULT).

    HANDS_REUSE_RUNNING_V1 (2026-10-24): kad se gama_hands koristi IZ harness procesa
    (__main__ == gama_harness.py), NE importujemo drugu kopiju modula. `import gama_harness`
    bi napravio drugu instancu sa svojim _MCPM i drugim MCP fleetom, i prepisao bi
    zajednicki gama_mcp_gateway na taj drugi menadzer ( /health cita prvi, /mcp/servers drugi).
    """
    try:
        _m = sys.modules.get("__main__")
        if _m is not None and getattr(_m, "CONFIG", None) is not None \
                and os.path.basename(str(getattr(_m, "__file__", "") or "")) == "gama_harness.py":
            H = _m
        else:
            import gama_harness as H
    except Exception:
        return None
    try:
        # import (bez main) ostavlja DEFAULT_CONFIG (hc_port 7120) -> ucita pravi harness.json
        if not H.CONFIG.get("token"):
            H.CONFIG = H.load_config()
    except Exception:
        pass
    return H


def _fleet_nodes():
    """Fallback lista cvorova iz hosts.json."""
    try:
        with open(HOSTS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data:
            return list(data.keys())
    except Exception:
        pass
    return ["oracle", "linux3", "contabo", "vast"]


# ---- ALL_HANDS_V1: nove ruke -------------------------------------------------

VAST_GROUPS = {"v": "mx_v", "mx_v": "mx_v", "oc": "mx_v",
               "go": "mx_go", "mx_go": "mx_go", "smart": "mx_go",
               "free": "mx_free", "mx_free": "mx_free",
               "pi_v": "pi_v", "pi": "pi_v", "pi_go": "pi_go"}


def _as_text(out):
    if isinstance(out, dict):
        return out.get("out") or json.dumps(out, ensure_ascii=False)
    return str(out or "")


# ---- HANDS_FIX_V1: ciscenje izlaza (ANSI + baner) ---------------------------
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_BANNER_RE = re.compile(r"^\s*[>|]\s*(build|ask|plan|code|agent)\b.*$", re.I)
_MODELONLY_RE = re.compile(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-:]+$")


def _clean_cli(text):
    """Ukloni ANSI escape + opencode/pi baner linije ('> build · model') i markere."""
    t = _ANSI_RE.sub("", str(text or ""))
    keep = []
    for ln in t.splitlines():
        s = ln.strip()
        if not s:
            continue
        if _BANNER_RE.match(s):
            continue
        if s.startswith("READY ") or s.startswith("--- Q") or s.startswith("--- DONE") \
                or s.startswith("--- FAIL") or s.startswith("--- ("):
            continue
        keep.append(ln)
    return "\n".join(keep).strip()


def _is_banner_only(text):
    """True ako je (nakon ciscenja) prazno ILI samo golo ime modela (npr. gemini/gemini-3.8-flash)."""
    c = _clean_cli(text)
    if not c:
        return True
    if _MODELONLY_RE.match(c):
        return True
    return False


# ---- NO_FAKE_OK_V1: prepoznaj tekst-gresku kao NEUSPJEH (ne smije ok:true) ----
# opencode/vast/pi radnici znaju vratiti gresku ("Unexpected server error",
# "svi modeli mrtvi", baner, JSON {"error":..}) a prijaviti ok:true.
_NF_STRONG = (
    "unexpected server error", "unknownerror", "invalid tool", "upstream request failed",
    "svi modeli mrtvi", "svi modeli su mrtvi", "modeli mrtvi", "model unavailable",
    "no models configured", "all models failed", "no api key", "missing api key",
    "traceback (most recent call last)", "gama_no_worker", "gama_no_model",
    "insufficient", "econnrefused", "opencode_error",
)
_NF_WEAK = (
    "connection refused", "connection error", "apiconnectionerror", "could not connect",
    "rate limit", "too many requests", "unauthorized", "forbidden", "payment required",
    "internal server error", "bad gateway", "service unavailable", "model not found",
    "tool execution", "network error", "api error", "invalid api",
)


def _looks_like_error(text):
    """NO_FAKE_OK_V1: True ako je izlaz greska (json error / jak potpis / kratak slab potpis)."""
    c = str(text or "").strip()
    if not c:
        return False
    low = c.lower()
    if any(x in low for x in _NF_STRONG):
        return True
    if low.startswith('{"error') or low.startswith("{'error'") or low.startswith('{\n  "error'):
        return True
    for ln in low.splitlines():
        s = ln.strip()
        if s.startswith("error:") or s.startswith("error -") \
                or s.startswith("greška:") or s.startswith("greska:"):
            return True
    if len(c) <= 300 and any(x in low for x in _NF_WEAK):
        return True
    return False


def _vast_run(prompt, group="auto", timeout=30, node="vast"):
    """Posalji zadatak na Vast tmux radnika i procitaj rezultat.

    HANDS_FIX_V1: bira SAMO zive radnike (exact tmux sesija + pgrep worker proces
    + pos fajl + nije stale pos>inbox). Mrtvi/stale se preskacu (stale pos je
    davao negativan load -> biran prvi -> 90s timeout). Kratak po-zadatku timeout.
    """
    H = _load_harness()
    if H is None:
        return {"ok": False, "kind": "vast", "err": "gama_harness nedostupan"}
    prompt = str(prompt or "").replace("\r", " ").replace("\n", " ").strip()
    if not prompt:
        return {"ok": False, "kind": "vast", "err": "nema prompt"}
    gs = VAST_GROUPS.get(str(group or "").lower(), "")
    order = ["mx_go", "pi_v", "mx_free", "mx_v", "pi_go"]
    if not gs:
        cands = list(order)
    else:
        cands = [gs] + [x for x in order if x != gs]
    b64 = base64.b64encode(prompt.encode("utf-8")).decode("ascii")

    def _mk_send(g):
        return (
            "MSG=$(printf %s '" + b64 + "' | base64 -d); "
            "best=''; bl=999999999; "
            "for d in /tmp/gama_max/" + g + "*; do "
            "  [ -d \"$d\" ] || continue; "
            "  b=$(basename \"$d\"); "
            "  tmux has-session -t \"=$b\" 2>/dev/null || continue; "
            "  pgrep -f \"worker.sh $b \" >/dev/null 2>&1 || continue; "
            "  [ -f \"$d/pos\" ] || continue; "
            "  n=$(cat \"$d/pos\" 2>/dev/null); n=$(echo \"${n:-}\" | tr -dc '0-9'); n=${n:-0}; "
            "  l=$(wc -l < \"$d/inbox\" 2>/dev/null); l=$(echo \"${l:-}\" | tr -dc '0-9'); l=${l:-0}; "
            "  [ \"$n\" -gt \"$l\" ] && continue; "
            "  load=$((l-n)); "
            "  if [ \"$load\" -lt \"$bl\" ]; then bl=$load; best=\"$d\"; fi; "
            "done; "
            "[ -z \"$best\" ] && { echo 'GAMA_NO_WORKER'; exit 0; }; "
            "Q=$(( $(wc -l < \"$best/inbox\") + 1 )); "
            "printf '%s\\n' \"$MSG\" >> \"$best/inbox\"; "
            "echo \"GAMA_WORKER=$(basename $best)\"; echo \"GAMA_Q=$Q\""
        )

    worker, qnum, used = "", "", ""
    for g in cands:
        out = _as_text(H.fleet_shell(node, _mk_send(g), timeout=12).get("out"))
        if not out.strip() or "GAMA_NO_WORKER" in out:
            continue
        worker, qnum = "", ""
        for ln in out.splitlines():
            if ln.startswith("GAMA_WORKER="):
                worker = ln.split("=", 1)[1].strip()
            elif ln.startswith("GAMA_Q="):
                qnum = ln.split("=", 1)[1].strip()
        if worker and qnum:
            used = g
            break
    if not worker or not qnum:
        return {"ok": False, "kind": "vast", "node": node,
                "err": "nema ZIVOG vast radnika (grupe: %s)" % ",".join(cands)}
    qline = "--- Q%s: %s" % (qnum, prompt)
    qb64 = base64.b64encode(qline.encode("utf-8")).decode("ascii")
    path = "/tmp/gama_max/%s" % worker
    poll_cmd = (
        "M=$(printf %s '" + qb64 + "' | base64 -d); "
        "L=$(grep -nF -- \"$M\" " + path + "/out 2>/dev/null | tail -1 | cut -d: -f1); "
        "[ -z \"$L\" ] && { echo 'GAMA_NOSTART'; exit 0; }; "
        "echo \"GAMA_START=$L\"; tail -n +$L " + path + "/out | head -c 20000"
    )
    deadline = time.time() + max(10, int(timeout))
    while time.time() < deadline:
        time.sleep(3)
        rr = _as_text(H.fleet_shell(node, poll_cmd, timeout=min(20, max(6, int(deadline - time.time()) + 4))).get("out"))
        if "GAMA_NOSTART" in rr or not rr.strip():
            continue
        if "--- DONE" not in rr and "--- FAIL" not in rr:
            continue
        body = rr.split("\n", 1)[1] if "\n" in rr else ""
        lines = [l for l in body.splitlines()
                 if not l.startswith("--- Q") and not l.startswith("READY ")]
        text = _clean_cli("\n".join(lines).strip())
        fail = "--- FAIL" in rr
        done = "--- DONE" in rr
        bad = _looks_like_error(text)   # NO_FAKE_OK_V1
        ok = bool(text) and done and not fail and not bad and not _is_banner_only(text)
        return {"ok": ok, "kind": "vast", "node": node, "worker": worker, "group": used, "q": qnum,
                "via": "vast_pool", "done": done, "out": text[-6000:],
                "err": "" if ok else (("radnik vratio gresku: " + text[:160]) if bad else
                                      (rr.strip()[-300:] or "prazan odgovor"))}
    return {"ok": False, "kind": "vast", "node": node, "worker": worker, "group": used, "q": qnum,
            "err": "timeout cekajuci radnika %s (Q%s)" % (worker, qnum)}


def _http_get_json(url, timeout):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


# HANDS_FIX_V1: fallback lanac servisa za single-session Browser AI
_BROWSER_CHAIN = {
    "chatgpt": ["chatgpt", "gemini", "perplexity"],
    "gemini": ["gemini", "chatgpt", "perplexity"],
    "codex": ["codex", "chatgpt", "gemini"],
    "perplexity": ["perplexity", "gemini", "chatgpt"],
}


def _browser_run(prompt, svc="gemini", node="oracle", timeout=40):
    """Browser AI na Oracle (:8790) — chatgpt/gemini/perplexity, bez kljuca (single-session).

    HANDS_FIX_V1: kratak ukupni budget (default 40s). Ako je trazeni svc zauzet
    ([zauzet]), retry pa FALLBACK na drugi svc (npr. chatgpt->gemini->perplexity).
    """
    H = _load_harness()
    if H is None:
        return {"ok": False, "kind": "browser", "err": "gama_harness nedostupan"}
    prompt = str(prompt or "").strip()
    if not prompt:
        return {"ok": False, "kind": "browser", "err": "nema prompt"}
    svc = str(svc or "gemini").strip().lower() or "gemini"
    chain = list(dict.fromkeys(_BROWSER_CHAIN.get(svc, [svc, "gemini", "chatgpt", "perplexity"])))
    q = urllib.parse.quote(prompt, safe="")
    deadline = time.time() + max(15, int(timeout))
    last = ""

    def _parse(raw):
        raw = (raw or "").strip()
        if not raw:
            return ""
        try:
            j = json.loads(raw)
            return j.get("answer") or j.get("text") or ""
        except Exception:
            i = raw.find("{")
            if i >= 0:
                try:
                    j = json.loads(raw[i:raw.rfind("}") + 1])
                    return j.get("answer") or j.get("text") or ""
                except Exception:
                    pass
            return raw

    for idx, s in enumerate(chain):
        remain = deadline - time.time()
        if remain < 5:
            break
        per = int(max(6, remain / max(1, len(chain) - idx)))
        direct = "http://127.0.0.1:8790/ask?svc=%s&q=%s&new=1" % (s, q)
        local_path = "/ask?svc=%s&q=%s&new=1" % (s, q)
        # retry x2 po svc (single-session je cesto kratko zauzet)
        for _ in range(2):
            if time.time() >= deadline:
                break
            j = _http_get_json(direct, per)
            ans = (j or {}).get("answer") or ""
            if not ans and time.time() < deadline:
                try:
                    r = H.fleet_shell(node, "curl -s -m %d 'http://127.0.0.1%s'" % (per, local_path),
                                      timeout=per + 5)
                    ans = _parse(_as_text(r.get("out")))
                except Exception:
                    ans = ""
            busy = "[zauzet" in (ans or "").lower()
            if ans and not busy:
                return {"ok": True, "kind": "browser", "node": node, "svc": s, "via": "browser_ai",
                        "out": ans[-6000:], "err": ""}
            last = ans or last
            time.sleep(2)
    return {"ok": False, "kind": "browser", "node": node, "svc": svc, "via": "browser_ai",
            "out": (last or "")[-2000:], "err": "zauzet/prazan (lanac: %s)" % ",".join(chain)}


def _opencode_parts_text(msg):
    if not isinstance(msg, dict):
        return ""
    texts = []
    for p in (msg.get("parts") or []):
        if isinstance(p, dict) and p.get("type") == "text" and p.get("text"):
            texts.append(str(p["text"]))
    return "\n".join(texts).strip()


def _opencode_serve_run(prompt, url="http://127.0.0.1:4096", model=None, timeout=180):
    """opencode web sesija (perzistentno): POST /session -> sid, POST /session/<sid>/message -> parts[].text."""
    prompt = str(prompt or "")
    if not prompt:
        return {"ok": False, "kind": "opencode_serve", "err": "nema prompt"}
    base = str(url or "http://127.0.0.1:4096").rstrip("/")

    def _post(path, body, tmo):
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(base + path, data=data,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=tmo) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        s = _post("/session", {}, min(20, int(timeout)))
        sid = s.get("id") if isinstance(s, dict) else None
        if not sid:
            return {"ok": False, "kind": "opencode_serve", "err": "nema sid", "out": str(s)[:300]}
        body = {"parts": [{"type": "text", "text": prompt}]}
        if model and "/" in str(model):
            prov, mid = str(model).split("/", 1)
            body["model"] = {"providerID": prov, "modelID": mid}
        msg = _post("/session/%s/message" % sid, body, int(timeout))
        raw = _opencode_parts_text(msg)
        txt = _clean_cli(raw)
        banner = _is_banner_only(raw)
        err_txt = _looks_like_error(txt)       # NO_FAKE_OK_V1
        ok = bool(txt) and not banner and not err_txt
        return {"ok": ok, "kind": "opencode_serve", "sid": sid, "via": "opencode_serve",
                "out": txt[-8000:],
                "err": "" if ok else ("model vratio gresku: " + txt[:160] if err_txt
                                      else ("samo baner/prazan odgovor" if banner else "prazan odgovor"))}
    except Exception as e:
        return {"ok": False, "kind": "opencode_serve", "err": str(e)[:300]}


def hands():
    """Vrati listu dostupnih ruku sa metapodacima."""
    H = _load_harness()
    out = []
    nodes = list(getattr(H, "NODES", []) or []) if H is not None else []
    if not nodes:
        nodes = _fleet_nodes()
    os_map = getattr(H, "NODE_OS", {}) if H is not None else {}
    for n in nodes:
        out.append({"kind": "hc", "name": n, "os": (os_map or {}).get(n, "")})
    out.append({"kind": "shell", "name": SELF, "local": True, "shell": "bash"})
    out.append({"kind": "opencode", "name": "self", "local": True})
    out.append({"kind": "llm", "name": "bulk", "model": "Qwen/Qwen2.5-7B-Instruct-AWQ", "provider": "vast_vllm"})
    out.append({"kind": "llm", "name": "cloud", "model": "deepseek-flash"})
    # ALL_HANDS_V1: nove ruke
    out.append({"kind": "vast", "name": "vast_pool", "node": "vast", "group": "auto",
                "desc": "Vast tmux radnici (samo ZIVI; stale/mrtvi preskoceni; inbox/out)"})
    out.append({"kind": "browser", "name": "oracle_browser", "node": "oracle", "svc": "gemini",
                "url": "http://127.0.0.1:8790", "desc": "Browser AI (chatgpt/gemini/perplexity) na Oracle"})
    out.append({"kind": "opencode_serve", "name": "serve", "url": "http://127.0.0.1:4096",
                "desc": "opencode web sesija (POST /session + /message)"})
    return out


def _pick_kind(run, t, prefer=None):
    kind = str(run.get("kind") or t.get("kind") or "").lower()
    if kind:
        return kind
    if isinstance(prefer, str) and prefer.strip():
        return prefer.strip().lower()
    if isinstance(prefer, (list, tuple)):
        for p in prefer:
            if str(p).strip():
                return str(p).strip().lower()
    # pogodi po poljima
    if run.get("cmd"):
        return "hc" if (run.get("host") or t.get("host")) else "shell"
    if run.get("group") or t.get("group"):
        return "vast"
    if run.get("svc") or t.get("svc"):
        return "browser"
    if (run.get("url") or t.get("url")) and (run.get("prompt") or t.get("prompt")):
        return "opencode_serve"
    if run.get("prompt"):
        return "llm"
    return ""


def _run_one(t, prefer=None):
    H = _load_harness()
    if H is None:
        return {"ok": False, "err": "gama_harness nedostupan"}
    if not isinstance(t, dict):
        return {"ok": False, "err": "task nije dict"}
    run = t.get("run") if isinstance(t.get("run"), dict) else t
    kind = _pick_kind(run, t, prefer)
    if not kind:
        return {"ok": False, "err": "nema kind (hc/shell/opencode/llm)"}

    if kind == "hc":
        host = run.get("host") or t.get("host") or SELF
        cmd = run.get("cmd") or t.get("cmd") or ""
        if not cmd:
            return {"ok": False, "kind": "hc", "host": host, "err": "nema cmd"}
        r = H.fleet_hc(host, cmd, timeout=int(run.get("timeout") or 120))
        return {"ok": bool(r.get("ok")), "kind": "hc", "host": host,
                "out": r.get("out"), "err": r.get("err", "")}

    if kind == "shell":
        cmd = run.get("cmd") or t.get("cmd") or ""
        host = run.get("host") or t.get("host")
        if not cmd:
            return {"ok": False, "kind": "shell", "err": "nema cmd"}
        if host and str(host).lower() not in LOCAL_ALIASES and not H._is_local_target(host):
            r = H.fleet_shell(host, cmd, timeout=int(run.get("timeout") or 120))
            return {"ok": bool(r.get("ok")), "kind": "shell", "host": host,
                    "out": r.get("out"), "err": r.get("err", "")}
        try:
            p = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                               timeout=int(run.get("timeout") or 120))
            return {"ok": p.returncode == 0, "kind": "shell", "host": SELF, "rc": p.returncode,
                    "out": (p.stdout or "").strip()[-6000:], "err": (p.stderr or "").strip()[:400]}
        except Exception as e:
            return {"ok": False, "kind": "shell", "err": str(e)[:200]}

    if kind == "opencode":
        prompt = run.get("prompt") or t.get("prompt") or ""
        if not prompt:
            return {"ok": False, "kind": "opencode", "err": "nema prompt"}
        to = max(15, min(int(run.get("timeout") or 120), 120))  # HANDS_FIX_V1 cap
        r = H.tool_opencode(prompt, run.get("model") or "", timeout=to)
        raw = r.get("out") or ""
        out = _clean_cli(raw)
        banner = _is_banner_only(raw)          # HANDS_FIX_V1: baner modela != odgovor
        err_txt = _looks_like_error(out)       # NO_FAKE_OK_V1
        ok = bool(r.get("ok")) and bool(out) and not banner and not err_txt
        return {"ok": ok, "kind": "opencode", "out": out,
                "err": "" if ok else (r.get("err") or ("model vratio gresku: " + out[:160] if err_txt
                                      else ("samo baner/prazan odgovor" if banner else "prazan odgovor")))}

    if kind in ("llm", "vllm", "bulk", "cloud"):
        prompt = run.get("prompt") or t.get("prompt") or ""
        if not prompt:
            return {"ok": False, "kind": "llm", "err": "nema prompt"}
        to = max(10, min(int(run.get("timeout") or 60), 60))    # HANDS_FIX_V1 cap
        msgs = [{"role": "system",
                 "content": run.get("system") or "Ti si GAMA radnik. Odgovori kratko i tacno, na bosanskom (ijekavica)."},
                {"role": "user", "content": prompt}]
        force_cloud = kind == "cloud"
        try:
            if not force_cloud and getattr(H, "RES", None) is not None:
                pb = H.RES.pick_bulk()
                if pb and pb.get("base"):
                    r = H.bulk_ask(msgs, pb["base"], pb["model"], timeout=to)
                    content = (r.get("message") or {}).get("content") or ""
                    if r.get("ok") and content.strip():
                        return {"ok": True, "kind": "llm", "via": pb.get("name"), "out": content}
        except Exception:
            pass
        rr = H.llm_chat(msgs, model=run.get("model") or None, timeout=to)
        content = (rr.get("message") or {}).get("content") or ""
        ok = bool(rr.get("ok")) and bool(content.strip())
        return {"ok": ok, "kind": "llm", "via": rr.get("via"), "out": content,
                "err": "" if ok else (rr.get("err", "") or "prazan odgovor")}

    if kind in ("vast", "vast_pool"):
        prompt = run.get("prompt") or t.get("prompt") or ""
        to = max(10, min(int(run.get("timeout") or 30), 30))    # HANDS_FIX_V1: cap 30s
        return _vast_run(prompt, run.get("group") or t.get("group") or "auto",
                         to, run.get("node") or "vast")

    if kind in ("browser", "browser_ai", "web_ai"):
        prompt = run.get("prompt") or t.get("prompt") or ""
        to = max(15, min(int(run.get("timeout") or 40), 40))    # HANDS_FIX_V1: cap 40s
        return _browser_run(prompt, run.get("svc") or t.get("svc") or "gemini",
                            run.get("node") or "oracle", to)

    if kind in ("opencode_serve", "serve", "oc_serve"):
        prompt = run.get("prompt") or t.get("prompt") or ""
        to = max(15, min(int(run.get("timeout") or 120), 120))  # HANDS_FIX_V1 cap
        return _opencode_serve_run(prompt, run.get("url") or t.get("url") or "http://127.0.0.1:4096",
                                   run.get("model"), to)

    return {"ok": False, "err": "nepoznata ruka: %s" % kind}


def run_tasks(tasks, max_workers=16, prefer=None):
    """Izvrsi listu zadataka PARALELNO.

    tasks: lista dict {"run": {"kind": "hc"|"shell"|"opencode"|"llm"|"vast"|"browser"|"opencode_serve",
                               "host":.., "cmd":.., "prompt":.., "group":.., "svc":.., "url":..}}.
    Vrati {"ok":True,"results":[...],"ms":..} (ok=False ako ijedan zadatak padne).
    """
    tasks = list(tasks or [])
    if not tasks:
        return {"ok": True, "results": [], "ms": 0, "count": 0, "ok_count": 0}
    t0 = time.time()
    # OVERLOAD_GUARD_V1 + LOCAL_CPU_ONLY_GUARD_V1 (B14/B15 2026-10-10):
    # guard smije capirati SAMO lokalne CPU ruke (shell/opencode) — one trose Contabo CPU.
    # Remote I/O ruke (hc/llm/cloud/browser/vast/opencode_serve) NE smiju se gusiti lokalnim load-om.
    _ov = None
    try:
        if RES is not None:
            _kinds = {str(((t or {}).get("run") or {}).get("kind", "")) for t in tasks}
            _local_cpu = bool(_kinds & {"shell", "opencode"})
            if _local_cpu:
                _capped, _ov = RES.cap_workers(int(max_workers or 10))
                if _capped < int(max_workers or 10):
                    max_workers = _capped
    except Exception:
        _ov = None
    results = [None] * len(tasks)
    mw = max(1, min(int(max_workers or 10), len(tasks)))
    with ThreadPoolExecutor(max_workers=mw) as ex:
        futs = {ex.submit(_run_one, t, prefer): i for i, t in enumerate(tasks)}
        for f in as_completed(futs):
            i = futs[f]
            try:
                r = f.result()
            except Exception as e:
                r = {"ok": False, "err": str(e)[:200]}
            if not isinstance(r, dict):
                r = {"ok": bool(r), "out": r}
            r.setdefault("i", i)
            results[i] = r
    okn = sum(1 for r in results if r and r.get("ok"))
    return {"ok": okn == len(tasks), "results": results, "ms": int((time.time() - t0) * 1000),
            "count": len(tasks), "ok_count": okn,
            "guard": (_ov.get("why") if (_ov and _ov.get("over")) else None)}


def fanout_hc(cmd, hosts=None, max_workers=0, timeout=60):
    """Istu HC komandu izvrsi na N cvorova PARALELNO.
    Ako hosts nije zadat -> SVI cvorovi flote (B15: default = svi, bez slice-a na 10).
    """
    H = _load_harness()
    if H is None:
        return {"ok": False, "err": "gama_harness nedostupan"}
    cmd = str(cmd or "")
    if not cmd:
        return {"ok": False, "err": "nema cmd"}
    if hosts:
        nodes = [str(x) for x in hosts if str(x).strip()]
    else:
        nodes = list(getattr(H, "NODES", []) or _fleet_nodes())
        if max_workers and int(max_workers) > 0:
            nodes = nodes[:int(max_workers)]
    if not nodes:
        return {"ok": False, "err": "nema cvorova"}
    tasks = [{"run": {"kind": "hc", "host": n, "cmd": cmd, "timeout": timeout}} for n in nodes]
    r = run_tasks(tasks, max_workers=(int(max_workers) if max_workers and int(max_workers) > 0 else len(nodes)))
    results = {}
    for i, n in enumerate(nodes):
        results[n] = r["results"][i] if i < len(r["results"]) else {"ok": False}
    fails = [n for n in nodes if not (results.get(n) or {}).get("ok")]
    return {"ok": len(fails) < len(nodes), "results": results, "fails": fails,
            "count": len(nodes), "ok_count": len(nodes) - len(fails), "ms": r.get("ms")}


# ALL_HANDS_V1: ruke koje primaju PROMPT (za fanout_all)
FANOUT_POOL = [
    ("vast", {"kind": "vast", "group": "auto"}),
    ("browser", {"kind": "browser", "svc": "gemini"}),
    ("opencode_serve", {"kind": "opencode_serve"}),
    ("opencode", {"kind": "opencode"}),
    ("llm_bulk", {"kind": "llm"}),
    ("llm_cloud", {"kind": "cloud"}),
]


def fanout_all(prompt, count=6, kinds=None, max_workers=16, timeout=60):
    """Isti PROMPT posalji na `count` razlicitih ruka PARALELNO (round-robin preko dostupnih).

    Vrati {"ok":..,"count":..,"ok_count":..,"ms":..,"answers":[{hand,ok,out,...}, ...]}.
    HANDS_FIX_V1: kratak default timeout (60s) da fanout ne visi minutima.
    """
    prompt = str(prompt or "")
    if not prompt:
        return {"ok": False, "err": "nema prompt"}
    pool = [(n, dict(c)) for n, c in FANOUT_POOL]
    if kinds:
        allow = {str(k).lower() for k in kinds}
        pool = [(n, c) for n, c in pool if c.get("kind", "").lower() in allow or n in allow]
    if not pool:
        return {"ok": False, "err": "nema ruka za fanout"}
    n = max(1, int(count or len(pool)))
    tasks, labels = [], []
    for i in range(n):
        name, cfg = pool[i % len(pool)]
        run = dict(cfg)
        run["prompt"] = prompt
        run["timeout"] = timeout
        tasks.append({"run": run})
        labels.append(name)
    r = run_tasks(tasks, max_workers=min(max(1, int(max_workers or 16)), n))
    answers = []
    for i, res in enumerate(r.get("results") or []):
        if isinstance(res, dict):
            res["hand"] = labels[i] if i < len(labels) else ""
        answers.append(res)
    return {"ok": r.get("ok_count", 0) > 0, "count": r.get("count", n), "ok_count": r.get("ok_count", 0),
            "ms": r.get("ms"), "answers": answers}


if __name__ == "__main__":
    h = hands()
    print(json.dumps(h, ensure_ascii=False, indent=2))
    kinds = {}
    for x in h:
        kinds[x.get("kind")] = kinds.get(x.get("kind"), 0) + 1
    print("MARKER=HANDS_FIX_V1")
    print("COUNT=%d  kinds=%s" % (len(h), json.dumps(kinds, ensure_ascii=False)))
    # koliko je ruka STVARNO zivo (vast radnici: session+proces+pos, bez stale)
    H = _load_harness()
    if H is not None:
        alive = _as_text(H.fleet_shell("vast",
            "z=0; for d in /tmp/gama_max/mx_* /tmp/gama_max/pi_*; do "
            "b=$(basename \"$d\"); tmux has-session -t \"=$b\" 2>/dev/null || continue; "
            "pgrep -f \"worker.sh $b \" >/dev/null 2>&1 || continue; [ -f \"$d/pos\" ] || continue; "
            "n=$(cat \"$d/pos\" 2>/dev/null); n=$(echo \"${n:-}\"|tr -dc '0-9'); n=${n:-0}; "
            "l=$(wc -l < \"$d/inbox\" 2>/dev/null); l=$(echo \"${l:-}\"|tr -dc '0-9'); l=${l:-0}; "
            "[ \"$n\" -gt \"$l\" ] && continue; z=$((z+1)); done; echo ZIVO=$z",
            timeout=15).get("out"))
        print("VAST_ZIVO=%s" % (alive.strip().splitlines()[-1] if alive.strip() else "nepoznato"))

