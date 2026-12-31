"""Offline characterization tests for gama_phase_tick.phase_tick and its harness wrapper."""
import inspect
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_phase_tick as m  # noqa: E402
import gama_harness as g  # noqa: E402

HINTS = {
    "PLAN": (
        "FAZA: PLAN. Ne mijenjaj kod. 1) U 2 linije: ocekivano vs stvarno ponasanje. "
        "2) Napisi 2 moguca korijena sa `fajl:linija` i kako ces ih provjeriti. 3) Tek onda citaj."
    ),
    "LOCATE": (
        "FAZA: LOCATE. Citaj ciljni fajl i NJEGOVE TESTOVE (grep ime funkcije -> fs_read oko pogotka). "
        "Kada znas tacnu funkciju i liniju, predji na izmjenu."
    ),
    "EDIT": (
        "FAZA: EDIT. Minimalna izmjena u funkciji koju si nasao (ne u frame-u gdje pukne). "
        "Ne diraj testove. Odmah poslije izmjene pokreni VIDLJIVE testove modula."
    ),
    "VERIFY": (
        "FAZA: VERIFY. Testovi su zeleni — provjeri da ponasanje iz issue-a stvarno radi "
        "(npr. mali repro), pa zavrsi sa tacnim fajlom:linija i rc=0."
    ),
    "REPAIR": (
        "FAZA: REPAIR. Test je crven. Ne ponavljaj istu izmjenu: procitaj assert, nadji odakle "
        "dolazi pogresna vrijednost, promijeni pristup ako je potrebno."
    ),
}

READ_TOOLS = ("fs_read", "fs_grep", "fs_glob", "read_range")


class _Clock:
    def __init__(self, values=1700000000.5):
        self._values = values
        self.calls = 0

    def time(self):
        self.calls += 1
        if callable(self._values):
            return self._values(self.calls)
        if isinstance(self._values, list):
            return self._values[min(self.calls - 1, len(self._values) - 1)]
        return self._values


def make_harness(
    *,
    state=None,
    write_idx=-1,
    loop_state=(-1, None, ""),
    re_obj=re,
    clock=None,
):
    state = {} if state is None else state
    clock = _Clock() if clock is None else clock
    calls = []
    write_calls = []
    loop_calls = []

    def last_write_idx(traj):
        write_calls.append(traj)
        calls.append(("write", traj))
        return write_idx(traj) if callable(write_idx) else write_idx

    def repo_loop_state(traj):
        loop_calls.append(traj)
        calls.append(("loop", traj))
        return loop_state(traj) if callable(loop_state) else loop_state

    h = types.SimpleNamespace(
        _PHASE_STATE=state,
        _last_write_idx=last_write_idx,
        _re=re_obj,
        _repo_loop_state=repo_loop_state,
        time=clock,
    )
    h.state = state
    h.calls = calls
    h.write_calls = write_calls
    h.loop_calls = loop_calls
    h.clock = clock
    return h


# --- phase definitions and write/test gating ---------------------------------


def test_plan_when_no_write_and_no_reads():
    h = make_harness(write_idx=-1, loop_state=(-1, 0, "green"))
    assert m.phase_tick(h, "s1", None) == ("PLAN", HINTS["PLAN"])
    assert h.state["s1"] == {"phase": "PLAN", "ts": 1700000000.5}


def test_locate_when_reads_without_writes():
    for tool in READ_TOOLS:
        h = make_harness(write_idx=-1, loop_state=(-1, None, ""))
        out = m.phase_tick(h, "s", [{"tool": tool}])
        assert out == ("LOCATE", HINTS["LOCATE"])
        assert h.state["s"]["phase"] == "LOCATE"


@pytest.mark.parametrize(
    "write_idx,loop_state",
    [
        (0, (-1, 0, "")),
        (0, (-5, 0, "")),
        (5, (-1, 0, "")),
        (5, (0, 0, "")),
        (5, (4, 0, "")),
        (3, (2, 1, "1 failed")),
    ],
)
def test_edit_when_write_after_or_no_test(write_idx, loop_state):
    h = make_harness(write_idx=write_idx, loop_state=loop_state)
    assert m.phase_tick(h, "s", [{"tool": "fs_write"}]) == ("EDIT", HINTS["EDIT"])
    assert h.state["s"]["phase"] == "EDIT"


