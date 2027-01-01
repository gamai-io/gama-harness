"""Compatibility shim; implementation lives in gama_core.business.ponuda_parse_items.

Aliased in sys.modules so legacy `import gama_ponuda_parse_items` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.business import ponuda_parse_items as _impl
_sys.modules[__name__] = _impl
