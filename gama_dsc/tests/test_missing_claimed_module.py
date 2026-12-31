"""Offline characterization tests for gama_missing_claimed.missing_claimed_files."""
import os
import re
import types

import pytest

import gama_missing_claimed as mc

CLAIM_RE = re.compile(
    r"(/[\w./@+-]*[\w-]\.(?:md|py|csv|tsv|xlsx|xlsm|docx|pdf|json|txt|html|js|sh|zip))")


def _iter_paths(text, rx):
    for m in rx.finditer(str(text or "")):
        p, st = m.group(1), m.start(1)
        prev = text[st - 1] if st > 0 else ""
        if prev and (prev.isalnum() or prev in "_.~-/"):
            continue
        yield p


def make_h(**over):
    d = dict(
        _CLAIM_PATH_RE=CLAIM_RE,
        _code_project_dir=lambda u: "",
        _cur_user=lambda: "",
        _cwd_effective=lambda: "",
        _harbor_bridge_active=lambda: False,
        _iter_local_claim_paths=_iter_paths,
        _re=re,
        _repo_from_text=lambda u: "",
        _sid_last_dir_get=lambda: "",
        os=os,
    )
    d.update(over)
    return types.SimpleNamespace(**d)


@pytest.fixture(autouse=True)
def _gate_on(monkeypatch):
    monkeypatch.delenv("GAMA_FILE_CLAIM_GATE", raising=False)


def test_non_dict_and_empty_out():
    h = make_h()
    assert mc.missing_claimed_files(h, None) == []
    assert mc.missing_claimed_files(h, {}) == []
    assert mc.missing_claimed_files(h, {"say": ""}) == []
    assert mc.missing_claimed_files(h, "not a dict") == []  # str has no .get -> caught
    assert mc.missing_claimed_files(h, 5) == []


def test_harbor_bridge_skips():
    h = make_h(_harbor_bridge_active=lambda: True)
    assert mc.missing_claimed_files(h, {"say": "Napravio sam /tmp/nope_zz/a.py"}) == []


@pytest.mark.parametrize("val", ["0", "false", "off", "no", " OFF "])
def test_env_gate_disabled(monkeypatch, val):
    monkeypatch.setenv("GAMA_FILE_CLAIM_GATE", val)
    assert mc.missing_claimed_files(make_h(), {"say": "Napravio sam /tmp/nope_zz/a.py"}) == []


def test_missing_claim_from_say(tmp_path):
    p = tmp_path / "nema_ga.py"
    out = {"say": f"Napravio sam {p}"}
    assert mc.missing_claimed_files(make_h(), out) == [str(p)]


def test_existing_file_not_reported(tmp_path):
    p = tmp_path / "ima.py"
    p.write_text("x")
    assert mc.missing_claimed_files(make_h(), {"say": f"Napravio sam {p}"}) == []


def test_file_marker_claim(tmp_path):
    p = tmp_path / "izvjestaj.pdf"
    assert mc.missing_claimed_files(make_h(), {"say": f"[FILE:{p}]"}) == [str(p)]
    assert mc.missing_claimed_files(make_h(), {"say": f"[FILE: {p}]"}) == [str(p)]


def test_no_claim_verb_no_traj_returns_empty(tmp_path):
    p = tmp_path / "x.py"
    assert mc.missing_claimed_files(make_h(), {"say": f"Pogledaj {p}"}) == []


def test_traj_without_write_and_no_claim_returns_empty(tmp_path):
    p = tmp_path / "x.py"
    out = {"say": f"Pogledaj {p}", "trajectory": [{"tool": "fs_read", "ok": True}]}
    assert mc.missing_claimed_files(make_h(), out) == []


def test_non_dict_trajectory_items_ignored(tmp_path):
    p = tmp_path / "gone.py"
    out = {"say": f"Napravio sam {p}", "trajectory": ["junk", None, 3]}
    assert mc.missing_claimed_files(make_h(), out) == [str(p)]


def test_negation_sentence_skipped(tmp_path):
    p = tmp_path / "gone.py"
    assert mc.missing_claimed_files(make_h(), {"say": f"Fajl {p} ne postoji, nije kreiran."}) == []


def test_context_sentence_without_positive_verb_skipped(tmp_path):
    p = tmp_path / "gone.py"
    out = {"say": f"Napravio sam izmjene. Zivi konfig je {p}."}
    assert mc.missing_claimed_files(make_h(), out) == []


def test_code_block_and_url_ignored(tmp_path):
    p = tmp_path / "gone.py"
    say = f"Napravio sam stvar.\n```\ncat {p}\n```\nVidi https://example.com/api/docs/x.md"
    assert mc.missing_claimed_files(make_h(), say and {"say": say}) == []