@pytest.mark.parametrize("rc", [0, None, False, 0.0])
@pytest.mark.parametrize(
    "write_idx,test_idx",
    [(0, 0), (5, 5), (5, 9), (12, 99)],
)
def test_verify_when_test_at_or_after_write_and_green(rc, write_idx, test_idx):
    h = make_harness(write_idx=write_idx, loop_state=(test_idx, rc, "5 passed"))
    assert m.phase_tick(h, "s", [{"tool": "fs_edit"}]) == ("VERIFY", HINTS["VERIFY"])
    assert h.state["s"]["phase"] == "VERIFY"


@pytest.mark.parametrize("rc", [1, -1, True, "0", "", "1", 2.5])
def test_repair_on_non_green_return_code(rc):
    h = make_harness(write_idx=2, loop_state=(3, rc, "all good"))
    assert m.phase_tick(h, "s", []) == ("REPAIR", HINTS["REPAIR"])
    assert h.state["s"]["phase"] == "REPAIR"


@pytest.mark.parametrize(
    "tail",
    [
        "1 failed",
        "10 failed",
        "FAILED",
        "Failed: something",
        "error",
        "ERROR: boom",
        "Traceback (most recent call last):",
        "traceback\n  file x",
        "2 failed, 3 passed",
        "FAILED tests/test_x.py::test_a - AssertionError",
        "neka greška error u tekstu",
    ],
)
def test_repair_on_failure_words_in_tail(tail):
    h = make_harness(write_idx=2, loop_state=(3, 0, tail))
    assert m.phase_tick(h, "s", []) == ("REPAIR", HINTS["REPAIR"])


@pytest.mark.parametrize(
    "tail",
    [
        "5 passed",
        "all good",
        "no errors",
        "failure is not an option",
        "terror",
        "1 failedx",
        "tracebackx",
        "FAILEDx",
        "errors",
        "error_free",
        "",
        "čšž ✅ passed",
    ],
)
def test_verify_on_clean_or_nonmatching_tail(tail):
    h = make_harness(write_idx=2, loop_state=(3, 0, tail))
    assert m.phase_tick(h, "s", []) == ("VERIFY", HINTS["VERIFY"])


def test_repair_when_rc_is_none_but_tail_has_error():
    h = make_harness(write_idx=1, loop_state=(1, None, "one error occurred"))
    assert m.phase_tick(h, "s", []) == ("REPAIR", HINTS["REPAIR"])


def test_write_index_negative_values_all_mean_no_write():
    for w in (-1, -2, -99):
        h = make_harness(write_idx=w, loop_state=(10, 1, "error"))
        assert m.phase_tick(h, "s", []) == ("PLAN", HINTS["PLAN"])
        h2 = make_harness(write_idx=w, loop_state=(10, 1, "error"))
        assert m.phase_tick(h2, "s2", [{"tool": "fs_grep"}]) == ("LOCATE", HINTS["LOCATE"])


def test_write_gate_ignores_read_count_and_test_index_before_write():
    traj = [{"tool": "fs_read"}, {"tool": "fs_grep"}, {"tool": "fs_write"}]
    h = make_harness(write_idx=2, loop_state=(1, 1, "error"))
    assert m.phase_tick(h, "s", traj) == ("EDIT", HINTS["EDIT"])


# --- read detection / traj normalization -------------------------------------


def test_read_detection_accepts_only_exact_tool_strings_in_dict_entries():
    noisy = [
        None,
        "fs_read",
        5,
        ["fs_read"],
        {},
        {"tool": None},
        {"tool": 123},
        {"tool": "fs_write"},
        {"tool": "FS_READ"},
        {"tool": "fs_read "},
        {"tool": ["fs_read"]},
        {"tool": "čšž"},
        {"args": {"tool": "fs_read"}},
    ]
    h = make_harness(write_idx=-1, loop_state=(-1, None, ""))
    assert m.phase_tick(h, "no-reads", noisy) == ("PLAN", HINTS["PLAN"])
    for tool in READ_TOOLS:
        h2 = make_harness(write_idx=-1, loop_state=(-1, None, ""))
        assert m.phase_tick(h2, "read", noisy + [{"tool": tool}]) == ("LOCATE", HINTS["LOCATE"])


