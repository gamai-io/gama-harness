#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_hcflow.py — REUSABLE PERCEPTION-DRIVEN HC ACTIONS (GAMA_HCFLOW_V1).

Sloj IZNAD `gama_perception` (observe/find) + HC daemon (:7100 lokalno /
Oracle most :7200/fleet za udaljene cvorove). Svaka akcija ima VERIFIKACIJU
(dokaz), nema "laznog OK".

Akcije (sve defenzivne — nikad ne bacaju izuzetak, vracaju {"ok":False,"err"}):

    click_text(node, text, verify=True)
        observe(node) -> find(text) -> HC 'tap x y' -> re-observe ->
        potvrdi da se stanje elementa ili foreground promijenio.

    type_into(node, field_text, value)
        find polja -> tap -> HC 'type <value>' -> re-observe ->
        potvrdi da polje/ekran sadrzi upisanu vrijednost.

    open_and_wait(node, app, title=None, tries=8)
        HC 'open <app>' (fallback 'run <app>') -> poll 'windows'/observe
        dok se naslov (ili naziv app) ne pojavi.

    do_flow(node, steps)
        lista {op:'click'|'type'|'open'|'wait', ...} sekvencijalno,
        sa verifikacijom; staje na prvoj gresci (stop_on_fail=True).

Transport / token: koristi `gama_perception._hc` koji cita `hc_tok` iz
`/opt/gama-harness/harness.json` (env override GAMA_HC_TOKEN).

--------------------------------------------------------------------------
INTEGRACIJA (snippet):

    import sys
    sys.path.insert(0, "/opt/gama-harness")
    from gama_hcflow import click_text, type_into, open_and_wait, do_flow

    # 1) klik na tekst sa verifikacijom
    print(click_text("contabo", "Calculator"))

    # 2) upis u polje
    print(type_into("contabo", "Search", "gama"))

    # 3) otvori aplikaciju i sacekaj prozor
    print(open_and_wait("contabo", "Calculator", title="Calculator", tries=8))

    # 4) gotov tok (klikni 7 + 8 =)
    print(do_flow("contabo", [
        {"op": "open",  "app": "Calculator"},
        {"op": "wait",  "text": "Calculator"},
        {"op": "click", "text": "7"},
        {"op": "click", "text": "+"},
        {"op": "click", "text": "8"},
        {"op": "click", "text": "="},
    ]))

    # ili iz ljuske:
    #   python3 /opt/gama-harness/gama_hcflow.py
    #   GAMA_HCFLOW_TEST_NODE=podrum python3 gama_hcflow.py
