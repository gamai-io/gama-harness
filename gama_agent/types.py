# -*- coding: utf-8 -*-
"""Tipovi: jedan ugovor za turn, alat i budžet."""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class LoopBudget:
    max_steps: int = 30
    max_tool_calls: int = 60
    wall_s: float = 600.0
    repair: int = 1
    # P2_CONTROLS_V1: budzet tokena/cost po turnu (0 = bez limita) + compaction
    max_tokens: int = 0
    max_cost_usd: float = 0.0
    max_ctx_chars: int = 60000
    keep_recent: int = 8
    # HARBOR_P2_TOOL_TIMEOUT_V1 (2026-12-18): 0 = default env/GAMA_TOOL_TIMEOUT_S (60s);
    # benchmark/Harbor build/test komande (pip/cython/pytest) trebaju do 300s.
    tool_timeout_s: float = 0.0
    # DELIVERABLE_PATHS_V1 (19.12.2026): izlazne putanje iz instrukcije + callback za provjeru
    # (Harbor bridge stat ili host os.path); koristi ih deadline nudge za isporuku.
    deliverable_paths: List[str] = field(default_factory=list)
    deliverable_check_fn: Any = None
    # LOOP_PROGRESS_V1 (19.12.2026): opcioni dict koji loop azurira in-place (phase, steps,
    # current_tool, trajectory_tail, jobs) da outer timeout moze procitati napredak iz drugog threada.
    progress: Any = None


@dataclass
class ToolContext:
    sid: str = ""
    cwd: str = ""
    write: bool = False
    deadline: float = 0.0
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolResult:
    ok: bool
    output: str = ""
    error: Optional[str] = None       # not_found|ambiguous|stale|denied|invalid_args|timeout
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TurnResult:
    status: str = "unverified"        # verified|unverified|failed
    answer: str = ""
    reason: str = ""
    gate: str = ""
    steps: int = 0
    tool_calls: int = 0
    edits: List[str] = field(default_factory=list)
    tests: List[Dict[str, Any]] = field(default_factory=list)
    denied: int = 0
    trajectory: List[Dict[str, Any]] = field(default_factory=list)
    usage: Dict[str, Any] = field(default_factory=dict)
    checkpoints: List[Dict[str, Any]] = field(default_factory=list)

    def as_dict(self):
        from dataclasses import asdict
        return asdict(self)
