"""Compatibility shim; implementation lives in gama_core.runtime.truth.

Aliased in sys.modules so legacy `import gama_truth` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import truth as _impl
_sys.modules[__name__] = _impl
