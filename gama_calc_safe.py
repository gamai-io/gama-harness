"""Compatibility shim; implementation lives in gama_core.parsers.calc_safe.

Aliased in sys.modules so legacy `import gama_calc_safe` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import calc_safe as _impl
_sys.modules[__name__] = _impl
