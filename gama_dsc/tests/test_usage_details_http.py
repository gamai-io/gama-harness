"""Usage details: by_day aggregation + /usage today_cost/today_tokens/by_day fields."""
import json
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def usage_server(tmp_path, monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(g, "_USAGE_FILE", {
        "off": 0, "size": 0, "by_model": {}, "by_sid": {}, "by_day": {},
        "cost_usd": 0.0, "lines": 0, "prompt_tokens": 0,
        "completion_tokens": 0, "cache_hit_tokens": 0})
    out = tmp_path / "out"
    out.mkdir()
    now = int(time.time())
    rows = [
        {"ts": now, "request_id": "r1", "sid": "sid-a", "model": "deepseek-chat",
         "prompt_tokens": 100, "completion_tokens": 50, "cache_hit_tokens": 20, "cost_usd": 0.01},
        {"ts": now - 86400, "request_id": "r2", "sid": "sid-b", "model": "gpt-4o-mini",
         "prompt_tokens": 200, "completion_tokens": 100, "cache_hit_tokens": 0, "cost_usd": 0.02},
        {"ts": now, "request_id": "r3", "sid": "sid-a", "model": "deepseek-chat",
         "prompt_tokens": 50, "completion_tokens": 25, "cache_hit_tokens": 5, "cost_usd": 0.005},
    ]
    (out / "usage.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)


def test_usage_file_agg_by_day_and_model(usage_server):
    agg = g._usage_file_agg()
    assert agg["lines"] == 3
    today = time.strftime("%Y-%m-%d")
    yday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
    bd = agg["by_day"]
    assert set(bd) == {today, yday}
    assert bd[today]["llm_calls"] == 2
    assert bd[today]["prompt_tokens"] == 150 and bd[today]["completion_tokens"] == 75
    assert bd[today]["cache_hit_tokens"] == 25
    assert bd[today]["cost_usd"] == pytest.approx(0.015)
    assert bd[yday]["llm_calls"] == 1 and bd[yday]["cost_usd"] == pytest.approx(0.02)
    assert agg["by_model"]["deepseek-chat"]["llm_calls"] == 2
    assert agg["by_sid"]["sid-a"]["llm_calls"] == 2
    assert agg["by_sid"]["sid-b"]["prompt_tokens"] == 200


def test_usage_http_includes_today_and_breakdowns(usage_server):
    port = usage_server
    req = urllib.request.Request("http://127.0.0.1:%d/usage?sid=sid-a" % port,
                                 headers={"X-Token": "tok"})
    with urllib.request.urlopen(req, timeout=10) as r:
        out = json.loads(r.read().decode("utf-8"))
    assert out.get("ok") is True
    u = out.get("usage") or {}
    assert u["cost_usd"] == pytest.approx(0.035)
    assert u["today_cost_usd"] == pytest.approx(0.015)
    assert u["today_calls"] == 2
    assert u["today_tokens"] == 225
    assert u["today_date"] == time.strftime("%Y-%m-%d")
    assert len(u["by_day"]) == 2
    m = u["by_model"]["deepseek-chat"]
    assert m["prompt_tokens"] == 150 and m["completion_tokens"] == 75 and m["cache_hit_tokens"] == 25
    assert u["by_sid"]["sid-a"]["cost_usd"] == pytest.approx(0.015)
    assert u["total_tokens"] == 525
    assert u["prompt_tokens"] == 350 and u["completion_tokens"] == 175


def test_usage_file_agg_rotation_same_size_new_inode(usage_server):
    import os
    from pathlib import Path
    p = Path(g._data_root()) / "out" / "usage.jsonl"
    old = g._usage_file_agg()
    assert old["lines"] == 3
    raw = p.read_text(encoding="utf-8")
    # same-size replacement with new inode and different costs
    new_raw = raw.replace('"cost_usd": 0.01', '"cost_usd": 0.03').replace('"cost_usd": 0.02', '"cost_usd": 0.04')
    assert len(new_raw.encode()) == len(raw.encode())
    tmp = p.with_suffix(".new")
    tmp.write_text(new_raw, encoding="utf-8")
    os.replace(tmp, p)  # new inode, same size
    new = g._usage_file_agg()
    assert new["lines"] == 3
    assert new["cost_usd"] == pytest.approx(0.03 + 0.04 + 0.005)
    today = time.strftime("%Y-%m-%d")
    assert new["by_day"][today]["cost_usd"] == pytest.approx(0.035)


def test_usage_file_agg_absurd_ts_does_not_drop_rows(usage_server):
    import os
    from pathlib import Path
    p = Path(g._data_root()) / "out" / "usage.jsonl"
    g._usage_file_agg()
    extra = {"ts": 999999999999999, "request_id": "rx", "sid": "sid-x", "model": "m-x",
             "prompt_tokens": 10, "completion_tokens": 5, "cache_hit_tokens": 0, "cost_usd": 0.07}
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(extra) + "\n")
    agg = g._usage_file_agg()
    assert agg["lines"] == 4
    assert agg["cost_usd"] == pytest.approx(0.035 + 0.07)
    assert agg["by_day"]["unknown"]["llm_calls"] == 1
