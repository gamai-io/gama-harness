"""Offline characterization tests for gama_deliverable_missing and its harness wrapper."""

import contextvars
import os
import re
import types

import pytest

import gama_deliverable_missing as dm
import gama_harness as g


class _ReProxy:
    def __init__(self):
        self.calls = []

    def search(self, *args, **kwargs):
        self.calls.append(("search", args, kwargs))
        return re.search(*args, **kwargs)

    def finditer(self, *args, **kwargs):
        self.calls.append(("finditer", args, kwargs))
        return re.finditer(*args, **kwargs)


class _OSProxy:
    path = os.path

    @staticmethod
    def getsize(path):
        return os.path.getsize(path)


def _h(*, intent=True, content=None, stub=False, sid="sid-test", re_proxy=None,
       sid_var=None, os_proxy=None):
    calls = []
    logs = []
    cv = sid_var or contextvars.ContextVar("deliverable_missing_sid", default="")
    cv.set(sid)

    def intent_fn(*args, **kwargs):
        calls.append(("intent", args, kwargs))
        if isinstance(intent, BaseException):
            raise intent
        return intent

    def content_fn(path):
        calls.append(("content", path))
        if isinstance(content, BaseException):
            raise content
        if content is not None:
            return content
        try:
            return (os.path.isfile(path) and os.path.getsize(path) > 0, "ne postoji")
        except OSError:
            return (False, "ne postoji")

    def stub_fn(path, current_sid):
        calls.append(("stub", path, current_sid))
        if isinstance(stub, BaseException):
            raise stub
        return stub

    return types.SimpleNamespace(
        _CUR_SID_V=cv,
        _content_ok=content_fn,
        _intent_allows=intent_fn,
        _re=re_proxy or _ReProxy(),
        _stub_unchanged=stub_fn,
        os=os_proxy or _OSProxy(),
        calls=calls,
        logs=logs,
    )


def _run(h, text, proj=""):
    return dm.deliverable_missing(h, text, proj=proj)


def test_preamble_has_exact_six_harness_dependencies():
    src = open(dm.__file__, encoding="utf-8").read()
    deps = re.findall(r"^    (\w+) = h\.(\w+)$", src, re.M)
    assert sorted(deps) == sorted([
        ("_CUR_SID_V", "_CUR_SID_V"),
        ("_content_ok", "_content_ok"),
        ("_intent_allows", "_intent_allows"),
        ("_re", "_re"),
        ("_stub_unchanged", "_stub_unchanged"),
        ("os", "os"),
    ])


@pytest.mark.parametrize("text", [None, "", "   ", "izvezi izvještaj č ć ž š đ.txt"])
def test_text_variants_are_safe(text):
    expected = ["đ.txt"] if text and "đ.txt" in text else []
    assert _run(_h(), text) == expected


def test_intent_denial_returns_empty_without_extracting(tmp_path):
    p = tmp_path / "out.txt"
    h = _h(intent=False)
    assert _run(h, "napravi out.txt", str(tmp_path)) == []
    assert not any(c[0] == "content" for c in h.calls)


def test_intent_error_is_tolerated_and_move_requests_are_skipped(tmp_path):
    p = tmp_path / "out.txt"
    h = _h(intent=RuntimeError("intent unavailable"))
    assert _run(h, "move out.txt", str(tmp_path)) == []
    assert not p.exists()


def test_regex_extracts_supported_relative_nested_and_absolute_paths(tmp_path):
    nested = tmp_path / "árhiva"
    nested.mkdir()
    (nested / "rezultat.json").write_text("{}", encoding="utf-8")
    (tmp_path / "izlaz.txt").write_text("ok", encoding="utf-8")
    absolute = tmp_path / "apsolutni.pdf"
    absolute.write_text("pdf", encoding="utf-8")
    text = "napravi izlaz.txt, árhiva/rezultat.json i " + str(absolute)
    h = _h()
    assert _run(h, text, str(tmp_path)) == []
    content_paths = [c[1] for c in h.calls if c[0] == "content"]
    assert content_paths == [str(tmp_path / "izlaz.txt"), str(tmp_path / "árhiva/rezultat.json"), str(absolute)]


def test_regex_requires_output_context_skips_unrelated_names(tmp_path):
    (tmp_path / "made.txt").write_text("x", encoding="utf-8")
    h = _h()
    assert _run(h, "read made.txt; napravi made.txt", str(tmp_path)) == []
    assert [c[1] for c in h.calls if c[0] == "content"] == [str(tmp_path / "made.txt")]


