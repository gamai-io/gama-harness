"""Compatibility shim; implementation lives in gama_core.tools.nt_test_run.

Aliased in sys.modules so legacy `import gama_nt_test_run` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt_test_run as _impl
_sys.modules[__name__] = _impl
