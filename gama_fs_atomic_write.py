"""Compatibility shim; implementation lives in gama_core.tools.fs_atomic_write.

Aliased in sys.modules so legacy `import gama_fs_atomic_write` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import fs_atomic_write as _impl
_sys.modules[__name__] = _impl
