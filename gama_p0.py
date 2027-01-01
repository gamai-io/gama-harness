"""Compatibility shim; implementation lives in gama_core.runtime.p0.

Aliased in sys.modules so legacy `import gama_p0` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import p0 as _impl
_sys.modules[__name__] = _impl
