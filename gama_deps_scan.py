"""Compatibility shim; implementation lives in gama_core.runtime.deps_scan.

Aliased in sys.modules so legacy `import gama_deps_scan` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import deps_scan as _impl
_sys.modules[__name__] = _impl
