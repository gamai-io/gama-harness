"""Compatibility shim; implementation lives in gama_core.tools.quick_file_create.

Aliased in sys.modules so legacy `import gama_quick_file_create` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import quick_file_create as _impl
_sys.modules[__name__] = _impl
