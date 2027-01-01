"""Compatibility shim; implementation lives in gama_core.runtime.update_check.

Aliased in sys.modules so legacy `import gama_update_check` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import update_check as _impl
_sys.modules[__name__] = _impl
