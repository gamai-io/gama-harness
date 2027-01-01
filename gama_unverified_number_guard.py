"""Compatibility shim; implementation lives in gama_core.business.unverified_number_guard.

Aliased in sys.modules so legacy `import gama_unverified_number_guard` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.business import unverified_number_guard as _impl
_sys.modules[__name__] = _impl
