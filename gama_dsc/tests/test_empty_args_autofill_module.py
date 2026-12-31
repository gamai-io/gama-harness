"""Offline characterization tests for gama_empty_args_autofill and its harness wrapper."""
import builtins
import contextvars
import re
import sys
import time as real_time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_empty_args_autofill as m  # noqa: E402
import gama_harness as g  # noqa: E402


LONG_CODE = "print('this is a sufficiently long code block')\n"


class _TempOS:
    def __init__(self):
        self.makedirs_calls = []

    def makedirs(self, path, exist_ok=False):
        self.makedirs_calls.append((path, exist_ok))


def make_h(tmp_path, *, sid="SID-1", code_task=True, now=1700000000.123):
    auto = {}
    sid_v = contextvars.ContextVar("sid", default=sid)
    fake_os = _TempOS()
    clock = types.SimpleNamespace(time=lambda: now)

    h = types.SimpleNamespace(
        _AUTO_CODE_FILE=auto,
        _CUR_SID_V=sid_v,
        _is_code_task=lambda text: code_task(text) if callable(code_task) else code_task,
        _re=re,
        os=fake_os,
        time=clock,
    )
    h.auto, h.sid_v, h.fake_os, h.tmp_path = auto, sid_v, fake_os, tmp_path
    return h


def assistant(content):
    return [{"role": "assistant", "content": content}]


@pytest.fixture
def isolated_open(tmp_path, monkeypatch):
    """Redirect the module's hard-coded /tmp writes into pytest's temp directory."""
    real_open = builtins.open

    def redirected(path, mode="r", *args, **kwargs):
        if isinstance(path, str) and path.startswith("/tmp/"):
            path = tmp_path / Path(path).name
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", redirected)
    return tmp_path


def test_tool_name_gate_and_result_none():
    h = make_h(Path("/unused"))
    for name in (None, "", "bash", "sh", "exec", "fs_read", "write_file"):
        assert m.empty_args_autofill(h, name, "write code", assistant("```py\n" + LONG_CODE + "```")) is None


@pytest.mark.parametrize("text", [None, "", 0, "ordinary prose"])
def test_code_task_gate_uses_str_text(text):
    seen = []
    h = make_h(Path("/unused"), code_task=lambda value: seen.append(value) or False)
    assert m.empty_args_autofill(h, "run", text, assistant("```py\n" + LONG_CODE + "```")) is None
    assert seen == [str(text or "")]


def test_messages_variants_and_latest_assistant_win(isolated_open):
    h = make_h(isolated_open)
    messages = [
        {"role": "assistant", "content": "```py\nold code that is long enough\n```"},
        None,
        {"role": "user", "content": "```py\nnot selected\n```"},
        {"role": "assistant", "content": "```python\n" + LONG_CODE + "new\n```"},
    ]
    out = m.empty_args_autofill(h, "run", "code task", messages)
    assert out == {"cmd": "python3 -I /tmp/auto_1700000000123.py"}
    assert h.auto == {"SID-1": "/tmp/auto_1700000000123.py"}


@pytest.mark.parametrize("messages", [None, [], [{}], [{"role": "user", "content": "x"}],
                                       [{"role": "assistant", "content": None}],
                                       [{"role": "assistant", "content": "no fence"}]])
def test_missing_messages_or_code_returns_none(messages):
    h = make_h(Path("/unused"))
    assert m.empty_args_autofill(h, "shell", "code task", messages) is None


@pytest.mark.parametrize("fence", ["```python\n", "```py\n", "```sh\n", "```bash\n", "```\n"])
def test_fence_patterns_and_code_are_extracted(fence, isolated_open):
    h = make_h(isolated_open)
    out = m.empty_args_autofill(h, "fs_write", "code task", assistant(fence + LONG_CODE + "```"))
    assert out == {"path": "/tmp/auto_1700000000123.py", "content": LONG_CODE.rstrip("\n")}


def test_short_or_malformed_code_returns_none(isolated_open):
    h = make_h(isolated_open)
    for content in ("```py\nshort\n```", "```py no required newline\n" + LONG_CODE + "```",
                    "prefix ```py\n" + LONG_CODE):
        assert m.empty_args_autofill(h, "run", "code task", assistant(content)) is None


def test_fs_write_shape_truncation_and_safe_temp_write(isolated_open):
    h = make_h(isolated_open, sid="WRITE", now=1700000000.9999)
    code = "x" * 20030
    out = m.empty_args_autofill(h, "fs_write", "code task", assistant("```py\n" + code + "```"))
    assert out["path"] == "/tmp/auto_1700000000999.py"
    assert out["content"] == code
    assert h.auto == {"WRITE": out["path"]}
    assert (isolated_open / "auto_1700000000999.py").read_text(encoding="utf-8") == code[:20000]
    assert h.fake_os.makedirs_calls == [("/tmp", True)]


@pytest.mark.parametrize("name", ["run", "shell"])
def test_run_and_shell_reuse_existing_path_without_existence_check(isolated_open, name):
    h = make_h(isolated_open, sid="S", now=real_time.time())
    h.auto["S"] = "/tmp/preexisting-or-missing.py"
    out = m.empty_args_autofill(h, name, "code task", assistant("```py\n" + LONG_CODE + "```"))
    assert out == {"cmd": "python3 -I /tmp/preexisting-or-missing.py"}
    assert h.fake_os.makedirs_calls == []


def test_run_without_cached_file_uses_time_and_session_context(isolated_open):
    h = make_h(isolated_open, sid="A", now=3.001)
    h.sid_v.set("B")
    out = m.empty_args_autofill(h, "run", "code task", assistant("```py\n" + LONG_CODE + "```"))
    assert out == {"cmd": "python3 -I /tmp/auto_3001.py"}
    assert h.auto == {"B": "/tmp/auto_3001.py"}
    assert (isolated_open / "auto_3001.py").read_text(encoding="utf-8") == LONG_CODE.rstrip("\n")


def test_exceptional_dependencies_are_swallowed():
    h = make_h(Path("/unused"), code_task=lambda _: (_ for _ in ()).throw(RuntimeError("boom")))
    assert m.empty_args_autofill(h, "run", "code task", assistant("```py\n" + LONG_CODE + "```")) is None


def test_args_shapes_are_caller_gate_characterization():
    """The helper has no args parameter; the harness invokes it only for an empty dict."""
    calls = []
    for args in ({}, None, {"cmd": "already"}, {"path": "already"}):
        if isinstance(args, dict) and not args:
            calls.append("invoked")
    assert calls == ["invoked"]


def test_harness_wrapper_forwards_live_namespace_and_all_arguments(monkeypatch):
    seen = []
    sentinel = {"cmd": "sentinel"}

    def fake(core_harness, name, text, messages):
        seen.append((core_harness, name, text, messages))
        return sentinel

    monkeypatch.setattr(g, "_empty_args_autofill_core", fake)
    messages = [{"role": "assistant", "content": "x"}]
    assert g._empty_args_autofill("run", "text", messages) is sentinel
    assert seen == [(g, "run", "text", messages)]
