"""Extracted from gama_harness (_docs_gen) into gama_core.tools.docs_gen; live harness context resolved at call time."""


def _docs_gen(harness, args):
    """DOCS_GEN_V1: LLM creates Markdown documentation for a Python module."""
    h = harness
    _fs_deny_name = h._fs_deny_name
    _fs_ok = h._fs_ok
    _nt_in_roots = h._nt_in_roots
    _re = h._re
    llm_chat = h.llm_chat
    os = h.os
    a = args or {}
    path = str(a.get("path") or "")
    rp = _nt_in_roots(path)
    if not rp or _fs_deny_name(rp) or not os.path.isfile(rp):
        return {"ok": False, "err": "path not allowed or does not exist: %s" % path[:200]}
    try:
        src = open(rp, encoding="utf-8", errors="replace").read()[:24000]
    except Exception as e:
        return {"ok": False, "err": "read: %s" % str(e)[:160]}
    mod = os.path.splitext(os.path.basename(rp))[0]
    out = str(a.get("out") or "")
    outp = _fs_ok(out, create=True) if out else _fs_ok(os.path.join(os.path.dirname(rp), "docs_" + mod + ".md"))
    if not outp or outp == rp:
        return {"ok": False, "err": "out is not allowed"}
    if os.path.exists(outp) and not bool(a.get("overwrite")):
        return {"ok": False, "err": "output already exists: %s (send overwrite=true)" % outp}
    try:
        prompt = ("Napiši Markdown dokumentaciju za Python modul '%s': kratak pregled, javni API "
                  "(funkcije/klase, potpisi, šta rade), primjer upotrebe. Vrati SAMO Markdown, "
                  "bez ``` blokova oko cjeline.\n\n%s" % (mod, src))
        r = llm_chat([{"role": "system", "content": "Ti si tehnički pisac. Vrati samo Markdown."},
                      {"role": "user", "content": prompt}], timeout=60)
        txt = str((r.get("message") or {}).get("content") or "").strip()
        txt = _re.sub(r"^```(?:markdown|md)?\s*\n", "", txt)
        txt = _re.sub(r"\n```\s*$", "", txt).strip()
        if len(txt) < 40:
            return {"ok": False, "err": "LLM did not return documentation"}
        _tmp = outp + ".tmp.%d" % os.getpid()
        with open(_tmp, "w", encoding="utf-8") as f:
            f.write(txt + "\n")
        os.replace(_tmp, outp)
    except Exception as e:
        return {"ok": False, "err": "docs_gen: %s" % str(e)[:200]}
    return {"ok": True, "file": outp, "lines": len(txt.splitlines()), "bytes": len(txt.encode())}

