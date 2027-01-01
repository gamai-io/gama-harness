"""Compatibility shim; implementation lives in gama_core.text.getattr_fix.

Aliased in sys.modules so legacy `import gama_getattr_fix` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import getattr_fix as _impl
_sys.modules[__name__] = _impl