@pytest.mark.parametrize("traj", [None, [], {}, "", (), 0, False])
def test_falsy_traj_is_normalized_to_fresh_empty_list(traj):
    h = make_harness(write_idx=-1, loop_state=(-1, None, ""))
    assert m.phase_tick(h, "s", traj) == ("PLAN", HINTS["PLAN"])
    assert h.write_calls == [[]]
    assert h.loop_calls == [[]]
    assert h.write_calls[0] is h.loop_calls[0]
    assert h.write_calls[0] is not traj


@pytest.mark.parametrize(
    "traj",
    [
        [{"tool": "fs_read"}],
        {"tool": "fs_read"},
        "fs_read",
        ("fs_read",),
        {"tool": "čšž-😀"},
    ],
)
def test_truthy_traj_is_passed_through_to_both_dependencies(traj):
    h = make_harness(write_idx=-1, loop_state=(-1, None, ""))
    expected = ("LOCATE", HINTS["LOCATE"]) if traj == [{"tool": "fs_read"}] else ("PLAN", HINTS["PLAN"])
    assert m.phase_tick(h, "s", traj) == expected
    assert h.write_calls == [traj]
    assert h.loop_calls == [traj]
    assert h.write_calls[0] is traj
    assert h.loop_calls[0] is traj


def test_dependency_call_order_is_write_then_repo_loop_state():
    h = make_harness(write_idx=-1, loop_state=(-1, None, ""))
    m.phase_tick(h, "s", [])
    assert [kind for kind, _ in h.calls] == ["write", "loop"]


# --- sid / text variants -----------------------------------------------------


@pytest.mark.parametrize("sid,key", [(None, ""), ("", ""), (0, ""), (False, ""), ([], ""), ({}, ""), ((), "")])
def test_falsy_sid_variants_use_empty_string_key(sid, key):
    h = make_harness()
    assert m.phase_tick(h, sid, []) == ("PLAN", HINTS["PLAN"])
    assert list(h.state) == [key]


@pytest.mark.parametrize(
    "sid,key",
    [
        ("sid-1", "sid-1"),
        ("čšž-ж-😀", "čšž-ж-😀"),
        (123, "123"),
        (0.5, "0.5"),
        ({"k": "č"}, "{'k': 'č'}"),
        (["é"], "['é']"),
        (("x",), "('x',)"),
        (True, "True"),
    ],
)
def test_nonfalsy_sid_variants_are_stringified(sid, key):
    h = make_harness()
    assert m.phase_tick(h, sid, []) == ("PLAN", HINTS["PLAN"])
    assert list(h.state) == [key]
    assert h.state[key]["phase"] == "PLAN"


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "definition",
        "bugfix",
        "verify",
        "popravi grešku: definicija ✅",
        {"a": 1},
        ["x"],
        0,
        False,
        b"bytes",
    ],
)
def test_text_variants_do_not_affect_phase_or_state(text):
    base = make_harness(write_idx=1, loop_state=(2, 0, "5 passed"))
    variant = make_harness(write_idx=1, loop_state=(2, 0, "5 passed"))
    assert m.phase_tick(base, "sid", [{"tool": "fs_read"}]) == (
        m.phase_tick(variant, "sid", [{"tool": "fs_read"}], text)
    )
    assert base.state == variant.state


def test_text_is_unused_even_for_hostile_objects_and_keyword_call():
    class HostileText:
        def __str__(self):
            raise RuntimeError("str should not be called")

        def __bool__(self):
            raise RuntimeError("bool should not be called")

        def __repr__(self):
            raise RuntimeError("repr should not be called")

    hostile = HostileText()
    h1 = make_harness()
    h2 = make_harness()
    assert m.phase_tick(h1, "s", [], hostile) == ("PLAN", HINTS["PLAN"])
    assert m.phase_tick(h2, "s", [], text=hostile) == ("PLAN", HINTS["PLAN"])
    assert h1.state == h2.state
    assert inspect.signature(m.phase_tick).parameters["text"].default == ""


# --- state dict / transitions / time ----------------------------------------


