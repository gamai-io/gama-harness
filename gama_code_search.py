"""Compatibility shim; implementation lives in gama_core.tools.code_search.

Aliased in sys.modules so legacy `import gama_code_search` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import code_search as _impl
_sys.modules[__name__] = _impl
