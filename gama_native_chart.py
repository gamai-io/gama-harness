"""Native matplotlib chart tool extracted from gama_harness (NATIVE_TOOLS_2_V1)."""
from __future__ import annotations
import os
import time


def chart_tool(args, in_roots_fn):
    """NATIVE_TOOLS_2_V1: matplotlib Agg -> PNG (line|bar|pie|scatter)."""
    _t = str(args.get("type") or args.get("kind") or "bar").strip().lower()
    _t = {"linija": "line", "bar": "bar", "bars": "bar", "pie": "pie", "torta": "pie",
          "scatter": "scatter", "tacke": "scatter"}.get(_t, _t)
    if _t not in ("line", "bar", "pie", "scatter"):
        return {"ok": False, "err": "type must be line|bar|pie|scatter"}
    _d = args.get("data") if isinstance(args.get("data"), dict) else {}
    _labels = _d.get("labels") or args.get("labels") or []
    _values = _d.get("values") or args.get("values") or []
    if isinstance(_labels, str):
        _labels = [_labels]
    if not isinstance(_values, list):
        _values = [_values] if _values not in (None, "") else []
    _rows = args.get("rows") or _d.get("rows")
    if (not _labels or not _values) and isinstance(_rows, list):
        _labels, _values = [], []
        for _r in _rows:
            if isinstance(_r, (list, tuple)) and len(_r) >= 2:
                _labels.append(str(_r[0]))
                _values.append(_r[1])
            elif isinstance(_r, dict):
                _labels.append(str(_r.get("label") or _r.get("labels") or _r.get("x") or (len(_labels) + 1)))
                _values.append(_r.get("value") if _r.get("value") is not None else _r.get("y"))
    if not isinstance(_values, list) or not _values:
        return {"ok": False, "err": "data.values ili rows je obavezan"}
    _nums = []
    for _v in _values:
        try:
            _nums.append(float(str(_v).replace(".", "").replace(",", ".") if str(_v).count(",") == 1 and str(_v).count(".") > 0
                              else str(_v).replace(",", ".")))
        except Exception:
            return {"ok": False, "err": "value is not a number: %r" % (_v,)}
    _labels = [str(x) for x in (_labels or [])]
    while len(_labels) < len(_nums):
        _labels.append(str(len(_labels) + 1))
    _labels = _labels[:len(_nums)]
    _out = str(args.get("out") or "").strip()
    if not _out:
        _out = os.path.join("/tmp", "chart-%s.png" % time.strftime("%Y%m%d-%H%M%S"))
    elif not os.path.isabs(_out):
        _out = os.path.join("/tmp", _out)
    if not _out.lower().endswith(".png"):
        _out += ".png"
    _rp = in_roots_fn(_out, create=True)
    if not _rp:
        return {"ok": False, "code": 403, "err": "out not in allowed roots: %s" % _out}
    try:
        os.makedirs(os.path.dirname(_rp), exist_ok=True)
    except Exception:
        pass
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as _plt
    except Exception as _e:
        return {"ok": False, "err": "matplotlib not installed: %s" % str(_e)[:160]}
    _fig, _ax = _plt.subplots(figsize=(8, 4.5), dpi=110)
    try:
        if _t == "line":
            _ax.plot(range(len(_nums)), _nums, marker="o", color="#2563eb")
            _ax.set_xticks(range(len(_labels)))
            _ax.set_xticklabels(_labels)
            _ax.grid(alpha=0.3)
        elif _t == "bar":
            _ax.bar(range(len(_nums)), _nums, color="#2563eb")
            _ax.set_xticks(range(len(_labels)))
            _ax.set_xticklabels(_labels)
            _ax.grid(alpha=0.25, axis="y")
        elif _t == "pie":
            _ax.pie(_nums, labels=_labels, autopct="%1.1f%%", startangle=90)
            _ax.axis("equal")
        else:
            _xs = []
            for _i, _l in enumerate(_labels):
                try:
                    _xs.append(float(str(_l).replace(",", ".")))
                except Exception:
                    _xs.append(float(_i))
            _ax.scatter(_xs, _nums, color="#2563eb")
            _ax.grid(alpha=0.3)
        _ttl = str(args.get("title") or "").strip()
        if _ttl:
            _ax.set_title(_ttl)
        if len(_labels) > 6 and _t != "pie":
            _fig.autofmt_xdate(rotation=30)
        _fig.tight_layout()
        _fig.savefig(_rp, bbox_inches="tight")
    except Exception as _e:
        try:
            _plt.close(_fig)
        except Exception:
            pass
        return {"ok": False, "err": "chart: %s" % str(_e)[:180]}
    try:
        _plt.close(_fig)
    except Exception:
        pass
    try:
        _sz = os.path.getsize(_rp)
    except Exception:
        _sz = 0
    if not _sz:
        return {"ok": False, "err": "PNG not created: %s" % _rp}
    return {"ok": True, "type": _t, "path": _rp, "bytes": _sz, "points": len(_nums),
            "labels": _labels, "url": "/download?path=%s" % _rp,
            "file_marker": "[FILE: %s]" % _rp}
