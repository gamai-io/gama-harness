"""Compatibility shim; implementation lives in gama_core.security.self_restart_guard.

Aliased in sys.modules so legacy `import gama_self_restart_guard` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.security import self_restart_guard as _impl
_sys.modules[__name__] = _impl
