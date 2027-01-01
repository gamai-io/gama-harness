"""Compatibility shim; implementation lives in gama_core.validation.test_fail_digest.

Aliased in sys.modules so legacy `import gama_test_fail_digest` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import test_fail_digest as _impl
_sys.modules[__name__] = _impl
