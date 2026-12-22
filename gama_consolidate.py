#!/usr/bin/env python3
# GAMA_CONSOLIDATE_V1 (2026-10-15): nocna konsolidacija lekcija -> trajni faktovi.
# Cita ~/.agents/memory/transakcije/*.md (zadnjih N dana), izvlaci "trajne" lekcije
# (sadrze broj + dovoljno detalja), APPEND-ONLY u gama/consolidated-YYYY-MM.md, dedup po hash-u.
# NIKAD ne brise; ne prepisuje kurirane teme. Idempotentno (state fajl).
import os, re, glob, time, json, hashlib

MEM = os.environ.get("GAMA_MEM_DIR", "/opt/gama-harness/.agents/memory")
TR = os.path.join(MEM, "transakcije")
GAMA = os.path.join(MEM, "gama")
STATE = os.environ.get("GAMA_CONSOLIDATE_STATE", "/opt/gama-harness/_consolidate_state.json")
DAYS = int(os.environ.get("GAMA_CONSOLIDATE_DAYS", "4"))
MAX_SEEN = 8000
MARK = re.compile(r'^\s*-\s*\[(\d{4}-\d{2}-\d{2})\]\s*\[([^\]]+)\]:\s*(.+)$')


def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return {"seen": []}


def main():
    st = load_state()
    seen = set(st.get("seen") or [])
    now = time.time()
    lessons = []
    for f in glob.glob(os.path.join(TR, "*.md")):
        try:
            d = os.path.basename(f)[:-3]
            ts = time.mktime(time.strptime(d, "%Y-%m-%d"))
            if now - ts > DAYS * 86400:
                continue
            for ln in open(f, encoding="utf-8", errors="replace"):
                m = MARK.match(ln)
                if m:
                    lessons.append((m.group(1), m.group(2), m.group(3).strip()))
        except Exception:
            pass
    durable, batch = [], set()
    for d, ag, txt in lessons:
        h = hashlib.md5(txt.encode()).hexdigest()
        if h in seen or h in batch:
            continue
        # "trajno": ima broj I dovoljno detalja (>= 60 znakova)
        if re.search(r'\d', txt) and len(txt) >= 60:
            durable.append((d, ag, txt, h))
            batch.add(h)
    if not durable:
        print("KONSOLIDACIJA: nema novih trajnih lekcija")
        return
    os.makedirs(GAMA, exist_ok=True)
    ymd = time.strftime("%Y-%m")
    out = os.path.join(GAMA, "consolidated-%s.md" % ymd)
    newFile = not os.path.exists(out) or os.path.getsize(out) == 0
    with open(out, "a", encoding="utf-8") as fh:
        if newFile:
            fh.write("# Konsolidovane lekcije (auto) \u2014 %s\n\n" % ymd)
        for d, ag, txt, h in durable:
            fh.write("- [%s] [%s]: %s\n" % (d, ag, txt))
            seen.add(h)
    st["seen"] = list(seen)[-MAX_SEEN:]
    json.dump(st, open(STATE, "w"))
    print("KONSOLIDACIJA: %d novih lekcija -> %s" % (len(durable), out))


if __name__ == "__main__":
    main()