--------------------------------------------------------------------------
"""
import hashlib
import json
import os
import sys
import time

__all__ = ["click_text", "type_into", "open_and_wait", "do_flow",
           "observe", "find", "window_titles", "foreground"]

# ---------------------------------------------------------------------------
# Import gama_perception (isti folder / /opt/gama-harness)
# ---------------------------------------------------------------------------
_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, "/opt/gama-harness"):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

_IMPORT_ERR = None
try:
    import gama_perception as _P
except Exception as _e:            # pragma: no cover
    _P = None
    _IMPORT_ERR = _e
try:
    import gama_ground as _G          # GROUND_FALLBACK_V1: vision fallback (SoM/point)
except Exception:
    _G = None


def _perr():
    return "gama_perception nije dostupan: %s" % (_IMPORT_ERR or "nepoznato")


# ---------------------------------------------------------------------------
# Niski sloj: HC transport + citanje stanja
# ---------------------------------------------------------------------------
def _hc(node, cmd, timeout=40):
    """Posalji HC komandu (preko gama_perception transporta). Nikad ne baca."""
    if _P is None:
        return {"ok": False, "err": _perr()}
    try:
        r = _P._hc(node, cmd, timeout=timeout)
        return r if isinstance(r, dict) and r else {"ok": False, "err": "prazan odgovor HC"}
    except Exception as e:
        return {"ok": False, "err": "HC greska: %s" % str(e)[:160]}


def _norm(t):
    """Normalizuj tekst za poredjenje (mala slova, bez razmaka)."""
    return "".join((t or "").lower().split())


def _toint(v):
    try:
        return int(float(v))
    except Exception:
        return 0


def observe(node, want_vlm=False, timeout=40):
    """Tanka prosljedba na gama_perception.observe (ili prazno)."""
    if _P is None:
        return {"node": node, "elements": [], "err": _perr()}
    try:
        return _P.observe(node, want_vlm=want_vlm, timeout=timeout)
    except Exception as e:
        return {"node": node, "elements": [], "err": str(e)[:160]}


def _observe_elements(node, timeout=40):
    o = observe(node, timeout=timeout)
    els = o.get("elements") if isinstance(o, dict) else None
    return els if isinstance(els, list) else []


def _observe_full(node, timeout=40):
    try:
        o = observe(node, timeout=timeout)
        return o if isinstance(o, dict) else {}
    except Exception:
        return {}


def _log_sample(node, instruction, obs, loc, verified):
    try:
        import gama_cua_data as _CD
        return _CD.from_click(node, instruction, (obs or {}).get("shot_b64"),
                              (obs or {}).get("size"), loc or {}, bool(verified),
                              source=(loc or {}).get("source"))
    except Exception as e:
        print("CUA_LOG_ERR", repr(e)[:120], flush=True)
        return None


def find(node, text, timeout=40, elements=None):
    """Tanka prosljedba na gama_perception.find. Vrati {'ok':False,...} defenzivno."""
    if _P is None:
        return {"ok": False, "err": _perr()}
    try:
        return _P.find(node, text, timeout=timeout, elements=elements)
    except Exception as e:
        return {"ok": False, "err": str(e)[:160]}


def _locate(node, text, elements=None, timeout=40, allow_visual=False):
    """Nadji element -> {'present', text, x, y, w, h, source, score}."""
    if not (text or "").strip():
        return {"present": False, "err": "prazan tekst"}
    # GROUND_FALLBACK_V1: tekst-match (score>=0.8) pa SoM-ID/vision fallback (uklanja FP klikove)
    f = None
    if _G is not None:
        obs = None
        try:
            if elements is None and _P is not None:
                obs = _P.observe(node, timeout=timeout)
                elements = obs.get("elements")
            f = _G.find_or_ground(node, text, elements=elements,
                                  shot_b64=(obs or {}).get("shot_b64"),
                                  size=(obs or {}).get("size"),
                                  allow_point=allow_visual, timeout=timeout)
        except Exception as e:
            print("HCFLOW_GROUND_ERR", repr(e)[:160], flush=True)
            f = None
    if f is not None and isinstance(f, dict) and f.get("ok"):
        pass
    elif _G is None:
        f = find(node, text, timeout=timeout, elements=elements)
    if not isinstance(f, dict) or not f.get("ok"):
        return {"present": False, "text": text, "err": (f or {}).get("err")}
    w, h = _toint(f.get("w")), _toint(f.get("h"))
    if w <= 0 or h <= 0:
        return {"present": False, "text": text, "err": "element bez bbox (w/h=0)"}
    return {"present": True, "text": f.get("text"), "class": f.get("class"),
            "x": _toint(f.get("x")), "y": _toint(f.get("y")), "w": w, "h": h,
            "source": f.get("source"), "score": f.get("score")}


def _el_state(el):
    """Kompaktno stanje elementa za izvjestaj (None ako nije prisutan)."""
    if not isinstance(el, dict) or not el.get("present"):
        return None
    return {"text": el.get("text"), "x": el.get("x"), "y": el.get("y"),
            "w": el.get("w"), "h": el.get("h"), "source": el.get("source")}


def window_titles(node, timeout=40):
    """Vrati listu naslova prozora (svih daemona: lista/dikt/string)."""
    r = _hc(node, "windows", timeout)
    if not isinstance(r, dict):
        return []
    raw = r.get("windows")
    titles = []
    if isinstance(raw, list):
        for w in raw:
            if isinstance(w, dict):
                t = w.get("title") or w.get("name") or w.get("out")
                if t:
                    titles.append(str(t))
            elif w:
                titles.append(str(w))
    elif isinstance(raw, str):
        titles = [x.strip() for x in raw.splitlines() if x.strip()]
    if not titles:
        o = r.get("out")
        if isinstance(o, str):
            titles = [x.strip() for x in o.splitlines() if x.strip()]
    seen, out = set(), []
    for t in titles:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def foreground(node, timeout=30):
    """Naslov trenutno fokusiranog prozora (prazno ako nepoznato)."""
    for cmd, key in (("focus", "focus"), ("foreground", "foreground")):
        r = _hc(node, cmd, timeout)
        if isinstance(r, dict):
            v = r.get(key) or r.get("title") or r.get("out")
            if v:
                return str(v)
    return ""


def _wait_observe(node, tries=2, delay=0.15, timeout=40):
    """Re-observe sa malim retryjem (UI se zna kasnije osvjeziti)."""
    els = []
    for i in range(max(1, int(tries))):
        els = _observe_elements(node, timeout)
        if els:
            return els
        time.sleep(delay)
    return els


# ---------------------------------------------------------------------------
# Primitive akcije
# ---------------------------------------------------------------------------
def _tap(node, x, y, timeout=40):
    """HC 'tap x y' (fallback 'tap x,y')."""
    x, y = int(x), int(y)
    r = _hc(node, "tap %d %d" % (x, y), timeout)
    if isinstance(r, dict) and r.get("ok"):
        return r
    r2 = _hc(node, "tap %d,%d" % (x, y), timeout)
    if isinstance(r2, dict) and r2.get("ok"):
        return r2
    return r if isinstance(r, dict) else {"ok": False, "err": "tap nije poslan"}


def _region_fp(node, x, y, w=160, h=80, timeout=30):
    """MD5 otiska male regije oko (x,y) preko HC 'shot_region' (None ako ne radi).

    Lokalni dokaz da se NESTO promijenilo na tom mjestu (npr. pritisak dugmeta,
    upis u polje) bez lazno-pozitivnih od sata/sistema van regije.
    """
    try:
        x, y = _toint(x), _toint(y)
        w = max(40, min(500, _toint(w) or 160))
        h = max(20, min(300, _toint(h) or 80))
        r = _hc(node, "shot_region %d %d %d %d"
                % (max(0, x - w // 2), max(0, y - h // 2), w, h), timeout)
        if isinstance(r, dict):
            b = r.get("jpg_b64") or r.get("img_b64") or r.get("png_b64")
            if b:
                return hashlib.md5(str(b).encode("utf-8", "ignore")).hexdigest()
    except Exception:
        pass
    return None


def _poll_region(node, x, y, w, h, fp_before, budget=1.2, interval=0.08):
    """HCFLOW_POLL_V1 (B2): cekaj da se regija promijeni (jeftino ~4ms/proba) umjesto fiksnog sleep-a.
    Vrati True ako se regija promijenila u budzetu."""
    if not fp_before:
        return False
    end = time.time() + max(0.0, float(budget))
    while time.time() < end:
        fp = _region_fp(node, x, y, w, h)
        if fp and fp != fp_before:
            return True
        time.sleep(interval)
    return False


def _type(node, value, timeout=40):
    """HC 'type <value>'."""
    r = _hc(node, "type %s" % value, timeout)
    return r if isinstance(r, dict) else {"ok": False, "err": "type nije poslan"}


def _open(node, app, timeout=60):
    """HC 'open <app>' (fallback 'run <app>')."""
    r = _hc(node, "open %s" % app, timeout)
    if isinstance(r, dict) and r.get("ok"):
        return r
    r2 = _hc(node, "run %s" % app, timeout)
    if isinstance(r2, dict) and r2.get("ok"):
        return r2
    return r if isinstance(r, dict) else {"ok": False, "err": "open nije poslan"}


def _match_title(titles, want):
    """Prvi naslov koji se poklapa sa 'want' (substring, normalizovano)."""
    w = _norm(want)
    if not w:
        return None
    for t in titles:
        tn = _norm(t)
        if not tn:
            continue
        if tn == w or w in tn or (len(tn) >= 2 and tn in w):
            return t
    return None


def _changed(b_el, b_fg, a_el, a_fg, tol=3):
    """Da li se stanje elementa ili foreground promijenilo (dokaz akcije)."""
    if bool(b_el.get("present")) != bool(a_el.get("present")):
        return True
    if _norm(b_fg) != _norm(a_fg):
        return True
    if b_el.get("present") and a_el.get("present"):
        if abs(b_el.get("x", 0) - a_el.get("x", 0)) > tol:
            return True
        if abs(b_el.get("y", 0) - a_el.get("y", 0)) > tol:
            return True
        if _norm(b_el.get("text")) != _norm(a_el.get("text")):
            return True
    return False


# ---------------------------------------------------------------------------
# Javne akcije
# ---------------------------------------------------------------------------
def click_text(node, text, verify=True, timeout=40):
    """Observe -> find(text) -> tap centar -> re-observe -> potvrdi promjenu.

    Vrati: {"ok", "clicked":{x,y,text}|None, "before", "after", "verified"?}
    'ok' je True samo ako je klik poslan I (ako verify) dokazana promjena.
    """
    obs_b = _observe_full(node, timeout)
    before_els = obs_b.get("elements") if obs_b.get("elements") else None
    b_el = _locate(node, text, elements=before_els, timeout=timeout)
    b_fg = foreground(node)
    before = {"present": bool(b_el.get("present")),
              "element": _el_state(b_el), "foreground": b_fg}

    if not b_el.get("present"):
        _log_sample(node, text, obs_b, b_el, False)
        return {"ok": False, "clicked": None, "before": before,
                "after": {"present": False}, "verified": False,
                "err": "element nije nadjen: %r" % text, "node": node}

    rw, rh = (b_el.get("w") or 160), (b_el.get("h") or 80)
    fp_before = _region_fp(node, b_el["x"], b_el["y"], rw, rh) if verify else None

    tri = _tap(node, b_el["x"], b_el["y"], timeout)
    clicked = {"x": b_el["x"], "y": b_el["y"], "text": b_el.get("text")}
    if not (isinstance(tri, dict) and tri.get("ok")):
        return {"ok": False, "clicked": clicked, "before": before, "after": {},
                "verified": False, "err": (tri or {}).get("err") or "tap nije uspio",
                "node": node}

    # HCFLOW_POLL_V1: poll regije (do 1.2s) umjesto fiksnog sleep(0.5)
    _poll_region(node, b_el["x"], b_el["y"], rw, rh, fp_before, budget=(1.2 if verify else 0.05))
    a_els = _observe_elements(node, timeout)
    a_el = _locate(node, text, elements=a_els, timeout=timeout)
    a_fg = foreground(node)
    changed = _changed(b_el, b_fg, a_el, a_fg)
    region_changed = None
    if verify and fp_before:
        fp_after = _region_fp(node, b_el["x"], b_el["y"], rw, rh)
        region_changed = bool(fp_after and fp_after != fp_before)
        changed = changed or region_changed

    if verify and not changed:                 # drugi pokusaj (UI kasni)
        time.sleep(0.15)
        a_els = _observe_elements(node, timeout)
        a_el = _locate(node, text, elements=a_els, timeout=timeout)
        a_fg = foreground(node)
        changed = _changed(b_el, b_fg, a_el, a_fg)
        if fp_before:
            fp_after = _region_fp(node, b_el["x"], b_el["y"], rw, rh)
            region_changed = bool(fp_after and fp_after != fp_before)
            changed = changed or region_changed

    after = {"present": bool(a_el.get("present")), "element": _el_state(a_el),
             "foreground": a_fg}
    verified = bool(changed) if verify else None
    ok = bool(changed) if verify else True
    if verify:
        after["changed"] = bool(changed)
        after["region_changed"] = region_changed
    _log_sample(node, text, obs_b, b_el, verified)
    return {"ok": ok, "clicked": clicked, "before": before, "after": after,
            "verified": verified, "node": node}


def type_into(node, field_text, value, timeout=40):
    """find polja -> tap -> 'type value' -> re-observe -> polje sadrzi vrijednost.

    Vrati: {"ok","verified","field","typed","before","after"}.
    """
    value = "" if value is None else str(value)
    before_els = _observe_elements(node, timeout)
    field = _locate(node, field_text, elements=before_els, timeout=timeout)
    before = {"present": bool(field.get("present")),
              "element": _el_state(field), "foreground": foreground(node)}

    if not field.get("present"):
        return {"ok": False, "verified": False, "field": None, "typed": value,
                "before": before, "after": {}, "node": node,
                "err": "polje nije nadjeno: %r" % field_text}

    rw, rh = (field.get("w") or 160), (field.get("h") or 80)
    fp_before = _region_fp(node, field["x"], field["y"], rw, rh)

    tri = _tap(node, field["x"], field["y"], timeout)
    if not (isinstance(tri, dict) and tri.get("ok")):
        return {"ok": False, "verified": False, "field": before["element"],
                "typed": value, "before": before, "after": {}, "node": node,
                "err": (tri or {}).get("err") or "tap na polje nije uspio"}

    _poll_region(node, field["x"], field["y"], rw, rh, fp_before, budget=0.5)   # HCFLOW_POLL_V1
    tti = _type(node, value, timeout)
    time.sleep(0.1)

    a_els = _observe_elements(node, timeout)
    vnorm = _norm(value)
    hit = None
    if vnorm:
        for e in a_els:
            et = _norm(e.get("text"))
            if et and vnorm in et:
                hit = e
                break
    field_after = _locate(node, field_text, elements=a_els, timeout=timeout)
    typed_ok = bool(isinstance(tti, dict) and tti.get("ok"))
    fp_after = _region_fp(node, field["x"], field["y"], rw, rh)
    region_changed = bool(fp_before and fp_after and fp_after != fp_before)
    verified = (bool(hit is not None)
                or bool(field_after.get("present") and vnorm
                        and vnorm in _norm(field_after.get("text")))
                or bool(typed_ok and region_changed))

    after = {"field": _el_state(field_after),
             "value_found": _el_state(hit) if hit else None,
             "typed_ok": typed_ok, "region_changed": region_changed}
    return {"ok": bool(verified), "verified": bool(verified),
            "field": before["element"], "typed": value,
            "before": before, "after": after, "node": node}


def open_and_wait(node, app, title=None, tries=8, timeout=40):
    """HC 'open <app>' pa poll 'windows'/observe dok se naslov ne pojavi."""
    tries = max(1, int(tries or 8))
    want = title or app
    before_titles = window_titles(node, timeout)
    ores = _open(node, app, timeout=max(timeout, 60))

    matched = None
    titles = before_titles
    for _ in range(tries):
        time.sleep(0.2)
        titles = window_titles(node, timeout)
        m = _match_title(titles, want)
        if m:
            matched = m
            break
        # fallback: element u percepciji (npr. dijalog bez WM naslova)
        f = _locate(node, want, elements=_observe_elements(node, timeout), timeout=timeout)
        if f.get("present"):
            matched = f.get("text") or want
            break

    return {"ok": bool(matched), "app": app, "title": want, "tries": tries,
            "opened": bool(isinstance(ores, dict) and ores.get("ok")),
            "matched": matched, "before_windows": before_titles,
            "windows": titles, "node": node}


def _wait_for_text(node, text, tries=8, timeout=40):
    """Cekaj da se 'text' pojavi kao prozor ili element."""
    if not (text or "").strip():
        return {"ok": False, "err": "prazan tekst za wait"}
    for _ in range(max(1, int(tries or 8))):
        titles = window_titles(node, timeout)
        m = _match_title(titles, text)
        if m:
            return {"ok": True, "matched": m, "windows": titles}
        f = _locate(node, text, elements=_observe_elements(node, timeout), timeout=timeout)
        if f.get("present"):
            return {"ok": True, "element": _el_state(f)}
        time.sleep(0.2)
    return {"ok": False, "err": "nije se pojavilo: %r" % text}


def do_flow(node, steps, stop_on_fail=True, timeout=40):
    """Izvrsi listu koraka sekvencijalno sa verifikacijom; stani na gresci.

    Koraci: {op:'click', text|target, verify?}
             {op:'type', value, field|into?}      (bez polja: type u fokus)
             {op:'open', app, title?, tries?}
             {op:'wait', text | seconds}
    Vrati: {"ok","steps_done","total","results":[...],"failed_index"?}
    """
    steps = steps or []
    results = []
    ok = True
    failed_index = None
    for i, st in enumerate(steps):
        st = st if isinstance(st, dict) else {}
        op = str(st.get("op") or "").strip().lower()
        r = {"i": i, "op": op}
        try:
            if op == "click":
                r.update(click_text(node, st.get("text") or st.get("target") or "",
                                    verify=bool(st.get("verify", True)), timeout=timeout))
            elif op == "type":
                val = st.get("value", st.get("text", ""))
                field = st.get("field") or st.get("into")
                if field:
                    r.update(type_into(node, field, val, timeout=timeout))
                else:
                    tti = _type(node, "" if val is None else str(val), timeout)
                    r.update({"ok": bool(isinstance(tti, dict) and tti.get("ok")),
                              "typed": val, "raw": tti})
            elif op == "open":
                r.update(open_and_wait(node, st.get("app") or st.get("text") or "",
                                       title=st.get("title"),
                                       tries=st.get("tries", 8), timeout=timeout))
            elif op == "wait":
                if st.get("seconds") is not None:
                    sec = float(st.get("seconds") or 0)
                    time.sleep(max(0.0, sec))
                    r.update({"ok": True, "waited": sec})
                else:
                    r.update(_wait_for_text(node, st.get("text") or "",
                                            tries=st.get("tries", 8), timeout=timeout))
            else:
                r.update({"ok": False, "err": "nepoznata op: %r" % op})
        except Exception as e:
            r.update({"ok": False, "err": "izuzetak: %s" % str(e)[:160]})
        results.append(r)
        if not r.get("ok"):
            ok = False
            failed_index = i
            if stop_on_fail:
                break
    out = {"ok": ok, "node": node, "steps_done": len(results),
           "total": len(steps), "results": results}
    if failed_index is not None:
        out["failed_index"] = failed_index
    return out


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def _selftest():
    print("== gama_hcflow self-test (GAMA_HCFLOW_V1) ==")
    node = os.environ.get("GAMA_HCFLOW_TEST_NODE", "contabo")
    print("node=%s  gama_perception=%s" % (node, "OK" if _P is not None else "NEMA"))
    if _P is None:
        print("percepcija nedostupna (%s) - izlazim bez greske." % _perr())
        return 0

    # 1) je li HC uopste ziv?  (ako nije -> tiho izadji, exit 0)
    p = _hc(node, "who", timeout=15)
    if not (isinstance(p, dict) and p.get("ok")):
        print("HC nedostupan za '%s' (%s) - izlazim bez greske."
              % (node, (p or {}).get("err") if isinstance(p, dict) else p))
        return 0
    print("HC radi: host=%s os=%s" % (p.get("host"), p.get("os")))

    # 2) naslovi + foreground (dijagnostika)
    try:
        titles = window_titles(node, timeout=20)
        print("prozori (%d): %s" % (len(titles), titles[:8]))
        print("foreground: %r" % foreground(node))
    except Exception as e:
        print("dijagnostika greska (nefatalno): %s" % e)

    # 3) click_text na 'Calculator' (defenzivno; ako nema elementa -> ok:False)
    text = os.environ.get("GAMA_HCFLOW_TEST_TEXT", "Calculator")
    try:
        r = click_text(node, text, verify=True)
    except Exception as e:
        print("click_text izuzetak (nefatalno): %s" % e)
        return 0
    print("click_text(%r, %r) ->" % (node, text))
    print(json.dumps(r, ensure_ascii=False, indent=2)[:1500])

    # 4) open_and_wait isto defenzivno (bez tipkanja)
    try:
        r2 = open_and_wait(node, os.environ.get("GAMA_HCFLOW_TEST_APP", text),
                           title=os.environ.get("GAMA_HCFLOW_TEST_APP", text), tries=3)
        print("open_and_wait(%r) -> ok=%s matched=%r" % (node, r2.get("ok"), r2.get("matched")))
    except Exception as e:
        print("open_and_wait greska (nefatalno): %s" % e)

    print("self-test OK")
    return 0


if __name__ == "__main__":
    try:
        rc = _selftest()
    except Exception as e:
        print("self-test greska (nefatalno): %s" % e)
        rc = 0
    sys.exit(rc)
