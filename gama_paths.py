"""Compatibility shim; implementation lives in gama_core.utils.paths.

Aliased in sys.modules so legacy `import gama_paths` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.utils import paths as _impl
_sys.modules[__name__] = _impl
