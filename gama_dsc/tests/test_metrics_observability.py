"""Prometheus metrics/observability regression tests."""
import re
from pathlib import Path

import gama_harness as g


def test_prometheus_text_format_and_promised_series():
    txt = g._prometheus_text()
    assert txt.endswith("\n")
    metric_re = re.compile(r'^[a-zA-Z_:][a-zA-Z0-9_:]*(\{[^}]*\})? -?[0-9.eE+-]+$')
    names = set()
    for line in txt.splitlines():
        if not line or line.startswith("#"):
            continue
        assert metric_re.match(line), line
        names.add(line.split("{", 1)[0].split(" ", 1)[0])
    for need in ("gama_uptime_seconds", "gama_sessions", "gama_tokens_prompt_total",
                 "gama_cache_hit_tokens_total", "gama_cache_hit_rate",
                 "gama_subagent_calls_total", "gama_subagent_tokens_total",
                 "gama_subagent_cost_usd_total", "gama_byte_cache_model_reject_total",
                 "gama_ocr_fallback_rate"):
        assert need in names, need
    assert "# TYPE gama_cache_hit_rate gauge" in txt
    assert "# TYPE gama_subagent_calls_total counter" in txt


def test_prometheus_dynamic_metrics_have_help_type_and_dedup():
    import gama_metrics as gm
    gm.reset()
    gm.inc("obs.test.counter", 2)
    gm.observe("obs.test.op", 12.5)
    try:
        txt = g._prometheus_text()
        assert "# TYPE gama_counter_obs_test_counter counter" in txt
        assert "gama_counter_obs_test_counter 2" in txt
        assert "# TYPE gama_lat_obs_test_op_p95_ms gauge" in txt
        assert "gama_lat_obs_test_op_p95_ms" in txt
    finally:
        gm.reset()


def test_runs_path_uses_data_dir_and_creates_out(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(g, "_RUNS_FILE", None)
    p = g._runs_path()
    assert p == str(tmp_path / "out" / "runs.jsonl")
    rec = g._run_note({"ok": True, "verified": True, "steps": 1, "engine": "fake"}, sid="s1", source="test")
    assert isinstance(rec, dict)
    assert Path(p).is_file()
    lines = Path(p).read_text(encoding="utf-8").strip().splitlines()
    assert any('"sid": "s1"' in x for x in lines)


def test_metrics_tool_dump_confined_and_reset_requires_confirm(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "DATA_DIR", str(tmp_path))
    (tmp_path / "out").mkdir()
    bad = g._metrics({"action": "dump", "path": str(tmp_path.parent / "evil.json")})
    assert bad.get("ok") is False and "METRICS_PATH_V1" in str(bad.get("err") or "")
    ok = g._metrics({"action": "dump"})
    assert ok.get("ok") is True and str(tmp_path) in str(ok.get("path"))
    ok2 = g._metrics({"action": "dump", "path": "sub/metrics.json"})
    assert ok2.get("ok") is True and str(tmp_path / "out" / "sub") in str(ok2.get("path"))
    bad2 = g._metrics({"action": "dump", "path": "../escape.json"})
    assert bad2.get("ok") is False
    r = g._metrics({"action": "reset"})
    assert r.get("ok") is False and "confirm" in str(r.get("err") or "")
    r2 = g._metrics({"action": "reset", "confirm": True})
    assert r2.get("ok") is True


def test_metrics_content_type_version(monkeypatch):
    # direct HTTP handler check via minimal fake is avoided; verify source constant + _prometheus_text
    src = Path(g.__file__).read_text(encoding="utf-8") + "\n" + (
        Path(g.__file__).resolve().parent / "gama_core" / "web" / "get_impl.py").read_text(encoding="utf-8")
    metrics_src = (Path(g.__file__).resolve().parent / "gama_core" / "runtime" / "metrics_text.py").read_text(encoding="utf-8")
    metrics_action_src = (Path(g.__file__).resolve().parent / "gama_core" / "runtime" / "metrics.py").read_text(encoding="utf-8")
    assert 'text/plain; version=0.0.4; charset=utf-8' in src
    assert 'METRICS_PATH_V1' in metrics_action_src and 'gama_cache_hit_tokens_total' in metrics_src
