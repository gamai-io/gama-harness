# -*- coding: utf-8 -*-
"""GAMA_AGENT_V2 — paket za code-agent loop (P2).

Cilj: jedan ulaz (`run`), jedan tool contract, jedan verifier, jedan budžet.
Monolit ostaje adapter; novi kod ne uvozi `gama_harness` (nema ciklusa).
"""
from .types import TurnResult, ToolResult, ToolContext, LoopBudget
from .permissions import decide as permission_decide
from .context import budget as context_budget, compact as context_compact
from .verification import verify as verify_turn
from .loop import AgentLoop, run as run_loop

__all__ = [
    "TurnResult", "ToolResult", "ToolContext", "LoopBudget",
    "permission_decide", "context_budget", "context_compact",
    "verify_turn", "AgentLoop", "run_loop",
]
