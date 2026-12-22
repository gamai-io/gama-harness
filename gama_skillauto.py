# -*- coding: utf-8 -*-
"""gama_skillauto.py — VOYAGER AUTO-SKILL (F5, 2026-10-10).

Uspjesna viskorkoracna trajektorija -> izvrsni SKILL.md u ~/.agents/skills (Voyager stil).
Ako skill s istim imenom postoji, pojaca ga (bump broj uspjeha). Bez zavisnosti.

CLI: python3 gama_skillauto.py '<goal>' '<steps_json>'
"""
import os
import re
import json
import time

SKILLS = os.environ.get("GAMA_SKILLS_DIR", os.path.expanduser("~/.agents/skills"))
MIN_STEPS = int(os.environ.get("GAMA_SKILLAUTO_MIN_STEPS", "3"))
_BAD = ("obrisi", "izbrisi", "rm ", "delete", "drop", "format", "shutdown", "reboot",
        "password", "sifra", "kljuc", "token", "key=")


def slug(s):
    return (re.sub(r"[^a-z0-9]+", "-", str(s or "skill").lower())[:40].strip("-") or "skill")


def _fold(t):
    return (str(t or "").lower().replace("č", "c").replace("ć", "c").replace("š", "s")
            .replace("ž", "z").replace("đ", "d"))


# SKILL_REUSABLE_ONLY_V1 (2026-11-27): skill smije nastati samo iz PONOVLJIVE procedure.
# Pitanja i jednokratni zadaci ("navedi tri razloga", "rezervoar od 770 L", "/tmp/x.txt")
# su pravili 264 auto-skilla koji su zagadjivali preporuke -> odbijaju se.
_ONE_OFF = re.compile(r"(?i)^\s*(daj|navedi|nabroji|izlistaj|pokazi|kazi|reci|objasni|opisi|predlozi|"
                      r"koliko|koji|koja|koje|sta|zasto|kako|what|who|why|how|list|give|tell|explain)\b")
_ONE_OFF_HINT = re.compile(r"(?i)(/tmp/|/opt/gama-harness/|/opt/|\b\d{3,}\b|\.txt\b|\.pdf\b|\.py\b|"
                           r"\b(rezervoar|pumpe|litara|navesti|razloga|prednosti)\b)")


def save(goal, steps, ok=True, min_steps=None):
    """Napravi/pojaca skill iz trajektorije. Vrati ime ili None."""
    goal = str(goal or "").strip()
    if not goal or len(goal) < 8:
        return None
    gl = _fold(goal)
    if any(b in gl for b in _BAD):
        return None
    if _ONE_OFF.search(goal) or _ONE_OFF_HINT.search(goal):
        return None  # jednokratno pitanje/zadatak, nije procedura
    steps = [s for s in (steps or []) if isinstance(s, dict)]
    if len(steps) < int(min_steps or MIN_STEPS):
        return None
    _tools = []
    for _s in steps:
        _n = str(_s.get("tool") or _s.get("name") or "")
        if _n and _n not in _tools:
            _tools.append(_n)
    if len(_tools) < 2:
        return None  # jedan alat = nema procedura za vise koraka
    # ime nosi SADRZAJ procedure (alati), a ne cijelu recenicu korisnika
    name = "gama-auto-" + slug("-".join(_tools[:3]) + "-" + str(len(steps)))
    d = os.path.join(SKILLS, name)
    meta_f = os.path.join(d, "_meta.json")
    hits = 1
    try:
        if os.path.isfile(meta_f):
            hits = int((json.load(open(meta_f, encoding="utf-8")) or {}).get("hits", 1)) + 1
    except Exception:
        hits = 1
    used = []
    for s in steps[:15]:
        tn = str(s.get("tool") or s.get("name") or "")
        if tn and tn not in used:
            used.append(tn)
    stxt = "\n".join("  %d. `%s` %s" % (i + 1, s.get("tool", ""),
                                        json.dumps(s.get("args", {}), ensure_ascii=False)[:120])
                     for i, s in enumerate(steps[:15]))
    desc = goal[:120].replace("\n", " ")
    body = ("---\nname: %s\ndescription: %s\n---\n\n# %s\n\n"
            "Voyager auto-skill (%d× uspjesno, %s). Koraci:\n%s\n"
            % (name, desc, desc, hits, time.strftime("%Y-%m-%d"), stxt or "  (vidi trajektoriju)"))
    try:
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8").write(body)
        open(meta_f, "w", encoding="utf-8").write(json.dumps(
            {"goal": goal, "hits": hits, "tools": used, "updated": time.time()}, ensure_ascii=False))
        return name
    except Exception:
        return None


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 3:
        try:
            st = json.loads(sys.argv[2])
        except Exception:
            st = []
        print(save(sys.argv[1], st) or "skip")
