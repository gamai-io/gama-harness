"""Offline characterization tests for gama_memory_context.memory_context and the harness wrapper."""
import os
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_memory_context as mod  # noqa: E402

HEADER = "\n\nINTERNO ZNANJE IZ GAMA MEMORIJE (OBAVEZNO koristi ove sekcije za odgovor; ne izmisljaj):\n"
LABS_HEADER = "\n\nINTERNO ZNANJE IZ GAMA MEMORIJE (OBAVEZNO koristi ove sekcije; ne izmisljaj):"


def make_h(tmp_path, external=False, internal_re=r"protean|protokol|protocol|gama8b|model|vast|gpu|gamai|projekt",
           folda=None):
    mem = tmp_path / "mem"
    mem.mkdir(exist_ok=True)
    h = types.SimpleNamespace()
    h._INTERNAL_RE = re.compile(internal_re)
    h._MEM_GAMA_DIR = str(mem)
    h._external_profile = lambda: external
    h._folda = folda or (lambda s: s)
    h._re = re
    h.os = os
    h.mem = mem
    return h


def test_external_profile_returns_empty(tmp_path):
    h = make_h(tmp_path, external=True)
    (h.mem / "protean-plugin.md").write_text("x", encoding="utf-8")
    assert mod.memory_context(h, "protean") == ""


@pytest.mark.parametrize("text", [None, "", "   ", "hello world", 0])
def test_non_internal_text_empty(tmp_path, text):
    h = make_h(tmp_path)
    assert mod.memory_context(h, text) == ""


def test_basic_protean_files_in_order(tmp_path):
    h = make_h(tmp_path)
    (h.mem / "protean-plugin.md").write_text("  A body  \n", encoding="utf-8")
    (h.mem / "protean-fitness-nodev2.md").write_text("B", encoding="utf-8")
    # third missing -> skipped
    r = mod.memory_context(h, "Tell me about PROTEAN")
    assert r == HEADER + "### protean-plugin.md\nA body\n\n### protean-fitness-nodev2.md\nB"


def test_proetan_typo_and_no_files(tmp_path):
    h = make_h(tmp_path, internal_re="proetan")
    assert mod.memory_context(h, "proetan") == ""
    (h.mem / "protean-tamper-2026-10-23.md").write_text("T", encoding="utf-8")
    assert mod.memory_context(h, "proetan") == HEADER + "### protean-tamper-2026-10-23.md\nT"


def test_protocol_and_model_preferred_order(tmp_path):
    h = make_h(tmp_path)
    for n in ("proto-lab-2026-10-23.md", "gama8b-model-v3.md", "gama8b-serving-vast-gpu.md"):
        (h.mem / n).write_text(n[:3], encoding="utf-8")
    r = mod.memory_context(h, "protocol and gama8b model")
    assert r.index("### proto-lab") < r.index("### gama8b-model-v3.md") < r.index("### gama8b-serving")


def test_dedup_vast_gpu_serving_once(tmp_path):
    h = make_h(tmp_path)
    (h.mem / "gama8b-serving-vast-gpu.md").write_text("S", encoding="utf-8")
    (h.mem / "vast-plugin-service-map.md").write_text("M", encoding="utf-8")
    r = mod.memory_context(h, "gama8b vast gpu")
    assert r.count("### gama8b-serving-vast-gpu.md") == 1
    assert r.endswith("### gama8b-serving-vast-gpu.md\nS\n\n### vast-plugin-service-map.md\nM")


def test_body_truncated_to_2400(tmp_path):
    h = make_h(tmp_path)
    (h.mem / "protean-plugin.md").write_text("x" * 5000, encoding="utf-8")
    r = mod.memory_context(h, "protean")
    assert r == HEADER + "### protean-plugin.md\n" + "x" * 2400


def test_max_chars_limits_and_skips(tmp_path):
    h = make_h(tmp_path)
    (h.mem / "protean-plugin.md").write_text("a" * 100, encoding="utf-8")
    (h.mem / "protean-fitness-nodev2.md").write_text("b", encoding="utf-8")
    first = len("### protean-plugin.md\n" + "a" * 100)
    # too small for first, small file still fits
    r = mod.memory_context(h, "protean", max_chars=first - 1)
    assert "protean-plugin" not in r and "### protean-fitness-nodev2.md\nb" in r
    # exactly fits first only
    r = mod.memory_context(h, "protean", max_chars=first)
    assert "protean-plugin" in r and "fitness" not in r


