"""Compatibility shim; implementation lives in gama_core.security.rbac.

Aliased in sys.modules so legacy `import gama_rbac` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.security import rbac as _impl
_sys.modules[__name__] = _impl
