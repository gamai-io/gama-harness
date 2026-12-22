#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_tool_truncate.py — verbatim-safe skraćivanje tool rezultata (TOOL_TRUNC_V1).

Cilj: smanjiti tokene koje agent pošalje nazad modelu, bez gubljenja informacije
koja je potrebna za odluku.

Pravila:
  * JSON/SQL redovi: čuvaj SVE ključeve i tipove; ograniči broj redova/elemenata.
  * Brojevi, ID-evi, šifre, datumi: NIKAD se ne skraćuju niti zaokružuju.
  * Log/tekst: zadrži prvih HEAD i zadnjih TAIL linija (greške su obično na kraju).
  * Kod/diff: ne reži sredinu; ako je predugo, reži po fajlu i jasno označi.
  * Uvijek dodaj marker `_truncated` + `_total` da model zna da postoji ostatak.

Nema zavisnosti; fail-open (greška -> vrati original).
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_STRUCT_BYTES = int(os.environ.get("GAMA_TOOL_MAX_STRUCT", "6000"))
DEFAULT_LIST_ITEMS = int(os.environ.get("GAMA_TOOL_MAX_ITEMS", "25"))
DEFAULT_STR_CHARS = int(os.environ.get("GAMA_TOOL_MAX_STR", "4000"))
DEFAULT_HEAD_LINES = int(os.environ.get("GAMA_TOOL_HEAD_LINES", "80"))
DEFAULT_TAIL_LINES = int(os.environ.get("GAMA_TOOL_TAIL_LINES", "40"))

_CODE_HINTS = ("diff", "patch", "code", "source")
_LOG_HINTS = ("out", "stdout", "stderr", "log", "text", "content", "result", "markdown")


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return "%d B" % n
    if n < 1024 * 1024:
        return "%.1f KB" % (n / 1024.0)
    return "%.1f MB" % (n / (1024.0 * 1024.0))


def truncate_text(text: str, head: int = DEFAULT_HEAD_LINES, tail: int = DEFAULT_TAIL_LINES,
                  max_chars: int = DEFAULT_STR_CHARS) -> Tuple[str, Dict[str, Any]]:
    """Zadrzi prvih `head` i zadnjih `tail` linija; ako je kratko, vrati kako jeste."""
    if not isinstance(text, str) or len(text) <= max_chars:
        return text, {"strategy": "none"}
    lines = text.splitlines()
    if len(lines) > (head + tail + 5):
        kept = lines[:head] + ["... [SKRACENO %d linija]" % (len(lines) - head - tail)] + lines[-tail:]
        out = "\n".join(kept)
    else:
        half = max_chars // 2
        out = text[:half] + "\n... [SKRACENO %s]" % _fmt_bytes(len(text) - max_chars) + "\n" + text[-half:]
    if len(out) > max_chars * 2:
        out = out[: max_chars * 2]
    return out, {"strategy": "head_tail", "lines_total": len(lines), "chars_before": len(text),
                 "chars_after": len(out)}


def _truncate_value(v: Any, depth: int = 0) -> Any:
    """Rekurzivno: ogranici liste i duge stringove; skalarne vrijednosti ostavi netaknute."""
    if depth > 6:
        return v
    if isinstance(v, str):
        if len(v) > DEFAULT_STR_CHARS:
            return v[:DEFAULT_STR_CHARS] + "…[+%s]" % _fmt_bytes(len(v) - DEFAULT_STR_CHARS)
        return v
    if isinstance(v, list):
        out = [_truncate_value(x, depth + 1) for x in v[:DEFAULT_LIST_ITEMS]]
        if len(v) > DEFAULT_LIST_ITEMS:
            out.append({"_truncated": True, "_shown": DEFAULT_LIST_ITEMS, "_total": len(v)})
        return out
    if isinstance(v, dict):
        return {k: _truncate_value(x, depth + 1) for k, x in v.items()}
    return v


def truncate_result(res: Any, max_bytes: Optional[int] = None) -> Tuple[Any, Dict[str, Any]]:
    """Glavni ulaz: vrati (novi_rezultat, meta). Fail-open."""
    try:
        if max_bytes is None:
            max_bytes = DEFAULT_STRUCT_BYTES
        if res is None:
            return res, {"strategy": "none"}
        size_before = len(json.dumps(res, ensure_ascii=False, default=str))
        if size_before <= max_bytes:
            return res, {"strategy": "none", "bytes": size_before}

        if isinstance(res, list):
            new = _truncate_value(res)
            strategy = "list"
        elif isinstance(res, dict):
            new = {}
            strategy = "dict"
            for k, v in res.items():
                kl = str(k).lower()
                if isinstance(v, str) and len(v) > DEFAULT_STR_CHARS:
                    if any(h in kl for h in _CODE_HINTS):
                        new[k] = v
                        continue
                    if any(h in kl for h in _LOG_HINTS):
                        new[k], _m = truncate_text(v)
                        continue
                    new[k] = v[:DEFAULT_STR_CHARS] + "…[+%s]" % _fmt_bytes(len(v) - DEFAULT_STR_CHARS)
                else:
                    new[k] = _truncate_value(v)
        elif isinstance(res, str):
            new, _m = truncate_text(res)
            strategy = "text"
        else:
            return res, {"strategy": "none"}

        size_after = len(json.dumps(new, ensure_ascii=False, default=str))
        meta = {"strategy": strategy, "bytes_before": size_before, "bytes_after": size_after,
                "saved_bytes": max(0, size_before - size_after),
                "saved_pct": round(100.0 * (size_before - size_after) / size_before, 2) if size_before else 0.0,
                "tokens_saved_est": max(0, size_before - size_after) // 4}
        if isinstance(new, dict):
            new.setdefault("_truncation", {"shown_note": "rezultat skracen; koristi uze parametre (limit/where) za ostatak",
                                           "bytes_before": size_before, "bytes_after": size_after})
        return new, meta
    except Exception:
        return res, {"strategy": "error"}


if __name__ == "__main__":
    demo = {"rows": [{"id": i, "sifra": "A%04d" % i, "naziv": "Artikal %d" % i,
                      "cijena": 12.5 + i, "opis": "x" * 300} for i in range(200)],
            "total": 200}
    new, meta = truncate_result(demo)
    print("meta:", json.dumps(meta, indent=2))
    print("prvi red:", json.dumps(new["rows"][0], ensure_ascii=False)[:200])
