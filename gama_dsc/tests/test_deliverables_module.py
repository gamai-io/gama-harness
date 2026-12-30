"""Offline characterization tests for gama_deliverable_evidence and the gama_harness wrappers."""
import sys
import types

import pytest

import gama_deliverable_evidence as gd
import gama_harness as g


def _w(p, data, mode="w"):
    if "b" in mode:
        p.write_bytes(data)
    else:
        p.write_text(data, encoding="utf-8")
    return str(p)


class _Clock:
    def __init__(self, step):
        self.t = 0.0
        self.step = step

    def time(self):
        self.t += self.step
        return self.t


# ------------------------------------------------------------ (1) deliverable_problems
def test_dp_empty_and_none_inputs():
    assert gd.deliverable_problems(g, None) == []
    assert gd.deliverable_problems(g, []) == []


def test_dp_nonexistent_and_blank_ignored(tmp_path):
    assert gd.deliverable_problems(g, [str(tmp_path / "nope.txt"), "", str(tmp_path)]) == []


def test_dp_empty_file_problem(tmp_path):
    p = _w(tmp_path / "a.txt", "")
    r = gd.deliverable_problems(g, [p])
    assert len(r) == 1 and set(r[0]) == {"path", "why"} and r[0]["path"] == p
    assert "0 B" in r[0]["why"]


def test_dp_big_file_skipped(tmp_path):
    p = tmp_path / "big.json"
    with open(p, "wb") as fh:
        fh.write(b"{bad" + b" " * (5 * 1024 * 1024 + 10))
    assert gd.deliverable_problems(g, [str(p)]) == []


def test_dp_csv_tsv(tmp_path):
    bad = _w(tmp_path / "a.csv", ", , \n,\n")
    ok = _w(tmp_path / "b.csv", "a\n")
    badt = _w(tmp_path / "c.tsv", "\t\t\n")
    okt = _w(tmp_path / "d.tsv", "x\ty\n")
    r = gd.deliverable_problems(g, [bad, ok, badt, okt])
    assert [x["path"] for x in r] == [bad, badt]
    assert all("CSV" in x["why"] for x in r)


def _fake_openpyxl(rows_by_flag):
    class WS:
        def __init__(self, rows):
            self.rows = rows

        def iter_rows(self, values_only=True):
            return iter(self.rows)

    class WB:
        def __init__(self, rows):
            self.worksheets = [WS(rows)]
            self.closed = False

        def close(self):
            self.closed = True

    m = types.ModuleType("openpyxl")
    m.calls = []

    def load_workbook(p, read_only=True, data_only=True):
        m.calls.append(data_only)
        return WB(rows_by_flag[data_only])

    m.load_workbook = load_workbook
    return m


def test_dp_xlsx_empty_vs_nonempty_fake(tmp_path, monkeypatch):
    p = _w(tmp_path / "a.xlsx", "x")
    m = _fake_openpyxl({True: [(None, ""), (None,)], False: [(None, "")]})
    monkeypatch.setitem(sys.modules, "openpyxl", m)
    r = gd.deliverable_problems(g, [p])
    assert len(r) == 1 and "xlsx" in r[0]["why"]
    assert m.calls == [True, False]
    m2 = _fake_openpyxl({True: [(None,)], False: [("=A1+1",)]})  # formulas: only visible w/o data_only
    monkeypatch.setitem(sys.modules, "openpyxl", m2)
    assert gd.deliverable_problems(g, [p]) == []
    m3 = _fake_openpyxl({True: [(1,)], False: [(1,)]})
    monkeypatch.setitem(sys.modules, "openpyxl", m3)
    assert gd.deliverable_problems(g, [p]) == []
    assert m3.calls == [True]


def test_dp_xlsx_load_failure_means_problem(tmp_path, monkeypatch):
    p = _w(tmp_path / "a.xlsm", "x")
    m = types.ModuleType("openpyxl")

    def boom(*a, **k):
        raise ValueError("bad zip")
    m.load_workbook = boom
    monkeypatch.setitem(sys.modules, "openpyxl", m)
    r = gd.deliverable_problems(g, [p])
    assert len(r) == 1 and "xlsx" in r[0]["why"]


