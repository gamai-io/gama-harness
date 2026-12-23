# -*- coding: utf-8 -*-
"""GAMA_AGENT_V2 — package for the code-agent loop (P2).

Goal: one entry point (`run`), one tool contract, one verifier, one budget.
The monolith remains an adapter; new code does not import `gama_harness` (no cycle).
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
