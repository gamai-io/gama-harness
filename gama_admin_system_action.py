"""Compatibility shim; implementation lives in gama_core.runtime.admin_system_action.

Aliased in sys.modules so legacy `import gama_admin_system_action` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import admin_system_action as _impl
_sys.modules[__name__] = _impl
