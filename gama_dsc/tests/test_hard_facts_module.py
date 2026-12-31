"""Offline characterization tests for gama_hard_facts and its harness wrapper."""

import types

import pytest

import gama_hard_facts as m
import gama_harness as g


def make_h(values=None, errors=None):
    values = dict(values or {})
    errors = dict(errors or {})
    calls = []
    logs = []

    def source(name, default):
        def call(sid):
            calls.append((name, sid))
            if name in errors:
                raise errors[name]
            return values.get(name, default)

        return call

    fake_os = types.SimpleNamespace(
        path=types.SimpleNamespace(basename=lambda value: str(value).replace("\\", "/").rsplit("/", 1)[-1])
    )
    h = types.SimpleNamespace(
        _ck_load=source("ck", None),
        _compact_active_work=source("active", {}),
        _contract_get=source("contract", {}),
        _todo_read=source("todo", {"items": []}),
        _working_set=source("working", None),
        log=lambda *args: logs.append(args),
        os=fake_os,
    )
    h.calls = calls
    h.logs = logs
    return h


def test_sid_shapes_are_forwarded_to_every_source_and_empty_is_empty():
    h = make_h()

    for sid in (None, "", "known", "živo-雪"):
        assert m.hard_facts(h, sid) == ""

    assert h.calls == [(name, sid) for sid in (None, "", "known", "živo-雪")
                       for name in ("contract", "todo", "ck", "active", "working")]


def test_all_sections_have_exact_labels_limits_and_file_formatting():
    h = make_h({
        "contract": {
            "limits": [{"what": "budget", "max": 10, "unit": "EUR"}, {"max": 7}],
            "required": ["must-have"],
        },
        "todo": {"items": [{"done": True, "text": "ship"}, {"done": False, "text": "test"}]},
        "ck": {"step": 3, "written": [{"path": "/tmp/a.txt"}, {"path": "dir/b.py"}]},
        "active": {
            "subagents": [{"id": "sub", "role": "review"}],
            "jobs": [{"id": "job", "state": "queued"}],
            "processes": [{"pid": 42, "cmd": "python run", "persistent": True}],
        },
        "working": "WORK",
    })

    assert m.hard_facts(h, "sid") == (
        "limit: budget <= 10 EUR\n"
        "limit: vrijednost <= 7 \n"
        "obavezno: must-have\n"
        "todo[x] ship\n"
        "todo[ ] test\n"
        "checkpoint: korak=3 fajlovi=a.txt, b.py\n"
        "aktivan subagent: sub (review)\n"
        "aktivan background job: job (queued)\n"
        "aktivan proces: pid=42 python run (persistent)\n"
        "WORK"
    )


@pytest.mark.parametrize("source,valid,bad", [
    ("contract", {"limits": [{"what": "x", "max": 1}], "required": ["r"]}, "bad"),
    ("todo", {"items": [{"done": False, "text": "t"}]}, ["bad"]),
    ("ck", {"step": 1, "written": [{"path": "/x/a"}]}, ["bad"]),
    ("active", {"subagents": [{"id": "a"}]}, "bad"),
])
@pytest.mark.parametrize("shape", ["missing", "none", "error", "malformed"])
def test_each_structured_source_failure_is_isolated(source, valid, bad, shape):
    values = {source: valid}
    errors = {}
    if shape == "missing":
        values.pop(source)
    elif shape == "none":
        values[source] = None
    elif shape == "error":
        errors[source] = RuntimeError("source failed")
    else:
        values[source] = bad

    h = make_h(values, errors)
    # A working-set marker proves that a malformed source did not abort the function.
    h._working_set = lambda sid: "survived"
    assert "survived" in m.hard_facts(h, "sid")


@pytest.mark.parametrize("value,expected", [
    ("text", "text"),
    ("", ""),
    (None, ""),
])
def test_working_set_result_shapes(value, expected):
    h = make_h({"working": value})
    assert m.hard_facts(h, "sid") == expected


def test_truthy_list_working_set_shape_fails_at_final_join():
    value = ["list"]
    h = make_h({"working": value})
    with pytest.raises(TypeError, match="sequence item 0"):
        m.hard_facts(h, "sid")


def test_truthy_dict_working_set_shape_is_logged_and_skipped():
    h = make_h({"working": {"unexpected": 1}})
    assert m.hard_facts(h, "sid") == ""
    assert h.logs[0][0].startswith("HARD_FACTS working_set skip:")


def test_working_set_error_logs_warning_and_other_sources_remain():
    h = make_h({"contract": {"required": ["keep"]}}, {"working": ValueError("bad ws")})

    assert m.hard_facts(h, "sid") == "obavezno: keep"
    assert h.logs == [("HARD_FACTS working_set skip: bad ws", "warn")]


def test_per_item_caps_and_duplicate_rows_are_preserved():
    h = make_h({
        "contract": {"limits": [{"what": str(i), "max": i} for i in range(10)],
                     "required": ["r%d" % i for i in range(10)]},
        "todo": {"items": [{"done": False, "text": "t%d" % i} for i in range(8)]},
        "ck": {"step": 0},
        "active": {"subagents": [{"id": "same"}, {"id": "same"}] * 4},
    })
    out = m.hard_facts(h, "sid")

    assert out.count("limit:") == 8
    assert out.count("obavezno:") == 8
    assert out.count("todo[") == 6
    assert out.count("aktivan subagent: same") == 6
    assert "t6" not in out and "9" not in out.split("limit:")[-1]


def test_field_truncation_and_final_output_cap():
    h = make_h({
        "contract": {"limits": [{"what": "w" * 100, "max": 1} for _ in range(8)],
                     "required": ["r" * 150 for _ in range(8)]},
        "todo": {"items": [{"done": False, "text": "t" * 100} for _ in range(6)]},
        "active": {
            "subagents": [{"id": "s" * 40, "role": "q" * 60} for _ in range(6)],
            "jobs": [{"id": "j" * 40, "kind": "k" * 20} for _ in range(6)],
            "processes": [{"pid": i, "cmd": "p" * 50, "persistent": True} for i in range(6)],
        },
        "working": "Z" * 5000,
    })
    out = m.hard_facts(h, "sid")

    assert len(out) == 4000
    assert "limit: " + "w" * 40 in out
    assert "r" * 90 in out and "r" * 91 not in out
    assert "t" * 70 in out and "t" * 71 not in out


def test_harness_wrapper_forwards_live_harness_and_sid(monkeypatch):
    seen = []

    def fake_core(harness, sid):
        seen.append((harness, sid))
        return "wrapped-result"

    monkeypatch.setattr(g, "_hard_facts_core", fake_core)
    assert g._hard_facts("sid-✓") == "wrapped-result"
    assert seen == [(g, "sid-✓")]
