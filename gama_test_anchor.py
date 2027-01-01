"""Compatibility shim; implementation lives in gama_core.validation.test_anchor.

Aliased in sys.modules so legacy `import gama_test_anchor` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import test_anchor as _impl
_sys.modules[__name__] = _impl
