"""Compatibility shim; implementation lives in gama_core.fastpath.fast_gui.

Aliased in sys.modules so legacy `import gama_fast_gui` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.fastpath import fast_gui as _impl
_sys.modules[__name__] = _impl
