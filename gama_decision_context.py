# -*- coding: utf-8 -*-
"""
gama_decision_context.py — Dynamic Schema/Context Compression za GAMA + BH-Decision L0

Koristi gama_repomap3 i personalizovani PageRank za dinamičko izdvajanje i
kompresiju koda do 4.000 tokena na osnovu DecisionEnvelope-a i upita korisnika.
"""
from __future__ import annotations

import os
from typing import Any, Dict, Optional
import gama_repomap3


def extract_compressed_context(
    envelope: Dict[str, Any],
    root_dir: str = ".",
    budget_tokens: int = 4000,
    user_text: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Za zadati DecisionEnvelope i opcioni user_text, pronalazi najrelevantnije
    fajlove i simbole unutar root_dir i kompresuje ih u format pogodan za prompt.
    """
    query_parts = []
    if user_text:
        query_parts.append(user_text)

    intent = envelope.get("intent")
    if intent:
        query_parts.append(str(intent))

    domain = envelope.get("domain")
    if domain:
        query_parts.append(str(domain))

    tool_bundle = envelope.get("tool_bundle")
    if tool_bundle:
        if isinstance(tool_bundle, list):
            query_parts.extend([str(t) for t in tool_bundle])
        else:
            query_parts.append(str(tool_bundle))

    query = " ".join(query_parts)

    res = gama_repomap3.build_map(
        root=root_dir,
        query=query,
        budget=budget_tokens,
    )

    if not res.get("ok"):
        return {
            "ok": False,
            "err": res.get("err", "Nepoznata greška u gama_repomap3"),
            "formatted_context": "",
            "tokens_used": 0,
            "files_count": 0,
        }

    lines = []
    lines.append("=== COMPRESSED REPO SCHEMA ===")
    lines.append(f"Query-intent context: {query}")
    lines.append(f"Budget limit: {budget_tokens} tokens")
    lines.append("")

    for f in res.get("files", []):
        lines.append(f"File: {f['path']} (rank={f['rank']:.4f})")
        for s in f.get("symbols", []):
            lines.append(f"  {s['kind']} {s['name']} L{s['line']}")
        lines.append("")

    formatted = "\n".join(lines)

    return {
        "ok": True,
        "formatted_context": formatted,
        "tokens_used": res.get("total_tokens", 0),
        "files_count": len(res.get("files", [])),
        "raw_response": res,
    }