def test_same_sid_emits_hint_only_on_phase_change_and_always_updates_ts():
    times = [10.0, 20.5, 30.25, 40.0, 50.75, 60.0]
    clock = _Clock(times)
    h = make_harness(clock=clock)

    assert m.phase_tick(h, "s", []) == ("PLAN", HINTS["PLAN"])
    assert h.state["s"] == {"phase": "PLAN", "ts": 10.0}
    assert m.phase_tick(h, "s", []) == ("PLAN", "")
    assert h.state["s"] == {"phase": "PLAN", "ts": 20.5}
    assert m.phase_tick(h, "s", [{"tool": "fs_read"}]) == ("LOCATE", HINTS["LOCATE"])
    assert m.phase_tick(h, "s", [{"tool": "fs_read"}]) == ("LOCATE", "")
    assert h.state["s"]["ts"] == 40.0
    assert clock.calls == 4
    assert m.phase_tick(h, "s", [{"tool": "fs_glob"}], "text changed") == ("LOCATE", "")
    assert h.state["s"]["ts"] == 50.75
    assert clock.calls == 5


def test_full_phase_transition_sequence_edit_verify_repair_and_back():
    clock = _Clock(100.0)
    state = {}
    h = make_harness(state=state, write_idx=0, loop_state=(-1, 0, ""), clock=clock)
    sid = "cycle"
    assert m.phase_tick(h, sid, []) == ("EDIT", HINTS["EDIT"])
    assert m.phase_tick(h, sid, []) == ("EDIT", "")

    h2 = make_harness(state=state, write_idx=0, loop_state=(1, 0, "4 passed"), clock=clock)
    assert m.phase_tick(h2, sid, []) == ("VERIFY", HINTS["VERIFY"])
    assert m.phase_tick(h2, sid, []) == ("VERIFY", "")

    h3 = make_harness(state=state, write_idx=0, loop_state=(2, 1, "4 passed"), clock=clock)
    assert m.phase_tick(h3, sid, []) == ("REPAIR", HINTS["REPAIR"])
    assert m.phase_tick(h3, sid, []) == ("REPAIR", "")

    h4 = make_harness(state=state, write_idx=0, loop_state=(3, 0, "1 failed"), clock=clock)
    assert m.phase_tick(h4, sid, []) == ("REPAIR", "")

    h5 = make_harness(state=state, write_idx=0, loop_state=(4, 0, "all green"), clock=clock)
    assert m.phase_tick(h5, sid, []) == ("VERIFY", HINTS["VERIFY"])

    h6 = make_harness(state=state, write_idx=1, loop_state=(0, 0, "all green"), clock=clock)
    assert m.phase_tick(h6, sid, []) == ("EDIT", HINTS["EDIT"])

    assert state == {sid: {"phase": "EDIT", "ts": 100.0}}
    assert clock.calls == 9


def test_state_updates_replace_entry_shape_and_preserve_other_sids():
    state = {
        "other": {"phase": "REPAIR", "ts": 1.0, "extra": "keep"},
        "s": {"phase": "PLAN", "ts": 5.0, "old": "drop"},
    }
    h = make_harness(state=state, write_idx=-1, loop_state=(-1, None, ""), clock=_Clock(42.5))
    assert m.phase_tick(h, "s", []) == ("PLAN", "")
    assert state["s"] == {"phase": "PLAN", "ts": 42.5}
    assert state["other"] == {"phase": "REPAIR", "ts": 1.0, "extra": "keep"}


def test_state_dict_identity_is_mutated_in_place():
    state = {}
    h = make_harness(state=state, clock=_Clock(7.25))
    m.phase_tick(h, "s", [])
    assert h._PHASE_STATE is state
    assert h.state is state
    assert state == {"s": {"phase": "PLAN", "ts": 7.25}}


def test_state_entry_without_phase_treated_as_new_phase():
    for entry in ({}, {"ts": 1.0}, None):
        state = {"s": entry} if entry is not None else {"s": None}
        h = make_harness(state=state)
        if entry is None:
            assert m.phase_tick(h, "s", []) == ("", "")
            assert state["s"] is None
        else:
            assert m.phase_tick(h, "s", []) == ("PLAN", HINTS["PLAN"])
            assert state["s"] == {"phase": "PLAN", "ts": 1700000000.5}


def test_previous_phase_key_missing_or_unknown_still_returns_hint():
    h = make_harness(state={"s": {"phase": "UNKNOWN", "ts": 1.0}})
    assert m.phase_tick(h, "s", []) == ("PLAN", HINTS["PLAN"])
    assert h.state["s"] == {"phase": "PLAN", "ts": 1700000000.5}


