#!/usr/bin/env python3
# GAMA_WATCHDOG_V1 (2026-10-15): nadzor motora/servisa flote -> alarm na WhatsApp (bot) vlasniku.
# Pokrece ga systemd timer gama-watchdog.timer (svakih 5 min). Salje SAMO kad se stanje promijeni
# ili ako je problem i dalje prisutan posle QUIET_REPEAT sekundi. Vraca "recovery" kad se sve oporavi.
import os, subprocess, json, time, hashlib, urllib.request, ssl, re as _re

STATE = "/opt/gama-harness/watchdog_state.json"
OWNER = os.environ.get("GAMA_WATCH_OWNER", "38763277572")
WAHA_URL = os.environ.get("GAMA_WAHA_URL", "http://127.0.0.1:3000").rstrip("/")
WAHA_KEY = os.environ.get("GAMA_WAHA_KEY", "")
SESSION = os.environ.get("GAMA_WAHA_SESSION", "default")
QUIET_REPEAT = int(os.environ.get("GAMA_WATCH_REPEAT", "1800"))  # ponovi isti alarm posle 30 min
IGNORE_FAILED = {"mnt-server83.mount"}  # poznati benigni


def sh(cmd, t=12):
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=t)
        return ((p.stdout or "") + (p.stderr or "")).strip()
    except Exception as e:
        return "ERR:" + str(e)[:80]


def ssh(host, key, cmd, port=22, t=20):
    # salji skript preko stdin (bash -s) -> nema lokalne ekspanzije $ / $() / navodnika
    try:
        p = subprocess.run(["ssh", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=6",
                            "-o", "BatchMode=yes", "-i", key, "-p", str(port), host, "bash -s"],
                           input=cmd, capture_output=True, text=True, timeout=t)
        return ((p.stdout or "") + (p.stderr or "")).strip()
    except Exception as e:
        return "ERR:" + str(e)[:80]


def http(url, t=6):
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=t,
                                    context=ssl._create_unverified_context()) as r:
            return r.status
    except Exception as e:
        return str(e)[:70]


def wa_send(text):
    # GLOBAL MUTE (2026-10-19): sva automatska obavjestenja iskljucena dok postoji MUTE_ALERTS
    if os.path.exists("/opt/gama-harness/MUTE_ALERTS") or os.environ.get("GAMA_NOTIFY","")=="0":
        return "muted"
    try:
        body = json.dumps({"session": SESSION, "chatId": OWNER + "@c.us", "text": text}).encode()
        req = urllib.request.Request(WAHA_URL + "/api/sendText", data=body,
                                     headers={"Content-Type": "application/json", "X-Api-Key": WAHA_KEY})
        with urllib.request.urlopen(req, timeout=30, context=ssl._create_unverified_context()) as r:
            return r.status
    except Exception as e:
        return "ERR:" + str(e)[:80]


HEAL_STATE = "/opt/gama-harness/_heal_state.json"
RESTART_F = "/opt/gama-harness/_restart_counter.json"
HEAL_COOLDOWN = int(os.environ.get("GAMA_WATCH_HEAL", "600"))


def heal():
    """SELF-HEAL: restartuj kritične servise koji su pali (cooldown da ne loopuje)."""
    try:
        st = json.load(open(HEAL_STATE))
    except Exception:
        st = {}
    healed = st.get("healed") or {}
    now = time.time()
    acts = []

    def allowed(k):
        return now - float(healed.get(k, 0)) > HEAL_COOLDOWN

    for u in ("gama-harness", "gama-hc", "gama-gateway"):
        if sh("systemctl is-active %s" % u, 6).strip() != "active" and allowed("L:" + u):
            sh("systemctl restart %s" % u, 25)
            healed["L:" + u] = now
            acts.append("restart " + u)
    for svc in ("gama-opencode", "gama-browser-farm", "gama-stt-vast"):
        a = ssh(os.environ.get("GAMA_WATCHDOG_VAST_HOST", ""), os.environ.get("GAMA_WATCHDOG_VAST_KEY", ""),
                "supervisorctl status %s 2>/dev/null" % svc, 16394, 12)
        if not _re.search(r'\b(RUNNING|STARTING)\b', a) and allowed("V:" + svc):
            ssh(os.environ.get("GAMA_WATCHDOG_VAST_HOST", ""), os.environ.get("GAMA_WATCHDOG_VAST_KEY", ""), "supervisorctl restart %s" % svc, 16394, 25)
            healed["V:" + svc] = now
            acts.append("vast " + svc)
    for svc in ("waha-bridge", "gama-motor", "gama-hc", "gama-fleet-most"):
        a = ssh(os.environ.get("GAMA_WATCHDOG_ORACLE_HOST", ""), os.environ.get("GAMA_WATCHDOG_REMOTE_KEY", ""), "systemctl is-active %s" % svc, 22, 12)
        if not _re.search(r'\bactive\b', a) and allowed("O:" + svc):
            ssh(os.environ.get("GAMA_WATCHDOG_ORACLE_HOST", ""), os.environ.get("GAMA_WATCHDOG_REMOTE_KEY", ""), "sudo -n systemctl restart %s" % svc, 22, 25)
            healed["O:" + svc] = now
            acts.append("oracle " + svc)
    json.dump({"healed": healed}, open(HEAL_STATE, "w"))
    return acts


