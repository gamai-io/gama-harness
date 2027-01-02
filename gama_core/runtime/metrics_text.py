"""Prometheus metrics text renderer extracted from gama_harness (PROM_METRICS_V1)."""
from __future__ import annotations
import threading
import time


def prometheus_text(boot_ts=None, sessions_len=0, active_requests=0, stream_subs=0, sc_snapshot=None, token_values=None, trunc_stats=None, ec_stats=None):
    """PROM_METRICS_V1 (2026-11-10): metrics in Prometheus text format (no network)."""
    def _pn(name):
        _s = "".join(c if (c.isalnum() or c == "_") else "_" for c in str(name or ""))
        if not _s:
            _s = "unnamed"
        if not (_s[0].isalpha() or _s[0] == "_"):
            _s = "_" + _s
        return _s
    _b0 = boot_ts
    _uptime = int(time.time() - _b0) if _b0 else 0
    _sess = int(sessions_len or 0)
    _active = int(active_requests or 0)
    _subs = int(stream_subs or 0)
    _lines = [
        "# HELP gama_uptime_seconds Harness uptime in seconds.",
        "# TYPE gama_uptime_seconds gauge",
        "gama_uptime_seconds %d" % int(_uptime),
        "# HELP gama_sessions Broj sesija u memoriji.",
        "# TYPE gama_sessions gauge",
        "gama_sessions %d" % int(_sess),
        "# HELP gama_active_requests Broj zahtjeva u toku.",
        "# TYPE gama_active_requests gauge",
        "gama_active_requests %d" % int(_active),
        "# HELP gama_stream_subs Broj aktivnih SSE pretplata.",
        "# TYPE gama_stream_subs gauge",
        "gama_stream_subs %d" % int(_subs),
    ]
    # CRITICAL_METRICS_FAST_V1 (2026-11-11): snapshot max 0.5s; the rest of the metrics is a pure local snapshot.
    _snap = {}
    try:
        import gama_metrics as _mt
        _mt_box = {}

        def _mt_work():
            try:
                _mt_box["s"] = _mt.snapshot() or {}
            except Exception:
                pass

        _mtt = threading.Thread(target=_mt_work, daemon=True)
        _mtt.start()
        _mtt.join(0.5)
        _snap = _mt_box.get("s") or {}
    except Exception:
        _snap = {}
    try:
        _seen_dyn = set()
        for _k in sorted((_snap.get("counters") or {}).keys()):
            try:
                _mn = "gama_counter_%s" % _pn(_k)
                if _mn in _seen_dyn:
                    continue
                _seen_dyn.add(_mn)
                _lines.append("# HELP %s GAMA application counter." % _mn)
                _lines.append("# TYPE %s counter" % _mn)
                _lines.append("%s %d" % (_mn, int(_snap["counters"][_k])))
            except Exception:
                continue
        for _k in sorted((_snap.get("lat") or {}).keys()):
            _v = (_snap["lat"][_k] or {}).get("p95_ms")
            if _v is None:
                continue
            try:
                _mn = "gama_lat_%s_p95_ms" % _pn(_k)
                if _mn in _seen_dyn:
                    continue
                _seen_dyn.add(_mn)
                _lines.append("# HELP %s GAMA application latency p95 in ms." % _mn)
                _lines.append("# TYPE %s gauge" % _mn)
                _lines.append("%s %.3f" % (_mn, float(_v)))
            except Exception:
                continue
    except Exception:
        pass
    try:  # STRUCTURED_SHORTCIRCUIT_V1 metrika
        _scm = (sc_snapshot() if sc_snapshot else {})
        _lines += [
            "# HELP gama_shortcircuits_total Deterministic short-circuits (0 LLM tokens).",
            "# TYPE gama_shortcircuits_total counter",
            "gama_shortcircuits_total %d" % int(_scm.get("shortcircuits") or 0),
            "# HELP gama_shortcircuit_saved_tokens_est_total Estimated tokens saved.",
            "# TYPE gama_shortcircuit_saved_tokens_est_total counter",
            "gama_shortcircuit_saved_tokens_est_total %d" % int(_scm.get("saved_tokens_est") or 0),
        ]
        for _pk, _pv in sorted((_scm.get("by_pattern") or {}).items()):
            _lines.append("gama_shortcircuit_pattern_total{pattern=\"%s\"} %d" % (
                _pn(_pk), int(_pv or 0)))
    except Exception:
        pass
    try:  # OCR_ROUTER_V1 metrika
        import gama_ocr_router as _ORm
        _om = _ORm.stats()
        _lines += [
            "# HELP gama_ocr_calls_total OCR router pozivi.",
            "# TYPE gama_ocr_calls_total counter",
            "gama_ocr_calls_total %d" % int(_om.get("calls", 0)),
            "# HELP gama_ocr_fallback_total OCR->VLM fallback.",
            "# TYPE gama_ocr_fallback_total counter",
            "gama_ocr_fallback_total %d" % int(_om.get("fallback", 0)),
            "# HELP gama_ocr_vlm_fail_total Fallback pokusaji bez VLM teksta.",
            "# TYPE gama_ocr_vlm_fail_total counter",
            "gama_ocr_vlm_fail_total %d" % int(_om.get("vlm_fail", 0)),
            "# HELP gama_ocr_ms_sum Ukupno ms OCR faze.",
            "# TYPE gama_ocr_ms_sum counter",
            "gama_ocr_ms_sum %d" % int(_om.get("ocr_ms", 0)),
        ]
    except Exception:
        pass
    try:  # BYTE_CACHE_V2 metric (entries/live are persistent; runtime resets on restart)
        import gama_byte_cache as _BCm
        _bm = _BCm.stats()
        _br = _bm.get("runtime") or {}
        _lines += [
            "# HELP gama_byte_cache_entries Broj alias zapisa u bazi.",
            "# TYPE gama_byte_cache_entries gauge",
            "gama_byte_cache_entries %d" % int(_bm.get("entries", 0)),
            "# HELP gama_byte_cache_live Zivi alias zapisi (u TTL-u).",
            "# TYPE gama_byte_cache_live gauge",
            "gama_byte_cache_live %d" % int(_bm.get("live", 0)),
            "# HELP gama_byte_cache_lookups_total Alias lookupi (runtime).",
            "# TYPE gama_byte_cache_lookups_total counter",
            "gama_byte_cache_lookups_total %d" % int(_br.get("lookups", 0)),
            "# HELP gama_byte_cache_hits_total Alias pogodci (runtime).",
            "# TYPE gama_byte_cache_hits_total counter",
            "gama_byte_cache_hits_total %d" % int(_br.get("hits", 0)),
        ]
    except Exception:
        pass
    try:  # TOKEN_LEDGER_V1 metrika (stvarno mjerenje: prompt/completion/saved)
        _tv = (token_values() if token_values else {})
        _lines += [
            "# HELP gama_tokens_saved_total Stvarno ustupljeni tokeni (schema skracivanje + short-circuit).",
            "# TYPE gama_tokens_saved_total counter",
            "gama_tokens_saved_total %d" % int(_tv.get("gama_tokens_saved_total") or 0),
            "# HELP gama_tool_trunc_tokens_saved_est Procijenjeni tokeni ustupljeni skracivanjem tool rezultata.",
            "# TYPE gama_tool_trunc_tokens_saved_est counter",
            "gama_tool_trunc_tokens_saved_est %d" % int((trunc_stats or {}).get("tokens_saved_est") or 0),
            "# HELP gama_tool_trunc_calls Broj skracenih tool rezultata.",
            "# TYPE gama_tool_trunc_calls counter",
            "gama_tool_trunc_calls %d" % int((trunc_stats or {}).get("calls") or 0),
            "# HELP gama_exact_cache_lookups Broj provjera exact kesa (ingress, ukljucujuci sa alatima).",
            "# TYPE gama_exact_cache_lookups counter",
            "gama_exact_cache_lookups %d" % int(((ec_stats or {}) or {}).get("lookups") or 0),
            "# HELP gama_exact_cache_hits Pogodci exact kesa.",
            "# TYPE gama_exact_cache_hits counter",
            "gama_exact_cache_hits %d" % int(((ec_stats or {}) or {}).get("hits") or 0),
            "# HELP gama_tokens_prompt_total Stvarni prompt tokeni iz LLM usage.",
            "# TYPE gama_tokens_prompt_total counter",
            "gama_tokens_prompt_total %d" % int(_tv.get("gama_tokens_prompt_total") or 0),
            "# HELP gama_tokens_completion_total Stvarni completion tokeni iz LLM usage.",
            "# TYPE gama_tokens_completion_total counter",
            "gama_tokens_completion_total %d" % int(_tv.get("gama_tokens_completion_total") or 0),
            "# HELP gama_schema_tokens_avg Prosjecni broj tokena stvarno poslanih sema.",
            "# TYPE gama_schema_tokens_avg gauge",
            "gama_schema_tokens_avg %.3f" % float(_tv.get("gama_schema_tokens_avg") or 0.0),
            "# HELP gama_cache_hits_total LLM pozivi sa prompt-cache hitom.",
            "# TYPE gama_cache_hits_total counter",
            "gama_cache_hits_total %d" % int(_tv.get("gama_cache_hits_total") or 0),
            "# HELP gama_tokens_saved_pct Usteda u odnosu na (saved+prompt).",
            "# TYPE gama_tokens_saved_pct gauge",
            "gama_tokens_saved_pct %.3f" % float(_tv.get("gama_tokens_saved_pct") or 0.0),
            "# HELP gama_cache_hit_tokens_total Prompt tokeni koji su bili cache hit.",
            "# TYPE gama_cache_hit_tokens_total counter",
            "gama_cache_hit_tokens_total %d" % int(_tv.get("gama_cache_hit_tokens_total") or 0),
            "# HELP gama_cache_hit_rate Udio prompt tokena koji su cache hit.",
            "# TYPE gama_cache_hit_rate gauge",
            "gama_cache_hit_rate %.4f" % float(_tv.get("gama_cache_hit_rate") or 0.0),
            "# HELP gama_cache_read_tokens_total Prompt tokeni procitani iz provider prompt kesa.",
            "# TYPE gama_cache_read_tokens_total counter",
            "gama_cache_read_tokens_total %d" % int(_tv.get("gama_cache_read_tokens_total") or 0),
            "# HELP gama_cache_creation_tokens_total Prompt tokeni upisani u provider prompt kes.",
            "# TYPE gama_cache_creation_tokens_total counter",
            "gama_cache_creation_tokens_total %d" % int(_tv.get("gama_cache_creation_tokens_total") or 0),
            "# HELP gama_prompt_cache_hit_pct Procenat prompt tokena koji su cache hit.",
            "# TYPE gama_prompt_cache_hit_pct gauge",
            "gama_prompt_cache_hit_pct %.3f" % float(_tv.get("gama_prompt_cache_hit_pct") or 0.0),
            "# HELP gama_subagent_calls_total Broj subagent poziva.",
            "# TYPE gama_subagent_calls_total counter",
            "gama_subagent_calls_total %d" % int(_tv.get("gama_subagent_calls_total") or 0),
            "# HELP gama_subagent_tokens_total Tokeni potroseni kroz subagente.",
            "# TYPE gama_subagent_tokens_total counter",
            "gama_subagent_tokens_total %d" % int(_tv.get("gama_subagent_tokens_total") or 0),
            "# HELP gama_subagent_cost_usd_total Procijenjeni trosak subagenata u USD.",
            "# TYPE gama_subagent_cost_usd_total counter",
            "gama_subagent_cost_usd_total %.6f" % float(_tv.get("gama_subagent_cost_usd_total") or 0.0),
            "# HELP gama_byte_cache_model_reject_total Byte-cache odbijeni zbog modela.",
            "# TYPE gama_byte_cache_model_reject_total counter",
            "gama_byte_cache_model_reject_total %d" % int(_tv.get("gama_byte_cache_model_reject_total") or 0),
            "# HELP gama_ocr_fallback_rate Udio OCR fallback poziva.",
            "# TYPE gama_ocr_fallback_rate gauge",
            "gama_ocr_fallback_rate %.4f" % float(_tv.get("gama_ocr_fallback_rate") or 0.0),
        ]
    except Exception:
        pass
    return "\n".join(_lines) + "\n"
