"""Compatibility shim; implementation lives in gama_core.tools.files_search.

Aliased in sys.modules so legacy `import gama_files_search` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import files_search as _impl
_sys.modules[__name__] = _impl
