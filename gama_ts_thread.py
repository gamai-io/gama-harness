"""Compatibility shim; implementation lives in gama_core.runtime.ts_thread.

Aliased in sys.modules so legacy `import gama_ts_thread` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import ts_thread as _impl
_sys.modules[__name__] = _impl
