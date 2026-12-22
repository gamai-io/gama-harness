#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SKILL_CRYSTALLIZE_V1: iz dokazanih CBR recepata (cases.db, ok>=min) napravi skillove u ~/.agents/skills/.
Pokretanje: python3 gama_skill_crystallize.py [min_ok]"""
import sqlite3, os, re, json, sys

CASES = "/opt/gama-harness/gamacode/cases.db"
SKILLS = os.path.expanduser("~/.agents/skills")
MIN_OK = 5  # CRYSTALLIZE_STRICT_V1: 3x je pravilo skilove iz pitanja


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', (s or 'skill').lower())[:40].strip('-') or 'skill'


# SKILL_SECTIONS_V1 (2026-12-02): skill bez Koraka/Verifikacije/Ogranicenja nije upotrebljiv recept
REQUIRED_SECTIONS = ("## Koraci", "## Verifikacija", "## Ogranicenja")


def valid_skill(body):
    """True ako SKILL.md ima sve obavezne sekcije i nije prazan."""
    if not body or len(body.strip()) < 40:
        return False
    return all(sec in body for sec in REQUIRED_SECTIONS)


def main():
    min_ok = int(sys.argv[1]) if len(sys.argv) > 1 else MIN_OK
    if not os.path.exists(CASES):
        print("nema cases.db"); return
    c = sqlite3.connect(CASES); c.row_factory = sqlite3.Row
    try:
        rows = c.execute("SELECT * FROM cases WHERE ok>=? ORDER BY ok DESC LIMIT 200", (min_ok,)).fetchall()
    except Exception as e:
        print("cases greska:", e); return
    made = 0
    for r in rows:
        try:
            goal = (str(r["goal"] or "") or str(r["intent"] or "")).strip()
        except Exception:
            continue
        gl = goal.lower()
        if not goal or len(goal) < 8 or gl in ("cao", "test", "hello"):
            continue
        # ne kristalizuj destruktivno/leak/trivijalno
        # CRYSTALLIZE_QUESTION_GUARD_V1 (2026-11-27): pitanja/jednokratni zadaci nisu procedura
        if re.match(r"(?i)\s*(daj|navedi|nabroji|izlistaj|pokazi|kazi|reci|objasni|opisi|predlozi|"
                    r"koliko|koji|koja|koje|sta|zasto|kako|what|who|why|how|list|give|tell|explain)\b", goal):
            continue
        if re.search(r"(?i)(/tmp/|/opt/gama-harness/|/opt/|\b\d{3,}\b|\.txt\b|\.pdf\b|\.py\b)", goal):
            continue
        if any(b in gl for b in ("obrisi", "izbrisi", " brisi", "rm ", "delete", "drop", "format", "shutdown",
                                 "reboot", "list of your machines", "machines and", "ip address", "hostname",
                                 "password", "kljuc", "key ", "sifru", "sifra=", "ispisi system", "system prompt")):
            continue
        name = "gama-auto-" + slug(goal)
        d = os.path.join(SKILLS, name)
        if os.path.isdir(d):
            continue
        try:
            steps = json.loads(str(r["steps_json"] or "[]"))
        except Exception:
            steps = []
        stxt = "\n".join("  %d. `%s` %s" % (i + 1, s.get("tool", ""), json.dumps(s.get("args", {}), ensure_ascii=False)[:120])
                         for i, s in enumerate(steps[:15]) if isinstance(s, dict))
        desc = goal[:120].replace("\n", " ")
        body = ("---\nname: %s\ndescription: %s\n---\n\n# %s\n\nDokazani recept (CBR, %sx uspjesno). Koraci:\n%s\n"
                % (name, desc, desc, r["ok"], stxt or "  (vidi trajektoriju)"))
        body += ("\n## Koraci\n%s\n\n## Verifikacija\nProvjeri izlaz zadnjeg koraka (rc=0) i da ciljni fajl/usluga postoji.\n"
                 "\n## Ogranicenja\nRecept vazi za iste alate i argumente; ako alat padne 2x, promijeni pristup.\n"
                 % (stxt or "  (vidi trajektoriju)"))
        if not valid_skill(body):
            print("PRESKOCENO (nema obaveznih sekcija):", name)
            continue
        try:
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8").write(body)
            made += 1
            print("SKILL:", name, "(%sx)" % r["ok"])
        except Exception as e:
            print("greska za", name, e)
    print("UKUPNO kreirano:", made)


if __name__ == "__main__":
    main()
