"""Extracted HC and SQL input guards (gama_hc_guard, gama_sql_guard)."""
import gama_hc_guard as hg
import gama_sql_guard as sg
import gama_harness as g


def test_reexports_identity():
    assert g._hc_guard_prog is hg._hc_guard_prog
    assert g._hc_guard_text is hg._hc_guard_text
    assert g._HC_PROG_RE is hg._HC_PROG_RE
    assert g._sql_guard is sg._sql_guard
    assert g._SQL_BAD_SUB is sg._SQL_BAD_SUB
    assert g._SQL_BAD_WORDS is sg._SQL_BAD_WORDS


def test_hc_guard_prog():
    assert hg._hc_guard_prog("notepad") == ("notepad", None)
    assert hg._hc_guard_prog("notepad --file test.txt")[0] == "notepad --file test.txt"
    assert hg._hc_guard_prog("") == (None, {"ok": False, "err": "no program"})
    assert hg._hc_guard_prog(None) == (None, {"ok": False, "err": "no program"})
    for bad in ("cmd; rm -rf /", "cmd|cat", "cmd$(id)", "cmd`id`", "cmd\nx", "a" * 201, "cmd&x", "cmd>x"):
        p, err = hg._hc_guard_prog(bad)
        assert p is None and err and err["ok"] is False, (bad, p, err)


def test_hc_guard_text():
    assert hg._hc_guard_text("Zdravo čćšžđ")[0] == "Zdravo čćšžđ"
    assert hg._hc_guard_text(None) == ("", None)
    for bad in ("x; rm", "x $HOME", "x `id`", "x | cat", "x < y", "x & y", "x > y"):
        t, err = hg._hc_guard_text(bad)
        assert t is None and err and err["ok"] is False, (bad, t, err)
    t, err = hg._hc_guard_text("123456", maxlen=5)
    assert t is None and "predugacak" in err["err"]


def test_sql_guard_accepts_readonly_select_with():
    assert sg._sql_guard("select 1") == (True, "")
    assert sg._sql_guard("  SELECT * FROM t;  ") == (True, "")
    assert sg._sql_guard("SELECT * FROM t;") == (True, "")
    assert sg._sql_guard("WITH x AS (SELECT 1) SELECT * FROM x") == (True, "")
    assert sg._sql_guard("with recursive r(n) as (select 1) select * from r")[0] is True


def test_sql_guard_rejects_writes_comments_multi_and_proc():
    bad = [
        "", None, "select 1; drop table users", "select 1 -- comment", "select /* hi */ 1",
        "insert into t values (1)", "update t set x=1", "delete from t", "drop table t",
        "alter table t add x int", "truncate table t", "create table t(x int)",
        "select * from openrowset('x')", "select xp_cmdshell('whoami')",
        "exec sp_configure 'x'", "select * into outfile '/tmp/x' from t",
        "select bulk insert t from 'f'", "backup database x to disk='x'",
    ]
    for q in bad:
        ok, err = sg._sql_guard(q)
        assert ok is False and err, (q, ok, err)