def test_glob_pattern_skipped(tmp_path):
    say = f"Napravio sam **{tmp_path}/nema_ga.py"
    assert mc.missing_claimed_files(make_h(), {"say": say}) == []


def test_system_and_remote_and_memory_paths_skipped():
    say = ("Napravio sam /usr/share/x/a.py. Napravio sam /scratch/u/a.py. "
           "Napravio sam /root/.agents/memory/a.md.")
    assert mc.missing_claimed_files(make_h(), {"say": say}) == []


def test_relative_resolution_via_bases(tmp_path, monkeypatch):
    # claim "/tests/test_calc.py" (from "tests/..." relative) -> resolved against base dirs
    base = tmp_path / "proj"
    (base / "tmp_rel_zz").mkdir(parents=True)
    (base / "tmp_rel_zz" / "t.py").write_text("x")
    claim = "/tmp/tmp_rel_zz/t.py"
    out = {"say": f"Napravio sam {claim}"}
    # none of the bases -> missing
    assert mc.missing_claimed_files(make_h(), out) == [claim]
    for name in ("_repo_from_text", "_cwd_effective", "_sid_last_dir_get"):
        h = make_h(**{name: (lambda *a, _b=str(base): _b)})
        assert mc.missing_claimed_files(h, out) == [], name
    h = make_h(_code_project_dir=lambda u: str(base))
    assert mc.missing_claimed_files(h, out) == []


def test_basename_walk_fallback(tmp_path):
    base = tmp_path / "proj"
    (base / "sub").mkdir(parents=True)
    (base / "sub" / "uniq_name_zz.py").write_text("x")
    out = {"say": "Napravio sam /tmp/elsewhere_zz/uniq_name_zz.py"}
    assert mc.missing_claimed_files(make_h(), out) == ["/tmp/elsewhere_zz/uniq_name_zz.py"]
    h = make_h(_cwd_effective=lambda: str(base))
    assert mc.missing_claimed_files(h, out) == []


def test_walk_skips_ignored_dirs(tmp_path):
    base = tmp_path / "proj"
    (base / "node_modules").mkdir(parents=True)
    (base / "node_modules" / "hid_zz.py").write_text("x")
    h = make_h(_cwd_effective=lambda: str(base))
    out = {"say": "Napravio sam /tmp/elsewhere_zz/hid_zz.py"}
    assert mc.missing_claimed_files(h, out) == ["/tmp/elsewhere_zz/hid_zz.py"]


def test_trajectory_proof_by_basename(tmp_path):
    real = tmp_path / "real.py"
    real.write_text("x")
    out = {"say": "Napravio sam /tmp/short_zz/real.py",
           "trajectory": [{"tool": "fs_write", "ok": True, "args": {"path": str(real)}}]}
    assert mc.missing_claimed_files(make_h(), out) == []


def test_traj_args_nonexistent_not_proof():
    out = {"say": "Napravio sam /tmp/short_zz/real.py",
           "trajectory": [{"tool": "fs_write", "ok": True, "args": {"path": "/tmp/nope_zz/real.py"}}]}
    assert mc.missing_claimed_files(make_h(), out) == ["/tmp/short_zz/real.py"]


def test_max_five_and_dedupe(tmp_path):
    ps = [str(tmp_path / f"m{i}.py") for i in range(8)]
    say = " ".join(f"Napravio sam {p}." for p in ps) + f" Napravio sam {ps[0]}."
    assert mc.missing_claimed_files(make_h(), {"say": say}) == ps[:5]


def test_base_dedupe_and_errors_in_deps_swallowed(tmp_path):
    def boom(*a):
        raise RuntimeError("x")
    p = tmp_path / "gone.py"
    h = make_h(_cur_user=boom)
    assert mc.missing_claimed_files(h, {"say": f"Napravio sam {p}"}) == [str(p)]
    h = make_h(_iter_local_claim_paths=boom)
    assert mc.missing_claimed_files(h, {"say": f"Napravio sam {p}"}) == []
    h = make_h(_harbor_bridge_active=boom)
    assert mc.missing_claimed_files(h, {"say": f"Napravio sam {p}"}) == []


def test_missing_dep_attribute_raises():
    h = make_h()
    del h._cwd_effective
    with pytest.raises(AttributeError):
        mc.missing_claimed_files(h, {"say": "x"})


def test_harness_wrapper_delegates(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    seen = {}

    def fake(harness, o):
        seen["args"] = (harness, o)
        return ["/tmp/sentinel.py"]

    monkeypatch.setattr(gh, "_missing_claimed_files_core", fake)
    o = {"say": "x"}
    assert gh._missing_claimed_files(o) == ["/tmp/sentinel.py"]
    assert seen["args"][0] is gh and seen["args"][1] is o
