# -*- coding: utf-8 -*-
"""TOOL_REGISTRY_PILOT_V1: ToolSpec metadata for 5 tools (fs_read/fs_write/fs_edit/run/test_run).

Pilot phase: metadata + registry dispatch behind the GAMA_TOOL_REGISTRY_PILOT=1 flag; the handler
delegates to the existing monolithic implementation (parity), until the tool bodies are extracted.
"""
from __future__ import annotations

from typing import Callable, Dict, List

from .registry import ToolSpec

_OBJ = "object"


def _schema(props: Dict[str, dict], req: List[str]) -> Dict[str, object]:
    return {"type": _OBJ, "properties": props, "required": req}


def pilot_specs(delegate: Callable[[str, Dict], object]) -> List[ToolSpec]:
    """Return 5 ToolSpecs; `delegate(name, args)` executes the existing implementation."""
    def _h(name):
        return lambda a: delegate(name, a if isinstance(a, dict) else {})

    return [
        ToolSpec(
            name="fs_read",
            description="FS_TOOLS_V1: procitaj fajl. args: path, offset, limit.",
            schema=_schema({"path": {"type": "string"}, "offset": {"type": "integer"},
                            "limit": {"type": "integer"}}, ["path"]),
            handler=_h("fs_read"), side_effect="read", mutating=False,
        ),
        ToolSpec(
            name="fs_write",
            description="FS_TOOLS_V1: upisi fajl. args: path, content.",
            schema=_schema({"path": {"type": "string"}, "content": {"type": "string"}},
                           ["path", "content"]),
            handler=_h("fs_write"), side_effect="write", mutating=True,
        ),
        ToolSpec(
            name="fs_edit",
            description="FS_TOOLS_V1: zamijeni old->new u fajlu. args: path, old, new.",
            schema=_schema({"path": {"type": "string"}, "old": {"type": "string"},
                            "new": {"type": "string"}}, ["path", "old", "new"]),
            handler=_h("fs_edit"), side_effect="write", mutating=True,
        ),
        ToolSpec(
            name="run",
            description="SHELL_V1: pokreni komandu. args: cmd, timeout.",
            schema=_schema({"cmd": {"type": "string"}, "timeout": {"type": "integer"}}, ["cmd"]),
            handler=_h("run"), side_effect="exec", mutating=False,
        ),
        ToolSpec(
            name="test_run",
            description="TEST_RUN_V1: pokreni testove. args: path, cmd.",
            schema=_schema({"path": {"type": "string"}, "cmd": {"type": "string"}}, []),
            handler=_h("test_run"), side_effect="exec", mutating=False,
        ),
    ]
