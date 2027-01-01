"""Compatibility shim; implementation lives in gama_core.runtime.auto_diag.

Aliased in sys.modules so legacy `import gama_auto_diag` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import auto_diag as _impl
_sys.modules[__name__] = _impl
