"""Compatibility shim; implementation lives in gama_core.validation.pm_fallback.

Aliased in sys.modules so legacy `import gama_pm_fallback` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import pm_fallback as _impl
_sys.modules[__name__] = _impl
