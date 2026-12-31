"""Offline characterization tests for gama_lsp_overview.lsp_overview and the harness wrapper."""
import json as real_json
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_lsp_overview  # noqa: E402
from gama_lsp_overview import lsp_overview  # noqa: E402


def make_h(**over):
    calls = {"req": [], "guard": [], "rows": []}

    def guard(f):
        calls["guard"].append(f)
        return "/proj/" + f, None

    def req(tool, params):
        calls["req"].append((tool, params))
        return True, {"Class": ["A", "B"], "Function": ["f"], "ok": True}, 7, None

    def rows(p):
        calls["rows"].append(p)
        return [{"kind": "Class", "name": "A"}, {"kind": "Function", "name": "f"}, {"name": "x"}]

    h = types.SimpleNamespace(
        _lsp_clean=lambda rel: True,
        _lsp_guard=guard,
        _lsp_outside=lambda p: False,
        _lsp_overview_rows=rows,
        _lsp_rel=lambda p: p.replace("/proj/", ""),
        _lsp_req=req,
        _lsp_ret_path=lambda p: "RET:" + p,
        _re=re,
        json=real_json,
        calls=calls,
    )
    for k, v in over.items():
        setattr(h, k, v)
    return h


# ---- args validation ----
def test_args_not_dict_or_missing_file():
    for a in (None, "x", [], {}, {"file": ""}, {"file": "   "}, {"file": None}):
        assert lsp_overview(make_h(), a) == {"ok": False, "err": "file je obavezan"}


def test_file_is_stripped_before_guard():
    h = make_h()
    lsp_overview(h, {"file": "  a.py  "})
    assert h.calls["guard"] == ["a.py"]


# ---- guard / path checks ----
def test_guard_error():
    h = make_h(_lsp_guard=lambda f: (None, "nope"))
    assert lsp_overview(h, {"file": "a.py"}) == {"ok": False, "err": "nope"}


def test_dist_mirror_filtered():
    h = make_h(_lsp_clean=lambda r: False)
    assert lsp_overview(h, {"file": "dist/a.js"}) == {"ok": False, "err": "dist/ ogledalo je filtrirano"}
    assert h.calls["req"] == []


# ---- request params ----
def test_request_defaults():
    h = make_h()
    lsp_overview(h, {"file": "a.py"})
    assert h.calls["req"] == [("get_symbols_overview",
                               {"relative_path": "a.py", "depth": 1, "max_answer_chars": 30000})]


def test_max_chars_clamped_and_invalid():
    for given, exp in ((1, 2000), (10, 2000), (999999, 400000), (5000, 5000), ("abc", 30000), (None, 30000), (0, 30000)):
        h = make_h()
        lsp_overview(h, {"file": "a.py", "max_chars": given})
        assert h.calls["req"][0][1]["max_answer_chars"] == exp, given


def test_depth_clamped_and_invalid():
    for given, exp in ((0, 0), (-3, 0), (9, 5), (3, 3), ("x", 1), (None, 1)):
        h = make_h()
        lsp_overview(h, {"file": "a.py", "depth": given})
        assert h.calls["req"][0][1]["depth"] == exp, given


# ---- success: dict of lists ----
def test_success_lists():
    r = lsp_overview(make_h(), {"file": "a.py"})
    assert r == {"ok": True, "file": "a.py", "truncated": False,
                 "counts": {"Class": 2, "Function": 1},
                 "names": {"Class": ["A", "B"], "Function": ["f"]},
                 "count": 3, "ms": 7, "via": "serena/get_symbols_overview"}


def test_success_names_capped_at_2000():
    big = list(range(2500))
    h = make_h(_lsp_req=lambda t, p: (True, {"K": big}, 1, None))
    r = lsp_overview(h, {"file": "a.py"})
    assert len(r["names"]["K"]) == 2000
    assert r["counts"]["K"] == 2500 and r["count"] == 2500


def test_success_non_dict_data():
    h = make_h(_lsp_req=lambda t, p: (True, ["x"], 2, None))
    r = lsp_overview(h, {"file": "a.py"})
    assert r["counts"] == {} and r["names"] == {} and r["count"] == 0 and r["truncated"] is False


def test_success_dict_with_text_and_list_is_not_truncated_path():
    h = make_h(_lsp_req=lambda t, p: (True, {"text": "hi", "K": [1]}, 1, None))
    r = lsp_overview(h, {"file": "a.py"})
    assert r["via"] == "serena/get_symbols_overview"
    assert r["counts"] == {"K": 1}