def test_time_value_and_call_count_on_repeat_and_new_phase():
    times = iter([1.25, 2.5, 3.75])
    clock = _Clock(lambda _n: next(times))
    h = make_harness(clock=clock)
    assert m.phase_tick(h, "s", []) == ("PLAN", HINTS["PLAN"])
    assert m.phase_tick(h, "s", []) == ("PLAN", "")
    assert m.phase_tick(h, "s", [{"tool": "read_range"}]) == ("LOCATE", HINTS["LOCATE"])
    assert clock.calls == 3
    assert h.state["s"] == {"phase": "LOCATE", "ts": 3.75}


def test_time_dependency_resolved_live_per_call():
    h = make_harness(clock=_Clock(11.0))
    m.phase_tick(h, "s", [])
    assert h.state["s"]["ts"] == 11.0
    h.time = _Clock(22.0)
    m.phase_tick(h, "s", [])
    assert h.state["s"]["ts"] == 22.0


def test_other_harness_dependencies_resolved_live_per_call():
    h = make_harness(write_idx=-1, loop_state=(-1, None, ""))
    assert m.phase_tick(h, "s", []) == ("PLAN", HINTS["PLAN"])
    h._last_write_idx = lambda traj: 0
    h._repo_loop_state = lambda traj: (1, 0, "ok")
    assert m.phase_tick(h, "s", []) == ("VERIFY", HINTS["VERIFY"])
    h._re = types.SimpleNamespace(search=lambda pat, s: None)
    assert m.phase_tick(h, "s2", []) == ("VERIFY", HINTS["VERIFY"])


# --- _re usage ---------------------------------------------------------------


def test_regex_receives_exact_pattern_and_lowercased_tail():
    calls = []

    class RecordingRe:
        def search(self, pattern, string):
            calls.append((pattern, string))
            return re.search(pattern, string)

    h = make_harness(
        write_idx=1,
        loop_state=(2, 0, "TraceBack ERROR Occurred ✅"),
        re_obj=RecordingRe(),
    )
    assert m.phase_tick(h, "s", []) == ("REPAIR", HINTS["REPAIR"])
    assert calls == [(r"\b(\d+ failed|failed|error|traceback)\b", "traceback error occurred ✅")]


def test_regex_not_called_when_short_circuited():
    class ExplodingRe:
        def search(self, pattern, string):
            raise AssertionError("must not be called")

    cases = [
        make_harness(write_idx=-1, loop_state=(-1, 0, "error"), re_obj=ExplodingRe()),
        make_harness(write_idx=2, loop_state=(1, 0, "error"), re_obj=ExplodingRe()),
        make_harness(write_idx=2, loop_state=(3, 1, "error"), re_obj=ExplodingRe()),
    ]
    expected = ["PLAN", "EDIT", "REPAIR"]
    for h, phase in zip(cases, expected):
        assert m.phase_tick(h, "s", [])[0] == phase
    h = cases[1]
    h._re = ExplodingRe()
    assert m.phase_tick(h, "s2", []) == ("EDIT", HINTS["EDIT"])


def test_falsy_non_string_tails_are_coerced_to_empty_string():
    for tail in (None, "", 0, False, [], {}):
        h = make_harness(write_idx=1, loop_state=(2, 0, tail))
        assert m.phase_tick(h, "s", []) == ("VERIFY", HINTS["VERIFY"])


@pytest.mark.parametrize("tail", [123, True, ["failed"], {"error": 1}])
def test_truthy_non_string_tail_raises_and_is_swallowed(tail):
    h = make_harness(write_idx=1, loop_state=(2, 0, tail))
    assert m.phase_tick(h, "s", []) == ("", "")
    assert h.state == {}


# --- error paths -------------------------------------------------------------


@pytest.mark.parametrize(
    "dep",
    ["_PHASE_STATE", "_last_write_idx", "_re", "_repo_loop_state", "time"],
)
def test_missing_dependency_attribute_propagates_attribute_error(dep):
    h = make_harness()
    delattr(h, dep)
    with pytest.raises(AttributeError):
        m.phase_tick(h, "s", [])


def test_harness_none_propagates_attribute_error():
    with pytest.raises(AttributeError):
        m.phase_tick(None, "s", [])


