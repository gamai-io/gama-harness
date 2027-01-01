"""Compatibility shim; implementation lives in gama_core.fastpath.fast_code_sister.

Aliased in sys.modules so legacy `import gama_fast_code_sister` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.fastpath import fast_code_sister as _impl
_sys.modules[__name__] = _impl
