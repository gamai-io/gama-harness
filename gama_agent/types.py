# -*- coding: utf-8 -*-
"""Types: one contract for turn, tool, and budget."""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class LoopBudget:
    max_steps: int = 30
    max_tool_calls: int = 60
    wall_s: float = 600.0
    repair: int = 1
    # PERSISTENT_MODE_V1 (OpenCode 2.6.x parity): keep working toward verified result + deadline reminders
    persistent: bool = False
    # P2_CONTROLS_V1: token/cost budget per turn (0 = no limit) + compaction
    max_tokens: int = 0
    max_cost_usd: float = 0.0
    max_ctx_chars: int = 60000
    keep_recent: int = 8
    # HARBOR_P2_TOOL_TIMEOUT_V1 (2026-12-18): 0 = default env/GAMA_TOOL_TIMEOUT_S (60s);
    # benchmark/Harbor build/test commands (pip/cython/pytest) need up to 300s.
    tool_timeout_s: float = 0.0
    # DELIVERABLE_PATHS_V1 (19.12.2026): izlazne putanje iz instrukcije + callback za provjeru
    deliverable_paths: List[str] = field(default_factory=list)
    deliverable_check_fn: Any = None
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
