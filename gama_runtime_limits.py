"""Compatibility shim; implementation lives in gama_core.runtime.runtime_limits.

Aliased in sys.modules so legacy `import gama_runtime_limits` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import runtime_limits as _impl
_sys.modules[__name__] = _impl
