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
