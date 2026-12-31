"""Compatibility shim; implementation lives in gama_core.utils.p1.

Aliased in sys.modules so legacy `import gama_p1` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.utils import p1 as _impl
_sys.modules[__name__] = _impl
