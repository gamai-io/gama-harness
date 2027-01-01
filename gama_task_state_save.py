"""Compatibility shim; implementation lives in gama_core.storage.task_state_save.

Aliased in sys.modules so legacy `import gama_task_state_save` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import task_state_save as _impl
_sys.modules[__name__] = _impl
