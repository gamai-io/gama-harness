"""Compatibility shim; implementation lives in gama_core.runtime.permission_modes.

Aliased in sys.modules so legacy `import gama_permission_modes` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import permission_modes as _impl
_sys.modules[__name__] = _impl
