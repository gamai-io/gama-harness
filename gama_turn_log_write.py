"""Compatibility shim; implementation lives in gama_core.storage.turn_log_write.

Aliased in sys.modules so legacy `import gama_turn_log_write` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import turn_log_write as _impl
_sys.modules[__name__] = _impl
