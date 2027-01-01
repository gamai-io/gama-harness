"""Compatibility shim; implementation lives in gama_core.tools.nt_todo_write.

Aliased in sys.modules so legacy `import gama_nt_todo_write` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt_todo_write as _impl
_sys.modules[__name__] = _impl