def test_dependency_attribute_resolution_is_outside_try_block():
    class ExplodingHarness:
        @property
        def _PHASE_STATE(self):
            raise RuntimeError("property boom")

    with pytest.raises(RuntimeError, match="property boom"):
        m.phase_tick(ExplodingHarness(), "s", [])


@pytest.mark.parametrize(
    "broken",
    [
        lambda h: setattr(h, "_last_write_idx", lambda traj: (_ for _ in ()).throw(RuntimeError("write"))),
        lambda h: setattr(h, "_repo_loop_state", lambda traj: (_ for _ in ()).throw(RuntimeError("loop"))),
    ],
)
def test_dependency_exceptions_inside_computation_return_empty_pair(broken):
    h = make_harness()
    broken(h)
    assert m.phase_tick(h, "s", [{"tool": "fs_read"}]) == ("", "")
    assert h.state == {}
    assert h.clock.calls == 0


@pytest.mark.parametrize("bad_return", [None, (), (1,), (1, 0), (1, 0, "", "extra"), "abc"])
def test_malformed_repo_loop_state_return_is_swallowed(bad_return):
    h = make_harness(write_idx=1, loop_state=lambda traj: bad_return)
    assert m.phase_tick(h, "s", []) == ("", "")
    assert h.state == {}


@pytest.mark.parametrize("bad_write_idx", [None, "0", [], {}])
def test_invalid_write_idx_comparison_is_swallowed(bad_write_idx):
    h = make_harness(write_idx=bad_write_idx, loop_state=(1, 0, ""))
    assert m.phase_tick(h, "s", []) == ("", "")
    assert h.state == {}


def test_missing_or_broken_regex_swallowed_when_reached():
    h = make_harness(write_idx=1, loop_state=(2, 0, "ok"), re_obj=None)
    assert m.phase_tick(h, "s", []) == ("", "")
    assert h.state == {}

    class BrokenRe:
        def search(self, pattern, string):
            raise ValueError("regex")

    h2 = make_harness(write_idx=1, loop_state=(2, 0, "ok"), re_obj=BrokenRe())
    assert m.phase_tick(h2, "s", []) == ("", "")
    assert h2.state == {}


def test_time_exception_swallowed_and_state_not_written():
    clock = types.SimpleNamespace(time=lambda: (_ for _ in ()).throw(RuntimeError("clock")))
    h = make_harness(clock=clock)
    assert m.phase_tick(h, "s", []) == ("", "")
    assert h.state == {}


def test_non_dict_state_and_broken_mapping_are_swallowed():
    for state in (None, [], "PLAN", 5):
        h = make_harness()
        h._PHASE_STATE = state
        assert m.phase_tick(h, "s", []) == ("", "")
        assert h.clock.calls == 0

    class BrokenGetDict(dict):
        def get(self, *args, **kwargs):
            raise RuntimeError("get boom")

    state = BrokenGetDict()
    h = make_harness(state=state)
    assert m.phase_tick(h, "s", []) == ("", "")
    assert h.clock.calls == 0

    class BrokenSetDict(dict):
        def __setitem__(self, key, value):
            raise RuntimeError("set boom")

    state = BrokenSetDict()
    h = make_harness(state=state)
    assert m.phase_tick(h, "s", []) == ("", "")
    assert h.clock.calls == 1


def test_existing_non_dict_phase_state_entry_is_swallowed_before_update():
    for entry in (None, "PLAN", ["PLAN"], 42):
        state = {"s": entry}
        h = make_harness(state=state)
        assert m.phase_tick(h, "s", []) == ("", "")
        assert state["s"] == entry
        assert h.clock.calls == 0


# --- result shapes -----------------------------------------------------------


def test_core_result_is_always_a_pair_of_strings():
    scenarios = [
        make_harness(),
        make_harness(write_idx=1, loop_state=(2, 0, "ok")),
        make_harness(write_idx=1, loop_state=(2, 1, "fail")),
    ]
    for h in scenarios:
        out = m.phase_tick(h, "s", [])
        assert isinstance(out, tuple)
        assert len(out) == 2
        assert all(isinstance(part, str) for part in out)


def test_core_signature_defaults_text_to_empty_string():
    sig = inspect.signature(m.phase_tick)
    assert list(sig.parameters) == ["harness", "sid", "traj", "text"]
    assert sig.parameters["text"].default == ""


