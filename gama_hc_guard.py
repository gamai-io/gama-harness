"""Compatibility shim; implementation lives in gama_core.security.hc_guard.

Aliased in sys.modules so legacy `import gama_hc_guard` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.security import hc_guard as _impl
_sys.modules[__name__] = _impl