# ---- truncated text ----
def test_truncated_with_counts():
    txt = 'Answer too long. Symbol counts by kind: {"Class": 3, "Function": 4}'
    h = make_h(_lsp_req=lambda t, p: (True, {"text": txt}, 5, None))
    r = lsp_overview(h, {"file": "a.py"})
    assert r == {"ok": True, "file": "a.py", "truncated": True,
                 "counts": {"Class": 3, "Function": 4}, "names": {}, "count": 7,
                 "note": "response truncated (max_answer_chars); increase max_chars for names", "ms": 5}


def test_text_multiline_counts_and_not_truncated():
    txt = 'Symbol counts by kind: {\n "Class": 1,\n "Function": null\n}'
    h = make_h(_lsp_req=lambda t, p: (True, {"text": txt}, 1, None))
    r = lsp_overview(h, {"file": "a.py"})
    assert r["truncated"] is False
    assert r["counts"] == {"Class": 1, "Function": None}
    assert r["count"] == 1


def test_text_bad_json_counts_and_no_match():
    h = make_h(_lsp_req=lambda t, p: (True, {"text": "Symbol counts by kind: {bad}"}, 1, None))
    r = lsp_overview(h, {"file": "a.py"})
    assert r["counts"] == {} and r["count"] == 0
    h = make_h(_lsp_req=lambda t, p: (True, {"text": "TOO LONG"}, 1, None))
    r = lsp_overview(h, {"file": "a.py"})
    assert r["truncated"] is True and r["counts"] == {} and r["count"] == 0


# ---- fallback ----
def test_fallback_on_request_failure_py():
    h = make_h(_lsp_req=lambda t, p: (False, None, 9, "boom"))
    r = lsp_overview(h, {"file": "a.py"})
    assert r == {"ok": True, "file": "RET:/proj/a.py", "truncated": False,
                 "counts": {"Class": 1, "Function": 1, "Other": 1},
                 "names": {"Class": ["A"], "Function": ["f"], "Other": ["x"]},
                 "count": 3, "ms": 9, "via": "fallback", "fallback": "ast", "def_class_lines": 3}
    assert h.calls["rows"] == ["/proj/a.py"]


def test_fallback_grep_for_non_py():
    h = make_h(_lsp_req=lambda t, p: (False, None, 0, "boom"))
    r = lsp_overview(h, {"file": "a.js"})
    assert r["fallback"] == "grep" and r["via"] == "fallback"


def test_outside_project_skips_request():
    h = make_h(_lsp_outside=lambda p: True)
    r = lsp_overview(h, {"file": "a.py"})
    assert h.calls["req"] == []
    assert r["via"] == "fallback" and r["ms"] == 0 and r["fallback"] == "ast"


def test_fallback_empty_rows_and_name_cap():
    h = make_h(_lsp_req=lambda t, p: (False, None, 0, None), _lsp_overview_rows=lambda p: [])
    r = lsp_overview(h, {"file": "a.py"})
    assert r["ok"] is True and r["counts"] == {} and r["names"] == {} and r["count"] == 0
    rows = [{"kind": "F", "name": str(i)} for i in range(2100)]
    h = make_h(_lsp_req=lambda t, p: (False, None, 0, None), _lsp_overview_rows=lambda p: rows)
    r = lsp_overview(h, {"file": "a.py"})
    assert len(r["names"]["F"]) == 2000 and r["counts"]["F"] == 2100 and r["count"] == 2100


# ---- wrapper forwarding ----
def test_harness_wrapper_forwards():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert "from gama_lsp_overview import lsp_overview as _lsp_overview_core" in src
    m = re.search(r"def _lsp_overview\(args\):\n    return _lsp_overview_core\(sys\.modules\[__name__\], args\)", src)
    assert m, "wrapper not found"
    seen = []
    ns = {"sys": types.SimpleNamespace(modules={"fake_mod": "HARNESS"}), "__name__": "fake_mod",
          "_lsp_overview_core": lambda h, a: seen.append((h, a)) or {"ok": 1}}
    exec(m.group(0), ns)
    assert ns["_lsp_overview"]({"file": "q"}) == {"ok": 1}
    assert seen == [("HARNESS", {"file": "q"})]


def test_module_exports():
    assert gama_lsp_overview.lsp_overview is lsp_overview