def test_dp_xlsx_real_openpyxl(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    p1 = tmp_path / "e.xlsx"
    openpyxl.Workbook().save(p1)
    p2 = tmp_path / "f.xlsx"
    wb = openpyxl.Workbook()
    wb.active["A1"] = "hi"
    wb.save(p2)
    r = gd.deliverable_problems(g, [str(p1), str(p2)])
    assert [x["path"] for x in r] == [str(p1)]


def test_dp_docx_fake(tmp_path, monkeypatch):
    p = _w(tmp_path / "a.docx", "x")

    def mk(paras, tables):
        m = types.ModuleType("docx")
        d = types.SimpleNamespace(
            paragraphs=[types.SimpleNamespace(text=t) for t in paras],
            tables=[types.SimpleNamespace(rows=[1] * n) for n in tables])
        m.Document = lambda path: d
        return m
    monkeypatch.setitem(sys.modules, "docx", mk(["", None], []))
    r = gd.deliverable_problems(g, [p])
    assert len(r) == 1 and "docx" in r[0]["why"]
    monkeypatch.setitem(sys.modules, "docx", mk(["Title"], []))
    assert gd.deliverable_problems(g, [p]) == []
    monkeypatch.setitem(sys.modules, "docx", mk([], [2]))
    assert gd.deliverable_problems(g, [p]) == []


def test_dp_pdf(tmp_path):
    bad = _w(tmp_path / "a.pdf", b"HELLO", "wb")
    ok = _w(tmp_path / "b.pdf", b"%PDF-1.4 x", "wb")
    r = gd.deliverable_problems(g, [bad, ok])
    assert [x["path"] for x in r] == [bad] and "PDF" in r[0]["why"]


def test_dp_json(tmp_path):
    bad = _w(tmp_path / "a.json", "{not json")
    jsonc = _w(tmp_path / "b.json", '{ // c\n "a": 1,\n}')
    jsonc2 = _w(tmp_path / "c.json", '/* c */ {"a":1,}')
    short = _w(tmp_path / "d.json", "  / ")  # no comment marker + short
    ok = _w(tmp_path / "e.json", '{"a": 1}')
    r = gd.deliverable_problems(g, [bad, jsonc, jsonc2, short, ok])
    assert [x["path"] for x in r] == [bad, short]
    assert "JSON" in r[0]["why"]


def test_dp_json_comment_but_too_short(tmp_path):
    p = _w(tmp_path / "a.json", "//")
    r = gd.deliverable_problems(g, [p])
    assert len(r) == 1  # '//' len 2 < 3


def test_dp_md_txt(tmp_path):
    ws = _w(tmp_path / "a.md", "   \n  ")
    ph = _w(tmp_path / "b.txt", "# T\nWrite the Final Answer for this run here\n")
    short = _w(tmp_path / "agent_final_answer.txt", "ok done")
    longf = _w(tmp_path / "agent_final_answer.md", "x" * 40)
    plain = _w(tmp_path / "c.txt", "ok")
    r = gd.deliverable_problems(g, [ws, ph, short, longf, plain])
    assert [x["path"] for x in r] == [ws, ph, short]
    assert "prazan" in r[0]["why"]
    assert "placeholder" in r[1]["why"]


def test_dp_py(tmp_path):
    ok = _w(tmp_path / "a.py", "x = 1\n")
    bad = _w(tmp_path / "b.py", "def (:\n")
    t1 = _w(tmp_path / "c.py", "x = {{ y }} def (:\n")
    t2 = _w(tmp_path / "d.py", "{% if %} def (:\n")
    r = gd.deliverable_problems(g, [ok, bad, t1, t2])
    assert [x["path"] for x in r] == [bad]
    assert r[0]["why"].startswith("ne moze se procitati")


def test_dp_unknown_ext_ok(tmp_path):
    assert gd.deliverable_problems(g, [_w(tmp_path / "a.bin", "zz")]) == []


def test_dp_max_6_paths(tmp_path):
    ps = [_w(tmp_path / ("e%d.txt" % i), "") for i in range(8)]
    r = gd.deliverable_problems(g, ps)
    assert [x["path"] for x in r] == ps[:5]  # 6 scanned, capped to 5
    ps6 = [_w(tmp_path / ("a%d.txt" % i), "ok") for i in range(6)]
    ps6 += [_w(tmp_path / "late.txt", "")]
    assert gd.deliverable_problems(g, ps6) == []  # 7th ignored


def test_dp_six_scanned_exactly(tmp_path):
    ps = [_w(tmp_path / ("e%d.txt" % i), "") for i in range(6)]
    assert len(gd.deliverable_problems(g, ps)) == 5


def test_dp_max_5_problems(tmp_path):
    ps = [_w(tmp_path / ("z%d.txt" % i), "") for i in range(6)]
    assert len(gd.deliverable_problems(g, ps)) == 5


def test_dp_time_budget(tmp_path, monkeypatch):
    ps = [_w(tmp_path / ("e%d.txt" % i), "") for i in range(4)]
    monkeypatch.setattr(g, "time", _Clock(1.0))
    # t0=1; first check: 2-1=1 ok; second: 3-1=2 ok; third: 4-1=3 > 2.5 -> break
    r = gd.deliverable_problems(g, ps)
    assert [x["path"] for x in r] == ps[:2]


def test_dp_time_budget_immediate(tmp_path, monkeypatch):
    ps = [_w(tmp_path / "e.txt", "")]
    monkeypatch.setattr(g, "time", _Clock(10.0))
    assert gd.deliverable_problems(g, ps) == []


def test_dp_unreadable_raises_problem(tmp_path, monkeypatch):
    p = _w(tmp_path / "a.txt", "hello")

    def boom(*a, **k):
        raise OSError("denied " + "x" * 200)
    monkeypatch.setattr(gd, "open", boom, raising=False)
    r = gd.deliverable_problems(g, [p])
    assert len(r) == 1 and r[0]["why"].startswith("ne moze se procitati: denied")
    assert len(r[0]["why"]) <= len("ne moze se procitati: ") + 90


def test_dp_non_str_path_coerced(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("")
    r = gd.deliverable_problems(g, [p])
    assert r == [{"path": str(p), "why": r[0]["why"]}]


# ------------------------------------------------------------ (2) text_files_proof
def test_tfp_valid(tmp_path):
    a = _w(tmp_path / "a.txt", "hello world")
    b = _w(tmp_path / "b.md", "# Naslov čšž ✓")
    assert gd.text_files_proof(g, [a, b]) is True


def test_tfp_bad_inputs(tmp_path):
    a = _w(tmp_path / "a.txt", "hello")
    assert gd.text_files_proof(g, None) is False
    assert gd.text_files_proof(g, []) is False
    assert gd.text_files_proof(g, [str(tmp_path / "missing.txt")]) is False
    assert gd.text_files_proof(g, [a, 5]) is True  # non-str ignored by both counts
    assert gd.text_files_proof(g, [a, str(tmp_path / "missing.txt")]) is False
    assert gd.text_files_proof(g, [5, None]) is False


def test_tfp_skel_made_rejected(tmp_path, monkeypatch):
    a = _w(tmp_path / "a.txt", "hello")
    b = _w(tmp_path / "b.txt", "hello")
    monkeypatch.setattr(g, "_SKEL_MADE", {a})
    assert gd.text_files_proof(g, [a, b]) is False
    assert gd.text_files_proof(g, [b]) is True


def test_tfp_text_ext_live_seam(tmp_path, monkeypatch):
    p = _w(tmp_path / "a.py", "print(1)")
    assert gd.text_files_proof(g, [p]) is False
    monkeypatch.setattr(g, "_TEXT_EXT", (".py",))
    assert gd.text_files_proof(g, [p]) is True
    q = _w(tmp_path / "b.TXT", "hello")
    monkeypatch.setattr(g, "_TEXT_EXT", (".txt",))
    assert gd.text_files_proof(g, [q]) is True  # case-insensitive


def test_tfp_empty_short_placeholder(tmp_path):
    assert gd.text_files_proof(g, [_w(tmp_path / "a.txt", "")]) is False
    assert gd.text_files_proof(g, [_w(tmp_path / "b.txt", " ab ")]) is False
    for i, w in enumerate(["todo", "TBD", "Placeholder", "-", ".", "x", "  TODO \n"]):
        body = w
        r = gd.text_files_proof(g, [_w(tmp_path / ("p%d.txt" % i), body)])
        assert r is False, w


def test_tfp_json(tmp_path):
    assert gd.text_files_proof(g, [_w(tmp_path / "a.json", '{"a": 1}')]) is True
    assert gd.text_files_proof(g, [_w(tmp_path / "b.json", "{oops")]) is False


def test_tfp_html_xml(tmp_path):
    assert gd.text_files_proof(g, [_w(tmp_path / "a.html", "<p>hi</p>")]) is True
    assert gd.text_files_proof(g, [_w(tmp_path / "b.xml", "<a><b/></a>")]) is True
    assert gd.text_files_proof(g, [_w(tmp_path / "c.html", "<p>no close")]) is False
    assert gd.text_files_proof(g, [_w(tmp_path / "d.xml", "just text here")]) is False


def test_tfp_exception_false(tmp_path, monkeypatch):
    a = _w(tmp_path / "a.txt", "hello")

    def boom(*a, **k):
        raise OSError("x")
    monkeypatch.setattr(gd, "open", boom, raising=False)
    assert gd.text_files_proof(g, [a]) is False


def test_tfp_getsize_zero(tmp_path, monkeypatch):
    a = _w(tmp_path / "a.txt", "hello")
    h = types.SimpleNamespace(_SKEL_MADE=set(), _TEXT_EXT=(".txt",), _re=g._re, json=g.json,
                              os=types.SimpleNamespace(path=g.os.path, ))
    h.os = types.SimpleNamespace(path=types.SimpleNamespace(isfile=lambda x: True),
                                 )
    h.os.path.getsize = lambda x: 0
    h.os.path = types.SimpleNamespace(isfile=lambda x: True, getsize=lambda x: 0)
    assert gd.text_files_proof(h, [a]) is False


# ------------------------------------------------------------ (3) written_files
def _t(tool, args, ok=True):
    return {"tool": tool, "args": args, "ok": ok}


def test_wf_write_tools(tmp_path):
    a = _w(tmp_path / "a.txt", "1")
    b = _w(tmp_path / "b.txt", "1")
    c = _w(tmp_path / "c.txt", "1")
    d = _w(tmp_path / "d.txt", "1")
    traj = [_t("fs_write", {"path": a}), _t("fs_edit", {"file": b}),
            _t("file_put", {"path": c}), _t("write_file", {"path": d}),
            _t("fs_write", {"path": str(tmp_path / "ghost.txt")}),
            _t("fs_write", {}), _t("fs_write", "notdict")]
    assert gd.written_files(g, traj) == [a, b, c, d]


def test_wf_skips_not_ok_and_junk(tmp_path):
    a = _w(tmp_path / "a.txt", "1")
    traj = [_t("fs_write", {"path": a}, ok=False), "junk", None, {"tool": "fs_write", "args": {"path": a}}]
    assert gd.written_files(g, traj) == []
    assert gd.written_files(g, None) == []
    assert gd.written_files(g, [_t("read", {"path": a})]) == []


def test_wf_shell_redirection(tmp_path):
    a = _w(tmp_path / "a.txt", "1")
    b = _w(tmp_path / "b.log", "1")
    c = _w(tmp_path / "c.md", "1")
    d = _w(tmp_path / "d.md", "1")
    ghost = str(tmp_path / "ghost.txt")
    traj = [
        _t("run", {"cmd": "echo hi > %s" % a}),
        _t("shell", {"command": "echo hi >> %s && echo y > %s" % (b, ghost)}),
        _t("bash", {"cmd": "echo z | tee -a %s" % c}),
        _t("run", {"cmd": "echo z | tee %s" % d}),
        _t("run", {"cmd": "echo z > %s" % a}),   # dup
    ]
    assert gd.written_files(g, traj) == [a, b, c, d]


def test_wf_shell_relative_not_extracted(tmp_path):
    (tmp_path / "r.txt").write_text("1")
    assert gd.written_files(g, [_t("run", {"cmd": "echo > r.txt"})]) == []


def test_wf_multi_edit(tmp_path):
    a = _w(tmp_path / "a.txt", "1")
    b = _w(tmp_path / "b.txt", "1")
    traj = [
        _t("multi_file_edit", {"edits": [{"path": a}, {"path": str(tmp_path / "no.txt")}, {"x": 1}, "s"]}),
        _t("apply_patch", {"edits": [{"path": b}]}),
        _t("apply_patch", {"edits": "notlist"}),
    ]
    assert gd.written_files(g, traj) == [a, b]


def test_wf_multi_edit_limited_to_20(tmp_path):
    ps = [_w(tmp_path / ("f%d.txt" % i), "1") for i in range(25)]
    traj = [_t("multi_file_edit", {"edits": [{"path": p} for p in ps]})]
    assert gd.written_files(g, traj, maxn=100) == ps[:20]


def test_wf_dedupe_order_and_maxn(tmp_path):
    ps = [_w(tmp_path / ("f%d.txt" % i), "1") for i in range(10)]
    traj = [_t("fs_write", {"path": p}) for p in ps]
    traj.append(_t("fs_edit", {"path": ps[0]}))
    traj.insert(0, _t("fs_edit", {"path": ps[3]}))
    r = gd.written_files(g, traj)
    assert r == [ps[3]] + [p for p in ps if p != ps[3]][:7]
    assert gd.written_files(g, traj, maxn=2) == [ps[3], ps[0]]
    assert gd.written_files(g, traj, maxn=0) == []


def test_wf_live_seam_os(tmp_path, monkeypatch):
    a = str(tmp_path / "virtual.txt")
    fake_os = types.SimpleNamespace(path=types.SimpleNamespace(isfile=lambda p: p == a))
    monkeypatch.setattr(g, "os", fake_os)
    assert gd.written_files(g, [_t("fs_write", {"path": a}), _t("fs_write", {"path": "/x"})]) == [a]


def test_wf_exception_swallowed():
    class Boom(dict):
        def get(self, *a, **k):
            raise RuntimeError("x")
    assert gd.written_files(g, [Boom(ok=True)]) == []


# ------------------------------------------------------------ (4) wrappers
def test_wrapper_dp_delegates_with_live_harness(monkeypatch):
    seen = {}

    def fake(h, paths):
        seen["h"], seen["p"] = h, paths
        return "SENTINEL"
    monkeypatch.setattr(g, "_deliverable_problems_core", fake)
    assert g._deliverable_problems(["x"]) == "SENTINEL"
    assert seen["h"] is sys.modules[g.__name__] and seen["p"] == ["x"]


def test_wrapper_tfp_delegates(monkeypatch):
    seen = {}

    def fake(h, files):
        seen["h"], seen["f"] = h, files
        return "S"
    monkeypatch.setattr(g, "_text_files_proof_core", fake)
    assert g._text_files_proof(["y"]) == "S"
    assert seen["h"] is sys.modules[g.__name__] and seen["f"] == ["y"]


def test_wrapper_wf_forwards_maxn(monkeypatch):
    seen = {}

    def fake(h, traj, maxn=8):
        seen["h"], seen["t"], seen["m"] = h, traj, maxn
        return "S"
    monkeypatch.setattr(g, "_written_files_core", fake)
    assert g._written_files([1]) == "S" and seen["m"] == 8
    assert g._written_files([1], maxn=3) == "S" and seen["m"] == 3
    assert g._written_files([1], 5) == "S" and seen["m"] == 5
    assert seen["h"] is sys.modules[g.__name__] and seen["t"] == [1]


def test_wrappers_real_end_to_end(tmp_path, monkeypatch):
    a = _w(tmp_path / "a.txt", "hello there")
    assert g._written_files([_t("fs_write", {"path": a})]) == [a]
    assert g._text_files_proof([a]) is True
    assert g._deliverable_problems([a]) == []
    e = _w(tmp_path / "e.txt", "")
    assert g._deliverable_problems([e])[0]["path"] == e
    monkeypatch.setattr(g, "_SKEL_MADE", {a})
    assert g._text_files_proof([a]) is False
    monkeypatch.setattr(g, "_TEXT_EXT", (".md",))
    monkeypatch.setattr(g, "_SKEL_MADE", set())
    assert g._text_files_proof([a]) is False
