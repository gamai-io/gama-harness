# -*- coding: utf-8 -*-
"""gama_notebook — read / summarize / edit Jupyter notebooks (stdlib only, never executes)."""
import copy
import json
import os
import stat
import sys
import tempfile

_CELL_TYPES = ("code", "markdown")
_ALLOWED_OPS = ("replace", "append", "delete", "set_metadata")
_PREVIEW = 200


def _join(src):
    if isinstance(src, list):
        return "".join(str(s) for s in src)
    return "" if src is None else str(src)


def _split(src):
    return src.splitlines(keepends=True) if src else []


def _load(path_or_raw):
    """Return (nb, path, err)."""
    if isinstance(path_or_raw, dict):
        nb = copy.deepcopy(path_or_raw)
        err = _validate(nb)
        return (None if err else nb), None, err
    if isinstance(path_or_raw, (bytes, bytearray)):
        path_or_raw = bytes(path_or_raw).decode("utf-8", "replace")
    if isinstance(path_or_raw, os.PathLike) or (
            isinstance(path_or_raw, str) and not path_or_raw.lstrip().startswith("{")):
        p = os.fspath(path_or_raw)
        try:
            with open(p, "r", encoding="utf-8") as f:
                raw = f.read()
        except (OSError, UnicodeDecodeError) as e:
            return None, p, "cannot read: %s" % e
        path = p
    elif isinstance(path_or_raw, str):
        raw, path = path_or_raw, None
    else:
        return None, None, "unsupported input type"
    try:
        nb = json.loads(raw)
    except ValueError as e:
        return None, path, "invalid JSON: %s" % e
    err = _validate(nb)
    return (None if err else nb), path, err


def _validate(nb):
    if not isinstance(nb, dict):
        return "notebook must be a JSON object"
    if not isinstance(nb.get("cells"), list):
        return "notebook 'cells' must be a list"
    if not all(isinstance(c, dict) for c in nb["cells"]):
        return "every cell must be an object"
    if "metadata" in nb and not isinstance(nb["metadata"], dict):
        return "'metadata' must be an object"
    return None


def _preview(out):
    if not isinstance(out, dict):
        return ""
    if "text" in out:
        t = _join(out["text"])
    else:
        data = out.get("data")
        if isinstance(data, dict) and "text/plain" in data:
            t = _join(data["text/plain"])
        elif out.get("output_type") == "error":
            t = "%s: %s" % (out.get("ename", ""), out.get("evalue", ""))
        else:
            t = ""
    return t[:_PREVIEW]


def read_notebook(path_or_raw):
    nb, path, err = _load(path_or_raw)
    if err:
        r = {"ok": False, "error": err, "cells": [], "cell_count": 0}
        if path:
            r["path"] = path
        return r
    cells = []
    for i, c in enumerate(nb["cells"]):
        outs = c.get("outputs") if isinstance(c.get("outputs"), list) else []
        cells.append({
            "index": i,
            "cell_type": c.get("cell_type", ""),
            "source": _join(c.get("source")),
            "execution_count": c.get("execution_count"),
            "outputs_count": len(outs),
            "output_preview": [_preview(o) for o in outs],
        })
    r = {"ok": True, "nbformat": nb.get("nbformat"),
         "nbformat_minor": nb.get("nbformat_minor"),
         "metadata_keys": sorted((nb.get("metadata") or {}).keys()),
         "cells": cells, "cell_count": len(cells)}
    if path:
        r["path"] = path
    return r


