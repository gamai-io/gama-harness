"""Compatibility shim; implementation lives in gama_core.fastpath.fastpath_unified.

Aliased in sys.modules so legacy `import gama_fastpath_unified` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.fastpath import fastpath_unified as _impl
_sys.modules[__name__] = _impl
