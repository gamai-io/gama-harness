"""Compatibility shim; implementation lives in gama_core.text.prose_task.

Aliased in sys.modules so legacy `import gama_prose_task` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import prose_task as _impl
_sys.modules[__name__] = _impl
