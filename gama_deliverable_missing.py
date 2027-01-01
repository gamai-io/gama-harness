"""Compatibility shim; implementation lives in gama_core.validation.deliverable_missing.

Aliased in sys.modules so legacy `import gama_deliverable_missing` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import deliverable_missing as _impl
_sys.modules[__name__] = _impl