def problems():
    P = []
    # 1) Contabo (vozac): failed systemd uniti
    f = sh("systemctl --failed --no-legend --plain 2>/dev/null | awk '{print $1}'", 8)
    f = [x for x in f.split("\n") if x and x not in IGNORE_FAILED]
    if f:
        P.append("Contabo failed: " + ", ".join(f[:6]))
    # 2) restart-loop (DELTA: flag samo ako restarti RASTU od zadnje provjere -> pravi loop, ne kumulativno)
    _cur = {}
    for _ln in sh("for u in $(systemctl list-units 'gama-*' --no-legend --plain 2>/dev/null | awk '{print $1}'); "
                  "do n=$(systemctl show $u -p NRestarts --value 2>/dev/null); echo \"$u=$n\"; done", 16).split("\n"):
        if "=" in _ln:
            _k, _v = _ln.rsplit("=", 1)
            try:
                _cur[_k.strip()] = int(_v.strip() or 0)
            except Exception:
                pass
    try:
        _prev = json.load(open(RESTART_F)).get("n") or {}
    except Exception:
        _prev = {}
    _loop = ["%s(+%d)" % (u, n - _prev.get(u, n)) for u, n in _cur.items() if n - _prev.get(u, n) > 3]
    if _loop:
        P.append("Restart-loop (rast): " + ", ".join(_loop[:6]))
    try:
        json.dump({"n": _cur}, open(RESTART_F, "w"))
    except Exception:
        pass
    # 3) lokalni motor/harness/gateway
    for name, u in [("harness", "http://127.0.0.1:7125/health"), ("gateway", "http://127.0.0.1:8920/health")]:
        s = http(u)
        if s != 200:
            P.append("%s -> %s" % (name, s))
    # 4) Vast: threads + vLLM + ollama + opencode
    v = ssh(os.environ.get("GAMA_WATCHDOG_VAST_HOST", ""), os.environ.get("GAMA_WATCHDOG_VAST_KEY", ""),
            "t=$(ps -eLf|wc -l); m=$(cat /sys/fs/cgroup/pids.max); echo T=$t/$m; "
            "V=$(curl -s -m6 http://127.0.0.1:8100/v1/models 2>/dev/null | grep -q object && echo 200 || echo 000); echo V=$V; "
            "O=$(curl -s -m6 http://127.0.0.1:11434/api/tags 2>/dev/null | grep -q models && echo 200 || echo 000); echo O=$O; "
            "echo OC=$(supervisorctl status gama-opencode 2>/dev/null|awk '{print $2}')", 16394)
    if v.startswith("ERR") or not v:
        P.append("Vast nedostupan (ssh)")
    else:
        d = dict(x.split("=", 1) for x in v.split("\n") if "=" in x)
        if "T" in d:
            try:
                t, m = d["T"].split("/"); t = int(t); m = int(m)
                if t > m - 200:
                    P.append("Vast threads %d/%d (blizu limita)" % (t, m))
            except Exception:
                pass
        if d.get("V") != "200":
            P.append("Vast vLLM -> " + str(d.get("V")))
        if d.get("O") != "200":
            P.append("Vast ollama -> " + str(d.get("O")))
        if d.get("OC") and d["OC"] not in ("RUNNING", "STARTING"):
            P.append("Vast gama-opencode " + d["OC"])
    # 5) Oracle: failed + kljucni servisi + motor
    o = ssh(os.environ.get("GAMA_WATCHDOG_ORACLE_HOST", ""), os.environ.get("GAMA_WATCHDOG_REMOTE_KEY", ""),
            "systemctl --failed --no-legend --plain 2>/dev/null|awk '{print $1}'; "
            "for s in waha-bridge gama-motor gama-hc gama-fleet-most; do printf '%s=%s ' $s $(systemctl is-active $s); done", 22)
    if o.startswith("ERR") or not o:
        P.append("Oracle nedostupan (ssh)")
    else:
        lines = o.split("\n")
        bad = [x for x in lines if x and "=" not in x and x not in IGNORE_FAILED]
        if bad:
            P.append("Oracle failed: " + ", ".join(bad[:5]))
        kv = dict((x.split("=", 1)[0], x.split("=", 1)[1]) for x in " ".join(lines).split()
                  if "=" in x and x.split("=", 1)[0])
        for k, vv in kv.items():
            if vv != "active":
                P.append("Oracle %s=%s" % (k, vv))
    return P


def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return {}


def save_state(s):
    try:
        json.dump(s, open(STATE, "w"))
    except Exception:
        pass


def main():
    healed = heal()
    if healed:
        wa_send("\U0001F527 GAMA SELF-HEAL: " + ", ".join(healed) + " (" + time.strftime("%d.%m %H:%M") + ")")
    P = problems()
    st = load_state()
    now = int(time.time())
    key = hashlib.md5("|".join(P).encode()).hexdigest()
    prev = st.get("key", "")
    last = int(st.get("ts", 0))

    if P:
        changed = (key != prev)
        stale = (now - last > QUIET_REPEAT)
        if changed or stale:
            msg = ("\U0001F6A8 GAMA NADZOR\n" + "\n".join("\u2022 " + x for x in P[:12])
                   + "\n\n(" + time.strftime("%d.%m %H:%M") + ")")
            rc = wa_send(msg)
            st = {"key": key, "ts": now, "last": P, "sent": rc}
        else:
            st["ts"] = last  # nista (vec poslano)
    else:
        if prev:  # bio problem, sad OK -> recovery
            wa_send("\u2705 GAMA NADZOR: sve OK ponovo (" + time.strftime("%d.%m %H:%M") + ")")
        st = {"key": "", "ts": now, "last": [], "sent": None}
    save_state(st)
    print(("ALARMI: " + " | ".join(P)) if P else "OK")


if __name__ == "__main__":
    main()
