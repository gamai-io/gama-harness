#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DAP_LITE_V1: run a Python script with breakpoints, watch expressions, and a stack snapshot.
Not a full DAP protocol, but provides breakpoint/step-lite: hits + locals + stack + stdout.
"""
import contextlib
import io
import json
import os
import runpy
import sys
import time
import traceback


def run_debug(path, argv=None, bps=None, watch=None, max_hits=10):
    target = os.path.realpath(path)
    bps = set(int(x) for x in (bps or []) if str(x).strip().isdigit())
    watch = [str(w) for w in (watch or []) if str(w).strip()]
    hits = []
    state = {"n": 0, "done": False}

    def _tr(frame, event, arg):
        if event == "call":
            return _tr
        if event != "line" or state["done"]:
            return _tr
        try:
            if os.path.realpath(frame.f_code.co_filename) != target:
                return _tr
        except Exception:
            return _tr
        if bps and frame.f_lineno in bps:
            state["n"] += 1
            if state["n"] > int(max_hits or 10):
                state["done"] = True
                return None
            loc = {}
            for k, v in list(frame.f_locals.items())[:30]:
                try:
                    loc[str(k)] = repr(v)[:300]
                except Exception:
                    loc[str(k)] = "<unrepr>"
            wh = {}
            for w in watch[:10]:
                try:
                    wh[w] = repr(eval(w, frame.f_globals, frame.f_locals))[:300]
                except Exception as e:
                    wh[w] = "ERR " + str(e)[:100]
            st = []
            f2 = frame
            while f2 is not None and len(st) < 8:
                st.append({"func": f2.f_code.co_name, "line": f2.f_lineno,
                           "file": f2.f_code.co_filename})
                f2 = f2.f_back
            hits.append({"file": frame.f_code.co_filename, "line": frame.f_lineno,
                         "func": frame.f_code.co_name, "locals": loc, "watch": wh,
                         "stack": st, "ts": time.time()})
        return _tr

    buf = io.StringIO()
    err = None
    t0 = time.time()
    old_argv = sys.argv[:]
    sys.argv = [str(path)] + list(argv or [])
    sys.settrace(_tr)
    try:
        with contextlib.redirect_stdout(buf):
            runpy.run_path(path, run_name="__main__")
    except SystemExit:
        pass
    except Exception:
        err = traceback.format_exc()[-2000:]
    finally:
        sys.settrace(None)
        sys.argv = old_argv
    return {"ok": err is None, "path": path, "hits": hits, "hit_count": len(hits),
            "stdout": buf.getvalue()[-4000:], "error": err,
            "elapsed_ms": int((time.time() - t0) * 1000)}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--bp", default="")
    ap.add_argument("--watch", default="")
    ap.add_argument("--max-hits", type=int, default=10)
    ap.add_argument("--json", action="store_true")
    ns, extra = ap.parse_known_args()
    extra = list(extra or [])
    if extra and extra[0] == "--":
        extra = extra[1:]
    bps = [x for x in str(ns.bp or "").replace(",", " ").split() if x]
    watch = [x for x in str(ns.watch or "").replace(",", " ").split() if x]
    r = run_debug(ns.path, argv=extra, bps=bps, watch=watch, max_hits=ns.max_hits)
    print(json.dumps(r, ensure_ascii=False, default=str))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
