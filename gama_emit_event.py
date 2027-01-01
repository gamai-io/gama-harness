"""Compatibility shim; implementation lives in gama_core.runtime.emit_event.

Aliased in sys.modules so legacy `import gama_emit_event` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import emit_event as _impl
_sys.modules[__name__] = _impl
