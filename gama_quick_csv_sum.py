"""Compatibility shim; implementation lives in gama_core.business.quick_csv_sum.

Aliased in sys.modules so legacy `import gama_quick_csv_sum` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.business import quick_csv_sum as _impl
_sys.modules[__name__] = _impl
