"""Compatibility shim; implementation lives in gama_core.runtime.cc_check_source.

Aliased in sys.modules so legacy `import gama_cc_check_source` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import cc_check_source as _impl
_sys.modules[__name__] = _impl
