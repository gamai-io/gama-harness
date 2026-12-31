"""Offline characterization tests for gama_ct_shell_targets.ct_shell_targets and harness wrapper g._ct_shell_targets."""
import os
import re
import types

import gama_ct_shell_targets as mod
import gama_harness as g


def _ns():
    return types.SimpleNamespace(
        _CT_CPMV_RE=g._CT_CPMV_RE,
        _CT_REDIR_RE=g._CT_REDIR_RE,
        _CT_RM_RE=g._CT_RM_RE,
        _CT_SED_I_RE=g._CT_SED_I_RE,
        _CT_TEE_RE=g._CT_TEE_RE,
        _re=re,
        os=os,
    )


def T(cmd, cwd="/base"):
    return mod.ct_shell_targets(_ns(), cmd, cwd=cwd)


def test_redirect_and_append():
    assert T("echo x > a.txt") == ["/base/a.txt"]
    assert T("echo x >> a.txt") == ["/base/a.txt"]
    assert T("echo x &> a.txt") == ["/base/a.txt"]


def test_absolute_and_relative():
    assert T("echo x > /etc/foo.conf") == ["/etc/foo.conf"]
    assert T("echo x > sub/../b.txt") == ["/base/b.txt"]


def test_tee():
    assert T("echo x | tee out.log") == ["/base/out.log"]
    assert T("echo x | tee -a out.log") == ["/base/out.log"]


def test_rm():
    assert T("rm -rf old.txt") == ["/base/old.txt"]
    assert T("rm a b/") == ["/base/a"]


def test_cp_mv():
    assert T("cp a.txt b.txt") == ["/base/b.txt"]
    assert T("mv a.txt b.txt") == ["/base/b.txt", "/base/a.txt"]
    assert T("cp a.txt dir/") == []
    assert T("cp only") == []


def test_sed_i():
    assert T("sed -i 's/a/b/' f.txt g.txt") == ["/base/f.txt", "/base/g.txt"]
    assert T("sed -i -e 's/a/b/' f.txt") == ["/base/f.txt"]


def test_filters_dev_vars_glob_backtick_fd():
    assert T("echo x > /dev/null") == []
    assert T("echo x 2>&1") == []
    assert T("echo x > $HOME/f") == []
    assert T("echo x > *.txt") == []
    assert T("echo x > `pwd`/f") == []
    assert T("echo x > f{1,2}") == []
    assert T("echo x > f[1]") == []
    assert T("echo x >& 2") == []


def test_quotes():
    assert T("echo x > 'my file.txt'") == ["/base/my file.txt"]
    assert T('echo x > "q.txt"') == ["/base/q.txt"]


def test_cwd_resolution_and_cd(tmp_path):
    (tmp_path / "proj").mkdir()
    assert T("cd proj && echo x > f", cwd=str(tmp_path)) == [str(tmp_path / "proj" / "f")]
    assert T("cd %s; echo x > f" % tmp_path, cwd="/base") == [str(tmp_path / "f")]
    assert T("cd nonexist && echo x > f", cwd=str(tmp_path)) == [str(tmp_path / "f")]
    assert T("cd $X && echo x > f", cwd=str(tmp_path)) == [str(tmp_path / "f")]


def test_cwd_default_uses_os_getcwd(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert mod.ct_shell_targets(_ns(), "echo x > f") == [os.path.join(os.getcwd(), "f")]
    assert mod.ct_shell_targets(_ns(), "echo x > f", cwd="") == [os.path.join(os.getcwd(), "f")]


def test_dedupe_order_and_cap():
    assert T("echo a > z; echo b > y; echo c > z") == ["/base/z", "/base/y"]
    cmd = "; ".join("echo x > f%d" % i for i in range(30))
    r = T(cmd)
    assert len(r) == 20 and r[0] == "/base/f0" and r[-1] == "/base/f19"


def test_non_string_and_errors():
    assert T(None) == []
    assert T("") == []
    assert T(123) == []
    bad = _ns()
    bad._CT_REDIR_RE = None
    assert mod.ct_shell_targets(bad, "echo x > f", cwd="/base") == []


def test_returns_list_of_str():
    r = T("echo x > a; echo y > b")
    assert isinstance(r, list) and all(isinstance(p, str) for p in r)


def test_wrapper_default_and_kwarg_forwarding(monkeypatch):
    calls = []

    def fake(h, cmd, cwd=None):
        calls.append((h, cmd, cwd))
        return ["ok"]

    monkeypatch.setattr(g, "_ct_shell_targets_core", fake)
    assert g._ct_shell_targets("c") == ["ok"]
    assert g._ct_shell_targets("c2", "/w") == ["ok"]
    assert g._ct_shell_targets("c3", cwd="/k") == ["ok"]
    assert calls[0][0] is g and calls[0][1:] == ("c", None)
    assert calls[1][1:] == ("c2", "/w")
    assert calls[2][1:] == ("c3", "/k")


def test_wrapper_real():
    assert g._ct_shell_targets("echo x > f.txt", cwd="/base") == ["/base/f.txt"]
