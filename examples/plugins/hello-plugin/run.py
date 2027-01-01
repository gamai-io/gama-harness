#!/usr/bin/env python3
"""Minimal stdlib-only plugin tool: read JSON args on stdin, print JSON result."""
import json
import sys


def main() -> int:
    raw = sys.stdin.read() if not sys.stdin.isatty() else ""
    try:
        args = json.loads(raw) if raw.strip() else {}
    except ValueError:
        print(json.dumps({"ok": False, "error": "invalid JSON input"}))
        return 0
    if not isinstance(args, dict):
        print(json.dumps({"ok": False, "error": "args must be a JSON object"}))
        return 0
    message = args.get("message", "")
    if not isinstance(message, str):
        print(json.dumps({"ok": False, "error": "message must be a string"}))
        return 0
    print(json.dumps({"ok": True, "greeting": "hello", "message": message}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
