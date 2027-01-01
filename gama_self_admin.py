"""Compatibility shim; implementation lives in gama_core.runtime.self_admin.

Aliased in sys.modules so legacy `import gama_self_admin` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import self_admin as _impl
_sys.modules[__name__] = _impl
