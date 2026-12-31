"""Offline characterization tests for gama_try_fast_sysinfo.try_fast_sysinfo and the harness wrapper."""
import builtins
import io
import sys
import types
from collections import namedtuple
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_sysinfo import try_fast_sysinfo  # noqa: E402

GB = 1024.0 ** 3
DU = namedtuple("DU", "total used free")


class FakeTime:
    def __init__(self, seq=(100.0, 100.25)):
        self.seq = list(seq)
        self.calls = 0

    def time(self):
        self.calls += 1
        return self.seq.pop(0) if self.seq else 999.0


class FakeOS:
    def __init__(self, cpus=4, load=(1.0, 2.0, 3.0), load_exc=None):
        self._cpus, self._load, self._load_exc = cpus, load, load_exc

    def cpu_count(self):
        return self._cpus

    def getloadavg(self):
        if self._load_exc:
            raise self._load_exc
        return self._load


class FakeShutil:
    def __init__(self, du=None, exc=None):
        self.du = du if du is not None else DU(100 * 1024 ** 3, 25 * 1024 ** 3, 75 * 1024 ** 3)
        self.exc = exc
        self.args = []

    def disk_usage(self, p):
        self.args.append(p)
        if self.exc:
            raise self.exc
        return self.du


def make_h(kinds=("disk",), query=True, **kw):
    h = types.SimpleNamespace()
    h.q_calls, h.k_calls, h.up_calls = [], [], []
    h._sysinfo_query = lambda t: (h.q_calls.append(t), query)[1]
    h._sysinfo_kinds = lambda t: (h.k_calls.append(t), list(kinds))[1]
    h._fmt_uptime = lambda s: (h.up_calls.append(s), "UP<%s>" % s)[1]
    h.os = kw.get("os", FakeOS())
    h.shutil = kw.get("shutil", FakeShutil())
    h.time = kw.get("time", FakeTime())
    return h


@pytest.fixture
def procfs(monkeypatch):
    """Fake /proc/meminfo and /proc/uptime via builtins.open; values in dict (None -> raises)."""
    files = {"/proc/meminfo": None, "/proc/uptime": None}
    real = builtins.open

    def fake_open(path, *a, **k):
        if path in files:
            if files[path] is None:
                raise FileNotFoundError(path)
            return io.StringIO(files[path])
        return real(path, *a, **k)

    monkeypatch.setattr(builtins, "open", fake_open)
    return files


MEMINFO = "MemTotal:       8388608 kB\nMemFree:        1048576 kB\nMemAvailable:   4194304 kB\nbadline\n"


# ---------- query gate ----------

def test_query_false_returns_none_and_skips_everything():
    h = make_h(query=False)
    assert try_fast_sysinfo(h, "hello") is None
    assert h.q_calls == ["hello"]
    assert h.k_calls == []
    assert h.time.calls == 0


def test_no_kinds_returns_none():
    h = make_h(kinds=())
    assert try_fast_sysinfo(h, "x") is None
    assert h.k_calls == ["x"]
    assert h.time.calls == 1


def test_unknown_kind_returns_none():
    assert try_fast_sysinfo(make_h(kinds=("gpu",)), "x") is None


# ---------- disk ----------

def test_disk_shape_and_values():
    h = make_h(kinds=("disk",))
    r = try_fast_sysinfo(h, "disk?")
    assert h.shutil.args == ["/"]
    assert r["ok"] is True
    assert r["say"] == "Disk (/): 100.0 GB ukupno, 75.0 GB slobodno, 25.0% zauzeto"
    assert r["evidence_sources"] == [{"type": "sysinfo", "metric": "disk", "total_gb": 100.0,
                                      "free_gb": 75.0, "used_pct": 25.0}]
    assert r["engine"] == "sysinfo" and r["fastpath"] == "sysinfo"
    assert r["steps"] == 0 and r["verified"] is True
    assert r["trajectory"] == [{"tool": "sysinfo", "args": {"metrics": ["disk"]}, "ok": True}]
    assert r["ms"] == 250


