"""Compatibility shim; implementation lives in gama_core.validation.claimed_symbols_missing.

Aliased in sys.modules so legacy `import gama_claimed_symbols_missing` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import claimed_symbols_missing as _impl
_sys.modules[__name__] = _impl
