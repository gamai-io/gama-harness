"""CLI: python -m gama_dsc.cli <command> ..."""
from __future__ import annotations

import argparse
import json
import sys
import unittest

from .api import Core
from .normalize import features


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="gama_dsc")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("analyze")
    a.add_argument("text")

    s = sub.add_parser("sim")
    s.add_argument("a")
    s.add_argument("b")

    se = sub.add_parser("search")
    se.add_argument("query")
    se.add_argument("--file", required=True, help="JSON list of strings or {id,text}")
    se.add_argument("-k", type=int, default=5)

    v = sub.add_parser("verify")
    v.add_argument("--answer", required=True)
    v.add_argument("--source", action="append", default=[])

    c = sub.add_parser("cache-stats")
    c.add_argument("--db", default=None)

    sub.add_parser("determinism")
    sub.add_parser("selftest")

    args = ap.parse_args(argv)
    if args.cmd == "analyze":
        print(_json(features(args.text)))
    elif args.cmd == "sim":
        from .fingerprints import similarity
        print(_json(similarity(args.a, args.b)))
    elif args.cmd == "search":
        with open(args.file, encoding="utf-8") as f:
            docs = json.load(f)
        core = Core(cache_path="/tmp/gama_dsc_cli.db")
        print(_json(core.search(args.query, docs, k=args.k)))
    elif args.cmd == "verify":
        core = Core(cache_path="/tmp/gama_dsc_cli.db")
        print(_json(core.verify(args.answer, args.sources if hasattr(args, "sources") else args.source)))
    elif args.cmd == "cache-stats":
        from .cache import SemanticCache
        print(_json(SemanticCache(args.db or "/tmp/gama_dsc_cache.db").stats()))
    elif args.cmd == "determinism":
        from .nondeterminism import describe
        print(_json(describe()))
    elif args.cmd == "selftest":
        suite = unittest.defaultTestLoader.discover("tests", pattern="test_*.py")
        res = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if res.wasSuccessful() else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