def summarize_notebook(path_or_raw, max_chars=12000):
    r = read_notebook(path_or_raw)
    if not r["ok"]:
        return {"ok": False, "summary": "", "cell_count": 0, "chars": 0, "error": r["error"]}
    max_chars = max(100, int(max_chars))
    title = os.path.basename(r["path"]) if r.get("path") else "notebook"
    parts = ["# Notebook: %s (%d cells, nbformat %s.%s)\n" % (
        title, r["cell_count"], r["nbformat"], r["nbformat_minor"])]
    per = max(80, max_chars // max(1, r["cell_count"]) - 40)
    for c in r["cells"]:
        s = c["source"]
        if len(s) > per:
            s = s[:per] + "…"
        parts.append("## [%d] %s\n```\n%s\n```\n" % (c["index"], c["cell_type"], s))
    text = "\n".join(parts)
    if len(text) > max_chars:
        text = text[:max_chars - 1] + "…"
    return {"ok": True, "summary": text, "cell_count": r["cell_count"], "chars": len(text)}


def _new_cell(op):
    ct = op.get("cell_type")
    if ct not in _CELL_TYPES:
        raise ValueError("cell_type must be 'code' or 'markdown'")
    src = op.get("source")
    if not isinstance(src, str):
        raise ValueError("source must be a string")
    md = op.get("metadata", {})
    if not isinstance(md, dict):
        raise ValueError("metadata must be an object")
    cell = {"cell_type": ct, "metadata": copy.deepcopy(md), "source": _split(src)}
    if ct == "code":
        cell["execution_count"] = None
        cell["outputs"] = []
    return cell


def _index(op, n):
    i = op.get("index")
    if isinstance(i, bool) or not isinstance(i, int):
        raise ValueError("index must be an integer")
    if i < 0 or i >= n:
        raise ValueError("index %d out of range (0..%d)" % (i, n - 1))
    return i


def _apply(nb, ops):
    for k, op in enumerate(ops):
        if not isinstance(op, dict) or op.get("op") not in _ALLOWED_OPS:
            raise ValueError("op #%d: unsupported op" % k)
        cells = nb["cells"]
        kind = op["op"]
        if kind == "replace":
            i = _index(op, len(cells))
            if not isinstance(op.get("source"), str):
                raise ValueError("op #%d: source must be a string" % k)
            cells[i]["source"] = _split(op["source"])
        elif kind == "append":
            cells.append(_new_cell(op))
        elif kind == "delete":
            del cells[_index(op, len(cells))]
        else:
            key = op.get("key")
            if not isinstance(key, str) or not key:
                raise ValueError("op #%d: key must be a non-empty string" % k)
            if "value" not in op:
                raise ValueError("op #%d: value required" % k)
            nb.setdefault("metadata", {})[key] = copy.deepcopy(op["value"])


def edit_notebook(path, ops, dry_run=False):
    p = os.fspath(path) if isinstance(path, (str, os.PathLike)) else None
    base = {"ok": False, "path": p, "dry_run": bool(dry_run), "changed": False, "cell_count": 0}
    if p is None:
        return dict(base, error="path must be a string")
    if not isinstance(ops, list) or not ops:
        return dict(base, error="ops must be a non-empty list")
    if os.path.islink(p):
        return dict(base, error="symlink refused")
    if not os.path.isfile(p):
        return dict(base, error="not a regular file")
    nb, _, err = _load(p)
    if err:
        return dict(base, error=err)
    before = json.dumps(nb, sort_keys=True)
    try:
        _apply(nb, ops)
    except (ValueError, KeyError, TypeError) as e:
        return dict(base, error=str(e))
    for c in nb["cells"]:  # normalize source to list of strings
        s = c.get("source")
        if isinstance(s, str):
            c["source"] = _split(s)
        elif isinstance(s, list):
            c["source"] = [str(x) for x in s]
        else:
            c["source"] = []
    changed = json.dumps(nb, sort_keys=True) != before
    res = dict(base, ok=True, changed=changed, cell_count=len(nb["cells"]))
    if dry_run or not changed:
        return res
    tmp = None
    try:
        mode = stat.S_IMODE(os.stat(p).st_mode)
        d = os.path.dirname(os.path.abspath(p))
        fd, tmp = tempfile.mkstemp(prefix=".nb-", suffix=".tmp", dir=d)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(nb, f, indent=1, ensure_ascii=False)
            f.write("\n")
        os.chmod(tmp, mode)
        os.replace(tmp, p)
        tmp = None
    except OSError as e:
        return dict(base, error="write failed: %s" % e)
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)
    return res


def _selftest():
    raw = json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": {},
                      "cells": [{"cell_type": "markdown", "metadata": {}, "source": ["# hi"]}]})
    r = read_notebook(raw)
    return r["ok"] and r["cell_count"] == 1


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="gama-notebook")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("read")
    a.add_argument("file")
    a.add_argument("--json", action="store_true")
    b = sub.add_parser("summary")
    b.add_argument("file")
    b.add_argument("--max-chars", type=int, default=12000)
    c = sub.add_parser("edit")
    c.add_argument("file")
    c.add_argument("ops", nargs="?")
    c.add_argument("--ops-file")
    c.add_argument("--dry-run", action="store_true")
    sub.add_parser("selftest")
    ns = ap.parse_args(argv)
    if ns.cmd == "selftest":
        ok = _selftest()
        print("ok" if ok else "FAIL")
        return 0 if ok else 1
    if ns.cmd == "read":
        r = read_notebook(ns.file)
        if ns.json or not r["ok"]:
            print(json.dumps(r, ensure_ascii=False, indent=2))
        else:
            for x in r["cells"]:
                print("[%d] %s (outputs=%d)\n%s\n" % (
                    x["index"], x["cell_type"], x["outputs_count"], x["source"]))
        return 0 if r["ok"] else 1
    if ns.cmd == "summary":
        r = summarize_notebook(ns.file, ns.max_chars)
        print(r["summary"] if r["ok"] else json.dumps(r))
        return 0 if r["ok"] else 1
    try:
        if ns.ops_file:
            with open(ns.ops_file, encoding="utf-8") as f:
                txt = f.read()
        else:
            txt = ns.ops
        ops = json.loads(txt)
    except (TypeError, OSError, ValueError) as e:
        print(json.dumps({"ok": False, "error": "bad ops: %s" % e}))
        return 1
    r = edit_notebook(ns.file, ops, dry_run=ns.dry_run)
    print(json.dumps(r, ensure_ascii=False))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
