"""Compatibility shim; implementation lives in gama_core.validation.udiff_repair.

Aliased in sys.modules so legacy `import gama_udiff_repair` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import udiff_repair as _impl
_sys.modules[__name__] = _impl
