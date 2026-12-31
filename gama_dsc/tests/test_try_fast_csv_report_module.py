"""Offline characterization tests for gama_try_fast_csv_report and its wrapper."""
import builtins
import os as real_os
import re as real_re
import sys
import time as real_time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_try_fast_csv_report as mod  # noqa: E402
import gama_harness as g  # noqa: E402


def make_h(off=False, **over):
    ns = dict(
        _fastpath_off=lambda: off,
        _re=real_re,
        os=real_os,
        time=real_time,
    )
    ns.update(over)
    return types.SimpleNamespace(**ns)


def write_csv(tmp_path, body, name="input.csv"):
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


def request(csv_path, output_path, extra=""):
    return "Please report amount paid rows from %s to %s %s" % (
        csv_path,
        output_path,
        extra,
    )


def test_fastpath_off_returns_none_without_using_other_dependencies(tmp_path):
    csv_path = write_csv(tmp_path, "amount,status\n1,paid\n")
    output = tmp_path / "out.md"

    def boom():
        raise AssertionError("gate must run first")

    h = make_h(off=True, _re=types.SimpleNamespace(findall=boom), os=boom, time=boom)
    assert mod.try_fast_csv_report(h, request(csv_path, output)) is None
    assert not output.exists()


def test_intent_positive_variants_and_unicode_redova(tmp_path):
    csv_path = write_csv(tmp_path, "amount,status\n1,paid\n")
    for words in ("amount paid rows", "AMOUNT and PAID redova", "amount paid ROWS"):
        output = tmp_path / (words.replace(" ", "_") + ".md")
        text = "%s report %s %s" % (words, csv_path, output)
        assert mod.try_fast_csv_report(make_h(), text)["ok"] is True


@pytest.mark.parametrize(
    "text",
    [
        "hello",
        "report amount paid rows",
        "report paid rows /tmp/input.csv /tmp/out.md",
        "report amount rows /tmp/input.csv /tmp/out.md",
        "report amount paid /tmp/input.csv /tmp/out.md",
        "report amount paid redova /tmp/input.txt /tmp/out.md",
    ],
)
def test_negative_intent_or_path_patterns_return_none(text):
    assert mod.try_fast_csv_report(make_h(), text) is None


def test_text_limit_and_none_coercion_return_none(tmp_path):
    csv_path = write_csv(tmp_path, "amount,status\n1,paid\n")
    output = tmp_path / "out.md"
    base = request(csv_path, output)
    assert mod.try_fast_csv_report(make_h(), base + "x" * (801 - len(base))) is None
    assert mod.try_fast_csv_report(make_h(), None) is None


def test_first_csv_and_output_paths_are_selected(tmp_path):
    first_csv = write_csv(tmp_path, "amount,status\n2,paid\n", "first.csv")
    second_csv = write_csv(tmp_path, "amount,status\n99,paid\n", "second.csv")
    first_output = tmp_path / "nested" / "first.md"
    second_output = tmp_path / "second.txt"

    text = request(first_csv, first_output, "also %s to %s" % (second_csv, second_output))
    result = mod.try_fast_csv_report(make_h(), text)
    assert result["file"] == str(first_output)
    assert first_output.read_text(encoding="utf-8") == "rows=1\ntotal=2.00\npaid=1\n"
    assert not second_output.exists()


def test_result_shape_summary_and_deterministic_ms(tmp_path):
    csv_path = write_csv(
        tmp_path,
        " Amount , Status \n1,paid\n2,PAID\n3,unpaid\n4,paid\n",
    )
    output = tmp_path / "report.md"
    clock = iter((10.0, 10.125))
    h = make_h(time=types.SimpleNamespace(time=lambda: next(clock)))

    result = mod.try_fast_csv_report(h, request(csv_path, output))

    assert set(result) == {"ok", "say", "steps", "engine", "fastpath", "file", "ms"}
    assert result["ok"] is True
    assert result["steps"] == 1
    assert result["engine"] == "fast"
    assert result["fastpath"] == "csv_report"
    assert result["file"] == str(output)
    assert result["ms"] == 125
    assert result["say"] == "rows=4\ntotal=10.00\npaid=3"
    assert output.read_text(encoding="utf-8") == "rows=4\ntotal=10.00\npaid=3\n"


def test_invalid_amount_is_ignored_and_decimal_comma_is_supported(tmp_path):
    csv_path = write_csv(tmp_path, "amount,status\n1,paid\nnot-a-number,paid\n2,unpaid\n1,PAID\n")
    output = tmp_path / "report.txt"
    result = mod.try_fast_csv_report(make_h(), request(csv_path, output))
    assert result["say"] == "rows=4\ntotal=4.00\npaid=3"


@pytest.mark.parametrize(
    "body",
    [
        "status\npaid\n",
        "amount\n1\n",
        "not,a,usable,csv\n",
    ],
)
def test_missing_required_columns_or_bad_csv_return_none(tmp_path, body):
    csv_path = write_csv(tmp_path, body)
    output = tmp_path / "report.md"
    assert mod.try_fast_csv_report(make_h(), request(csv_path, output)) is None
    assert not output.exists()


def test_missing_file_returns_none(tmp_path):
    csv_path = tmp_path / "missing.csv"
    output = tmp_path / "report.md"
    assert mod.try_fast_csv_report(make_h(), request(csv_path, output)) is None


def test_unreadable_csv_returns_none(tmp_path, monkeypatch):
    csv_path = write_csv(tmp_path, "amount,status\n1,paid\n")
    output = tmp_path / "report.md"
    real_open = builtins.open

    def unreadable(path, *args, **kwargs):
        if str(path) == str(csv_path):
            raise PermissionError("denied")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", unreadable)
    assert mod.try_fast_csv_report(make_h(), request(csv_path, output)) is None
    assert not output.exists()


def test_bad_encoding_csv_returns_none(tmp_path):
    csv_path = tmp_path / "bad.csv"
    csv_path.write_bytes(b"amount,status\n\xff,paid\n")
    output = tmp_path / "report.md"
    assert mod.try_fast_csv_report(make_h(), request(csv_path, output)) is None


def test_wrapper_forwards_text_and_harness(monkeypatch):
    if getattr(g.try_fast_csv_report, "__name__", "") != "try_fast_csv_report":
        pytest.skip("external profile overrides try_fast_csv_report wrapper")
    seen = {}

    def fake(harness, text):
        seen.update(harness=harness, text=text)
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "try_fast_csv_report_core", fake)
    assert g.try_fast_csv_report("forward this") == {"ok": True, "sentinel": 1}
    assert seen == {"harness": g, "text": "forward this"}