@pytest.mark.parametrize("result", [(False, "ne postoji"), (False, "prazan"), (True, "ok")])
def test_content_ok_tuple_shapes(tmp_path, result):
    h = _h(content=result)
    answer = _run(h, "napravi report.txt", str(tmp_path))
    if result[0]:
        assert answer == []
    elif result[1] == "ne postoji":
        assert answer == [str(tmp_path / "report.txt")]
    else:
        assert answer == [f"{tmp_path / 'report.txt'} ({result[1]})"]


@pytest.mark.parametrize("result", [{"ok": True}, None])
def test_content_ok_non_tuple_shapes_become_missing(tmp_path, result):
    h = _h(content=result)
    assert _run(h, "napravi report.txt", str(tmp_path)) == [str(tmp_path / "report.txt")]


def test_content_ok_string_shape_is_unpacked_as_truthy_pair(tmp_path):
    assert _run(_h(content="ok"), "napravi report.txt", str(tmp_path)) == []


def test_missing_present_empty_and_unchanged_stub_files(tmp_path):
    present = tmp_path / "present.txt"
    present.write_text("content", encoding="utf-8")
    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    missing = tmp_path / "missing.txt"
    h = _h()
    assert _run(h, "napravi present.txt, empty.txt i missing.txt", str(tmp_path)) == [
        str(empty), str(missing)
    ]

    stub_h = _h(stub=True)
    assert _run(stub_h, "napravi present.txt", str(tmp_path)) == [
        f"{present} (nepromijenjen stub — isti sha256 kao na startu)"
    ]


def test_markdown_short_and_title_stub_are_rejected(tmp_path):
    report = tmp_path / "REPORT.md"
    report.write_text("a" * 199, encoding="utf-8")
    assert _run(_h(), "napravi REPORT.md", str(tmp_path)) == [
        f"{report} (report/markdown je prekratak ili je samo stub (prepisani naslov zadatka))"
    ]
    report.write_text("napravi REPORT.md\n" + "x" * 220, encoding="utf-8")
    assert _run(_h(), "napravi REPORT.md", str(tmp_path)) == [
        f"{report} (report/markdown je prekratak ili je samo stub (prepisani naslov zadatka))"
    ]


def test_cur_sid_is_forwarded_and_missing_stub_sid_errors_are_tolerated(tmp_path):
    h = _h(sid="sid-ž", stub=False)
    (tmp_path / "x.txt").write_text("x", encoding="utf-8")
    assert _run(h, "napravi x.txt", str(tmp_path)) == []
    assert [c for c in h.calls if c[0] == "stub"] == [("stub", str(tmp_path / "x.txt"), "sid-ž")]

    error_h = _h(stub=RuntimeError("stub lookup failed"))
    assert _run(error_h, "napravi x.txt", str(tmp_path)) == [str(tmp_path / "x.txt")]


def test_dependency_errors_and_path_proxy_are_contained(tmp_path):
    h = _h(content=OSError("content failed"), re_proxy=_ReProxy(), os_proxy=_OSProxy())
    assert _run(h, "napravi x.txt", str(tmp_path)) == [str(tmp_path / "x.txt")]
    assert any(name == "finditer" for name, _, _ in h._re.calls)


def test_candidate_dedup_readme_filter_and_eight_item_cap(tmp_path):
    names = [f"out{i}.txt" for i in range(10)]
    text = "napravi " + " ".join(names + ["README.md", "out0.txt"])
    h = _h()
    answer = _run(h, text, str(tmp_path))
    assert answer == [str(tmp_path / name) for name in names[:8]]


def test_wrapper_default_project_and_keyword_forwarding(monkeypatch):
    seen = {}

    def fake(harness, text, proj=""):
        seen["args"] = (harness, text, proj)
        return {"shape": "dict"}

    monkeypatch.setattr(g, "_deliverable_missing_core", fake)
    assert g._deliverable_missing("unicode č") == {"shape": "dict"}
    assert seen["args"] == (g, "unicode č", "")
    assert g._deliverable_missing(text="x", proj="projekt-ž") == {"shape": "dict"}
    assert seen["args"] == (g, "x", "projekt-ž")


@pytest.mark.parametrize("shape", [{"ok": True}, "answer", None])
def test_wrapper_forwards_result_shapes(monkeypatch, shape):
    monkeypatch.setattr(g, "_deliverable_missing_core", lambda *args, **kwargs: shape)
    assert g._deliverable_missing("x", proj="") is shape