@pytest.mark.parametrize("mc", [0, -1, -7000])
def test_zero_negative_max_chars_empty(tmp_path, mc):
    h = make_h(tmp_path)
    (h.mem / "protean-plugin.md").write_text("a", encoding="utf-8")
    assert mod.memory_context(h, "protean", max_chars=mc) == ""


def test_unicode_and_corrupt_bytes(tmp_path):
    h = make_h(tmp_path)
    (h.mem / "protean-plugin.md").write_text("čćžšđ ✓", encoding="utf-8")
    (h.mem / "protean-fitness-nodev2.md").write_bytes(b"ok\xff\xfebad")
    r = mod.memory_context(h, "protean")
    assert "čćžšđ ✓" in r
    assert "ok��bad" in r


def test_directory_in_place_of_file_skipped(tmp_path):
    h = make_h(tmp_path)
    (h.mem / "protean-plugin.md").mkdir()
    (h.mem / "protean-fitness-nodev2.md").write_text("F", encoding="utf-8")
    assert mod.memory_context(h, "protean") == HEADER + "### protean-fitness-nodev2.md\nF"


def test_folda_applied_and_lowercased(tmp_path):
    seen = []

    def folda(s):
        seen.append(s)
        return s.replace("š", "s")

    h = make_h(tmp_path, internal_re=r"protean", folda=folda)
    (h.mem / "protean-plugin.md").write_text("P", encoding="utf-8")
    assert mod.memory_context(h, "PROTEAN Š") != ""
    assert seen == ["protean š"]


def test_folda_error_returns_empty(tmp_path):
    h = make_h(tmp_path)

    def boom(s):
        raise RuntimeError("x")

    h._folda = boom
    assert mod.memory_context(h, "protean") == ""


def test_labs_branch_reads_readme_and_dirs(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "workspace" / "gamai-labs"
    (root / "zeta").mkdir(parents=True)
    (root / "alpha").mkdir()
    (root / ".hidden").mkdir()
    (root / "__pycache__").mkdir()
    (root / "file.txt").write_text("f", encoding="utf-8")
    (root / "README.md").write_text("R" * 7000, encoding="utf-8")
    r = mod.memory_context(h, "gamai projekti")
    assert r == (LABS_HEADER + "\n\nPROJEKTI U workspace/gamai-labs (stvarni folderi): alpha, zeta"
                 + "\n\nREADME (prvi dio):\n" + "R" * 6000)


def test_labs_branch_missing_root_falls_through(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    monkeypatch.chdir(tmp_path)
    (h.mem / "protean-plugin.md").write_text("P", encoding="utf-8")
    r = mod.memory_context(h, "protean projekt")
    assert r == HEADER + "### protean-plugin.md\nP"
    assert mod.memory_context(h, "gamai") == ""


def test_exception_in_search_returns_empty(tmp_path):
    h = make_h(tmp_path)
    h._INTERNAL_RE = types.SimpleNamespace(search=lambda q: 1 / 0)
    assert mod.memory_context(h, "protean") == ""


def test_missing_dep_attribute_raises(tmp_path):
    h = make_h(tmp_path)
    del h._folda
    with pytest.raises(AttributeError):
        mod.memory_context(h, "protean")


def _load_wrapper(core):
    src = Path(ROOT / "gama_harness.py").read_text(encoding="utf-8")
    m = re.search(r"^def _memory_context\(text, max_chars=7000\): return .*\n", src, re.M)
    assert m, "wrapper not found"
    ns = {"sys": sys, "__name__": "fake_harness", "_memory_context_core": core}
    sys.modules["fake_harness"] = types.ModuleType("fake_harness")
    exec(m.group(0), ns)
    return ns["_memory_context"]


def test_wrapper_default_and_forwarding():
    calls = []

    def core(h, text, max_chars=None):
        calls.append((h, text, max_chars))
        return "R"

    w = _load_wrapper(core)
    assert w("t") == "R"
    assert w("u", max_chars=5) == "R"
    assert w("v", 9) == "R"
    assert [c[1:] for c in calls] == [("t", 7000), ("u", 5), ("v", 9)]
    assert calls[0][0].__name__ == "fake_harness"


def test_wrapper_source_imports_core():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert "from gama_memory_context import memory_context as _memory_context_core" in src