def test_wrapper_forwards_live_namespace_and_default_empty_text(monkeypatch):
    seen = []
    sentinel = ("PLAN", "hint")

    def fake_core(harness_obj, sid, traj, *args, **kwargs):
        seen.append((harness_obj, sid, traj, args, kwargs))
        return sentinel

    monkeypatch.setattr(g, "_phase_tick_core", fake_core)
    traj = [{"tool": "fs_read"}]
    assert g._phase_tick("S", traj) is sentinel
    assert seen == [(g, "S", traj, (), {"text": ""})]


def test_wrapper_forwards_positional_and_keyword_text(monkeypatch):
    seen = []

    def fake_core(harness_obj, sid, traj, *args, **kwargs):
        seen.append((harness_obj, sid, traj, args, kwargs))
        return {"ok": True}

    monkeypatch.setattr(g, "_phase_tick_core", fake_core)
    assert g._phase_tick("A", [], "položajni") == {"ok": True}
    assert g._phase_tick("B", [1], text="ključni") == {"ok": True}
    assert g._phase_tick("C", None, text=None) == {"ok": True}
    assert g._phase_tick("D", {}, text={"k": "v"}) == {"ok": True}
    assert g._phase_tick("E", [], ["x"]) == {"ok": True}
    assert g._phase_tick("F", [], text="čšž✅") == {"ok": True}
    assert seen == [
        (g, "A", [], (), {"text": "položajni"}),
        (g, "B", [1], (), {"text": "ključni"}),
        (g, "C", None, (), {"text": None}),
        (g, "D", {}, (), {"text": {"k": "v"}}),
        (g, "E", [], (), {"text": ["x"]}),
        (g, "F", [], (), {"text": "čšž✅"}),
    ]


@pytest.mark.parametrize("shape", [("PLAN", "hint"), {"phase": "EDIT"}, None, ""])
def test_wrapper_preserves_core_return_shapes(monkeypatch, shape):
    def fake_core(harness_obj, sid, traj, text=""):
        return shape

    monkeypatch.setattr(g, "_phase_tick_core", fake_core)
    assert g._phase_tick("S", []) is shape


def test_wrapper_signature_defaults_text_to_empty_string():
    sig = inspect.signature(g._phase_tick)
    assert list(sig.parameters) == ["sid", "traj", "text"]
    assert sig.parameters["text"].default == ""


def test_wrapper_live_state_stubs_and_monkeypatches(monkeypatch):
    state = {}
    monkeypatch.setattr(g, "_PHASE_STATE", state)
    monkeypatch.setattr(g, "_last_write_idx", lambda traj: -1)
    monkeypatch.setattr(g, "_repo_loop_state", lambda traj: (-1, 1, "error"))
    monkeypatch.setattr(g, "time", types.SimpleNamespace(time=lambda: 123.5))

    assert g._phase_tick("LIVE", None, "definition bugfix verify") == ("PLAN", HINTS["PLAN"])
    assert state == {"LIVE": {"phase": "PLAN", "ts": 123.5}}

    monkeypatch.setattr(g, "_last_write_idx", lambda traj: 0)
    monkeypatch.setattr(g, "_repo_loop_state", lambda traj: (1, 0, "ok"))
    monkeypatch.setattr(g, "time", types.SimpleNamespace(time=lambda: 456.25))
    assert g._phase_tick("LIVE", [], "") == ("VERIFY", HINTS["VERIFY"])
    assert state == {"LIVE": {"phase": "VERIFY", "ts": 456.25}}


def test_live_harness_state_is_isolated_by_monkeypatch(monkeypatch):
    original = g._PHASE_STATE
    isolated = {}
    monkeypatch.setattr(g, "_PHASE_STATE", isolated)
    monkeypatch.setattr(g, "_last_write_idx", lambda traj: -1)
    monkeypatch.setattr(g, "_repo_loop_state", lambda traj: (-1, None, ""))
    monkeypatch.setattr(g, "time", types.SimpleNamespace(time=lambda: 9.0))

    out = g._phase_tick("iso", [{"tool": "fs_read"}], "text")
    assert out == ("LOCATE", HINTS["LOCATE"])
    assert isolated == {"iso": {"phase": "LOCATE", "ts": 9.0}}
    assert "iso" not in original
