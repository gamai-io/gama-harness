# -*- coding: utf-8 -*-
"""TOKEN_ACCOUNTING_V1: one estimator for budgets and logging.

chars/4 is rough, but better than `len(str())`; if tiktoken is available, use it.
"""
import os


def count(text):
    s = str(text or "")
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(s, disallowed_special=()))
    except Exception:
        return max(1, len(s) // 4)


def messages(messages):
    try:
        return sum(count((m or {}).get("content") if isinstance(m, dict) else str(m)) for m in (messages or []))
    except Exception:
        return 0


def limit(model=""):
    try:
        return int(os.environ.get("GAMA_CTX_TOKENS") or "120000")
    except Exception:
        return 120000


def budget_chars(model=""):
    return int(limit(model) * 0.8 * 4)
