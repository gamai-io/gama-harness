"""Compatibility shim; implementation lives in gama_core.text.missing_import.

Aliased in sys.modules so legacy `import gama_missing_import` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import missing_import as _impl
_sys.modules[__name__] = _impl
