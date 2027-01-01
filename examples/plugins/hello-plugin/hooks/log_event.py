#!/usr/bin/env python3
"""Harmless session_start hook: append one local log line and exit 0."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    try:
        payload = sys.stdin.read() if not sys.stdin.isatty() else ""
        event = {}
        if payload.strip():
            try:
                parsed = json.loads(payload)
                if isinstance(parsed, dict):
                    event = parsed
            except ValueError:
                event = {}
        line = {
            "event": str(event.get("event") or "session_start"),
            "at": datetime.now(timezone.utc).isoformat(),
            "session": str(event.get("sid") or event.get("session_id") or ""),
        }
        log_path = Path(__file__).resolve().parent.parent / "hello-plugin.log"
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
