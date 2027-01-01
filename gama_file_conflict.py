"""Compatibility shim; implementation lives in gama_core.storage.file_conflict.

Aliased in sys.modules so legacy `import gama_file_conflict` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import file_conflict as _impl
_sys.modules[__name__] = _impl