def test_disk_zero_total_no_div_zero():
    h = make_h(shutil=FakeShutil(du=DU(0, 0, 0)))
    r = try_fast_sysinfo(h, "d")
    assert r["ok"] is True
    assert "0.0% zauzeto" in r["say"]


def test_disk_exception_returns_error_dict():
    h = make_h(shutil=FakeShutil(exc=OSError("boom " + "x" * 300)))
    r = try_fast_sysinfo(h, "d")
    assert r["ok"] is False
    assert r["say"].startswith("Sysinfo error: boom ")
    assert len(r["say"]) == len("Sysinfo error: ") + 160
    assert r["engine"] == "sysinfo" and r["fastpath"] == "sysinfo" and r["steps"] == 0
    assert "ms" not in r and "evidence_sources" not in r


def test_error_discards_earlier_lines():
    h = make_h(kinds=("cpu", "disk"), shutil=FakeShutil(exc=RuntimeError("bad")))
    r = try_fast_sysinfo(h, "x")
    assert r["ok"] is False and r["say"] == "Sysinfo error: bad"


# ---------- ram ----------

def test_ram_meminfo_available(procfs):
    procfs["/proc/meminfo"] = MEMINFO
    r = try_fast_sysinfo(make_h(kinds=("ram",)), "ram")
    assert r["say"] == "RAM: 8.0 GB ukupno, 4.0 GB slobodno, 50.0% zauzeto"
    assert r["evidence_sources"] == [{"type": "sysinfo", "metric": "ram", "total_gb": 8.0,
                                      "free_gb": 4.0, "used_pct": 50.0}]


def test_ram_falls_back_to_memfree(procfs):
    procfs["/proc/meminfo"] = "MemTotal: 8388608 kB\nMemFree: 2097152 kB\n"
    r = try_fast_sysinfo(make_h(kinds=("ram",)), "ram")
    assert r["say"] == "RAM: 8.0 GB ukupno, 2.0 GB slobodno, 75.0% zauzeto"


def test_ram_memavailable_zero_falls_to_memfree(procfs):
    procfs["/proc/meminfo"] = "MemTotal: 4194304 kB\nMemAvailable: 0 kB\nMemFree: 1048576 kB\n"
    r = try_fast_sysinfo(make_h(kinds=("ram",)), "ram")
    assert "1.0 GB slobodno, 75.0% zauzeto" in r["say"]


def test_ram_avail_greater_than_total_clamped(procfs):
    procfs["/proc/meminfo"] = "MemTotal: 1048576 kB\nMemAvailable: 2097152 kB\n"
    r = try_fast_sysinfo(make_h(kinds=("ram",)), "ram")
    assert "0.0% zauzeto" in r["say"]


def test_ram_empty_value_treated_as_zero(procfs):
    procfs["/proc/meminfo"] = "MemTotal: 1048576 kB\nMemFree:\n"
    r = try_fast_sysinfo(make_h(kinds=("ram",)), "ram")
    assert "0.0 GB slobodno, 100.0% zauzeto" in r["say"]


def _fake_psutil(monkeypatch, vm=None, exc=None):
    VM = namedtuple("VM", "total available percent")
    mod = types.ModuleType("psutil")

    def virtual_memory():
        if exc:
            raise exc
        return vm or VM(16 * 1024 ** 3, 4 * 1024 ** 3, 75)

    mod.virtual_memory = virtual_memory
    monkeypatch.setitem(sys.modules, "psutil", mod)


def test_ram_meminfo_missing_uses_psutil(procfs, monkeypatch):
    _fake_psutil(monkeypatch)
    r = try_fast_sysinfo(make_h(kinds=("ram",)), "ram")
    assert r["say"] == "RAM: 16.0 GB ukupno, 4.0 GB slobodno, 75.0% zauzeto"
    assert r["evidence_sources"] == [{"type": "sysinfo", "metric": "ram", "used_pct": 75.0}]


def test_ram_meminfo_without_total_uses_psutil(procfs, monkeypatch):
    procfs["/proc/meminfo"] = "MemFree: 5 kB\n"
    _fake_psutil(monkeypatch)
    r = try_fast_sysinfo(make_h(kinds=("ram",)), "ram")
    assert r["say"].startswith("RAM: 16.0 GB")


