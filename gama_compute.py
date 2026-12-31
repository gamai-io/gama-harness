"""Compatibility shim; implementation lives in gama_core.utils.compute.

Aliased in sys.modules so legacy `import gama_compute` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.utils import compute as _impl
_sys.modules[__name__] = _impl
