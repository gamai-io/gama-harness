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
        self.samples = 0
        self.prompt_tokens = 0
        self.cached_tokens = 0
        self.max_rate = None

    def reset(self):
        self.last_rate = None

    def summary(self):
        """Cumulative cache-hit stats (OpenCode 2.6.0 live cache-hit-rate parity)."""
        _rate = (self.cached_tokens / float(self.prompt_tokens)) if self.prompt_tokens > 0 else 0.0
        return {"samples": self.samples, "prompt_tokens": self.prompt_tokens,
                "cached_tokens": self.cached_tokens, "hit_rate": round(_rate, 4),
                "last_rate": round(self.last_rate, 4) if self.last_rate is not None else None,
                "cold_events": len(self.events)}

    def update(self, usage):
        try:
            if not isinstance(usage, dict):
                return None
            details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
            cached = int(details.get("cached_tokens") or usage.get("cached_tokens")
                         or usage.get("cache_read_input_tokens") or 0)
            _ptoks = usage.get("prompt_tokens")
            _itoks = int(usage.get("input_tokens") or 0)
            _creation = int(usage.get("cache_creation_input_tokens") or 0)
            if _ptoks is not None:
                prompt = int(_ptoks or 0)
            else:
                # Anthropic usage: input_tokens excludes cache read/creation -> total prompt
                prompt = _itoks + cached + _creation
            if prompt <= 0:
                return None
            cached = max(0, min(prompt, cached))
            rate = cached / float(prompt)
            prev = self.last_rate
            self.last_rate = rate
            self.samples += 1
            self.prompt_tokens += prompt
            self.cached_tokens += cached
            self.max_rate = rate if self.max_rate is None else max(self.max_rate, rate)
            if prev is not None and prev >= self.min_prev and rate < self.min_rate and rate <= prev * self.drop_ratio:
                ev = {"type": "cache_cold", "prev_hit_rate": round(prev, 3), "hit_rate": round(rate, 3),
                      "prompt_tokens": prompt, "cached_tokens": cached, "ts": int(time.time())}
                self.events.append(ev)
                return ev
        except Exception:
            return None
        return None