def test_ram_no_meminfo_no_psutil_message(procfs, monkeypatch):
    _fake_psutil(monkeypatch, exc=RuntimeError("no"))
    r = try_fast_sysinfo(make_h(kinds=("ram",)), "ram")
    assert r["ok"] is True
    assert r["say"] == "RAM: nije dostupno (/proc/meminfo i psutil nisu dostupni)"
    assert r["evidence_sources"] == []


def test_ram_psutil_import_missing(procfs, monkeypatch):
    monkeypatch.setitem(sys.modules, "psutil", None)  # import raises ImportError
    r = try_fast_sysinfo(make_h(kinds=("ram",)), "ram")
    assert "nije dostupno" in r["say"]


def test_ram_garbage_meminfo_value_falls_back(procfs, monkeypatch):
    procfs["/proc/meminfo"] = "MemTotal: abc kB\n"
    _fake_psutil(monkeypatch, exc=RuntimeError("no"))
    r = try_fast_sysinfo(make_h(kinds=("ram",)), "ram")
    assert "nije dostupno" in r["say"]


# ---------- cpu ----------

def test_cpu_values():
    h = make_h(kinds=("cpu",), os=FakeOS(cpus=4, load=(2.0, 1.5, 0.25)))
    r = try_fast_sysinfo(h, "cpu")
    assert r["say"] == "CPU: 4 jezgri, load 2.00 1.50 0.25 (50% po jezgru)"
    assert r["evidence_sources"] == [{"type": "sysinfo", "metric": "cpu", "cpus": 4,
                                      "load": [2.0, 1.5, 0.25], "pct": 50.0}]


def test_cpu_count_none_defaults_one():
    h = make_h(kinds=("cpu",), os=FakeOS(cpus=None, load=(0.5, 0.5, 0.5)))
    r = try_fast_sysinfo(h, "cpu")
    assert r["say"].startswith("CPU: 1 jezgri, load 0.50")
    assert r["evidence_sources"][0]["pct"] == 50.0


def test_cpu_getloadavg_exception_zeros():
    h = make_h(kinds=("cpu",), os=FakeOS(cpus=2, load_exc=OSError("x")))
    r = try_fast_sysinfo(h, "cpu")
    assert r["say"] == "CPU: 2 jezgri, load 0.00 0.00 0.00 (0%% po jezgru)".replace("%%", "%")
    assert r["evidence_sources"][0]["load"] == [0.0, 0.0, 0.0]


def test_cpu_count_exception_returns_error():
    class BadOS(FakeOS):
        def cpu_count(self):
            raise RuntimeError("nocpu")

    r = try_fast_sysinfo(make_h(kinds=("cpu",), os=BadOS()), "cpu")
    assert r["ok"] is False and r["say"] == "Sysinfo error: nocpu"


# ---------- uptime ----------

def test_uptime_value(procfs):
    procfs["/proc/uptime"] = "3661.55 12345.6\n"
    h = make_h(kinds=("uptime",))
    r = try_fast_sysinfo(h, "up")
    assert h.up_calls == [3661.55]
    assert r["say"] == "Uptime: UP<3661.55>"
    assert r["evidence_sources"] == [{"type": "sysinfo", "metric": "uptime", "seconds": 3661}]


def test_uptime_missing_file_zero(procfs):
    h = make_h(kinds=("uptime",))
    r = try_fast_sysinfo(h, "up")
    assert h.up_calls == [0.0]
    assert r["evidence_sources"][0]["seconds"] == 0


def test_uptime_empty_and_garbage(procfs):
    procfs["/proc/uptime"] = ""
    h = make_h(kinds=("uptime",))
    try_fast_sysinfo(h, "up")
    procfs["/proc/uptime"] = "garbage"
    try_fast_sysinfo(h, "up")
    assert h.up_calls == [0.0, 0.0]


def test_fmt_uptime_exception_returns_error(procfs):
    h = make_h(kinds=("uptime",))
    h._fmt_uptime = lambda s: (_ for _ in ()).throw(ValueError("fmt"))
    r = try_fast_sysinfo(h, "up")
    assert r["ok"] is False and r["say"] == "Sysinfo error: fmt"


