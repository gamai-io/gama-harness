"""Compatibility shim; implementation lives in gama_core.runtime.permissions.

Aliased in sys.modules so legacy `import gama_permissions` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import permissions as _impl
_sys.modules[__name__] = _impl
