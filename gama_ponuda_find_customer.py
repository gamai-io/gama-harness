"""Compatibility shim; implementation lives in gama_core.business.ponuda_find_customer.

Aliased in sys.modules so legacy `import gama_ponuda_find_customer` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.business import ponuda_find_customer as _impl
_sys.modules[__name__] = _impl
