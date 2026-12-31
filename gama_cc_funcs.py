"""Compatibility shim; implementation lives in gama_core.parsers.cc_funcs.

Aliased in sys.modules so legacy `import gama_cc_funcs` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import cc_funcs as _impl
_sys.modules[__name__] = _impl
