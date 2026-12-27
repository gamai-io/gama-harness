# -*- coding: utf-8 -*-
"""CACHE_COLD_V1: minimal prompt-cache health telemetry for the P2 agent loop."""
import time


class CacheHealthTracker:
    """Track cache-hit rate per run and emit one event when a warm cache drops sharply."""

    def __init__(self, min_prev=0.5, min_rate=0.3, drop_ratio=0.5):
        self.min_prev = float(min_prev)
        self.min_rate = float(min_rate)
        self.drop_ratio = float(drop_ratio)
        self.last_rate = None
        self.events = []

    def reset(self):
        self.last_rate = None

    def update(self, usage):
        try:
            if not isinstance(usage, dict):
                return None
            prompt = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
            if prompt <= 0:
                return None
            details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
            cached = int(details.get("cached_tokens") or usage.get("cached_tokens")
                         or usage.get("cache_read_input_tokens") or 0)
            cached = max(0, min(prompt, cached))
            rate = cached / float(prompt)
            prev = self.last_rate
            self.last_rate = rate
            if prev is not None and prev >= self.min_prev and rate < self.min_rate and rate <= prev * self.drop_ratio:
                ev = {"type": "cache_cold", "prev_hit_rate": round(prev, 3), "hit_rate": round(rate, 3),
                      "prompt_tokens": prompt, "cached_tokens": cached, "ts": int(time.time())}
                self.events.append(ev)
                return ev
        except Exception:
            return None
        return None
