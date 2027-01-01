"""Compatibility shim; implementation lives in gama_core.tools.prefetch_files.

Aliased in sys.modules so legacy `import gama_prefetch_files` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import prefetch_files as _impl
_sys.modules[__name__] = _impl
