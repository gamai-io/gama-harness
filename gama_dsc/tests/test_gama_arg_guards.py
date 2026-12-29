"""Extracted arg/model guards (gama_arg_guards)."""
import gama_arg_guards as ag
import gama_harness as g


def test_reexports_identity():
    assert g._SHELL_BAD is ag._SHELL_BAD
    assert g._shell_arg_ok is ag._shell_arg_ok
    assert g._model_ok is ag._model_ok


def test_shell_arg_ok():
    for good in ("", None, "simple", "path/to/file.txt", "a b c", "model-name_1.2"):
        assert ag._shell_arg_ok(good) is True, good
    for bad in ("a;b", "a&b", "a|b", "a`b", "a$b", "a<b", "a>b", "a(b)", "a{b}", "a\nb", "a\rb"):
        assert ag._shell_arg_ok(bad) is False, bad


def test_model_ok_safe_ids():
    for good in ("", "openrouter/deepseek/deepseek-v4.1-flash", "gpt-4o-mini", "a_b:c-1.2/x"):
        assert ag._model_ok(good) is True, good
    for bad in ("bad model", "a;b", "a|b", "a/b c", "foo\tbar", "foo\n", "foo\r"):
        assert ag._model_ok(bad) is False, bad


def test_input_bounds_error_helper():
    assert ag._input_bounds_error("hello", 32000) is None
    assert ag._input_bounds_error("a" * 10, 10) is None
    r = ag._input_bounds_error("a" * 11, 10)
    assert r and r[0] == 413 and "text prevelik (max 10 znakova)" in r[1]["err"]
    r2 = ag._input_bounds_error("a" * 60001, 200000)
    assert r2 and r2[0] == 413 and "text je predugacak" in r2[1]["err"]
    r3 = ag._input_bounds_error("!" * 2500, 32000)
    assert r3 and r3[0] == 413 and "not readable text" in r3[1]["err"]
    # helper must not throw on weird input
    assert ag._input_bounds_error(None, 32000) is None