# ---------- combinations ----------

def test_all_kinds_order_follows_code_not_kinds(procfs):
    procfs["/proc/meminfo"] = MEMINFO
    procfs["/proc/uptime"] = "60.0 1.0"
    kinds = ["uptime", "cpu", "ram", "disk"]
    r = try_fast_sysinfo(make_h(kinds=kinds), "all")
    lines = r["say"].split("\n")
    assert [l.split(":")[0] for l in lines] == ["Disk (/)", "RAM", "CPU", "Uptime"]
    assert [e["metric"] for e in r["evidence_sources"]] == ["disk", "ram", "cpu", "uptime"]
    assert r["trajectory"][0]["args"]["metrics"] == kinds


@pytest.mark.parametrize("kinds,metrics", [
    (("disk", "cpu"), ["disk", "cpu"]),
    (("ram", "uptime"), ["ram", "uptime"]),
    (("cpu", "uptime"), ["cpu", "uptime"]),
    (("disk", "ram"), ["disk", "ram"]),
])
def test_pairs(procfs, kinds, metrics):
    procfs["/proc/meminfo"] = MEMINFO
    procfs["/proc/uptime"] = "5 5"
    r = try_fast_sysinfo(make_h(kinds=kinds), "x")
    assert [e["metric"] for e in r["evidence_sources"]] == metrics
    assert len(r["say"].split("\n")) == 2


def test_unknown_kind_mixed_with_known():
    r = try_fast_sysinfo(make_h(kinds=("gpu", "disk")), "x")
    assert r["say"].startswith("Disk (/)")
    assert r["trajectory"][0]["args"]["metrics"] == ["gpu", "disk"]


# ---------- timing ----------

def test_ms_computed_from_fake_time():
    r = try_fast_sysinfo(make_h(time=FakeTime((10.0, 10.0049))), "x")
    assert r["ms"] == 4


def test_time_called_twice_on_success_once_on_none():
    h = make_h()
    try_fast_sysinfo(h, "x")
    assert h.time.calls == 2
    h2 = make_h(kinds=())
    try_fast_sysinfo(h2, "x")
    assert h2.time.calls == 1


def test_error_path_no_second_time_call():
    h = make_h(shutil=FakeShutil(exc=RuntimeError("e")))
    try_fast_sysinfo(h, "x")
    assert h.time.calls == 1


# ---------- wrapper ----------

SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
WRAP = ("def try_fast_sysinfo(text):\n"
        "    return try_fast_sysinfo_core(sys.modules[__name__], text)")


def test_wrapper_source_delegates():
    assert "from gama_try_fast_sysinfo import try_fast_sysinfo as try_fast_sysinfo_core" in SRC
    assert WRAP in SRC


def test_wrapper_forwards_module_and_text(monkeypatch):
    seen = []
    import gama_try_fast_sysinfo as core

    mod = types.ModuleType("fake_harness_sysinfo_wrapper")

    def fake_core(harness, text):
        seen.append((harness, text))
        return {"sentinel": text}

    mod.sys = sys
    mod.try_fast_sysinfo_core = fake_core
    exec(WRAP, mod.__dict__)
    monkeypatch.setitem(sys.modules, mod.__name__, mod)
    assert mod.try_fast_sysinfo("kolko diska") == {"sentinel": "kolko diska"}
    assert seen == [(mod, "kolko diska")]
    assert core.try_fast_sysinfo is try_fast_sysinfo


def test_wrapper_end_to_end_with_fake_module(monkeypatch):
    mod = types.ModuleType("fake_harness_sysinfo_e2e")
    h = make_h(kinds=("cpu",))
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_sysinfo_core = try_fast_sysinfo
    exec(WRAP, mod.__dict__)
    monkeypatch.setitem(sys.modules, mod.__name__, mod)
    r = mod.try_fast_sysinfo("cpu")
    assert r["say"].startswith("CPU: 4 jezgri")
    assert mod.q_calls == ["cpu"]
