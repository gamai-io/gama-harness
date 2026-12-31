"""Compatibility shim; implementation lives in gama_core.utils.nt5_files.

Aliased in sys.modules so legacy `import gama_nt5_files` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.utils import nt5_files as _impl
_sys.modules[__name__] = _impl
