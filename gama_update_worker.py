"""Compatibility shim; implementation lives in gama_core.runtime.update_worker.

Aliased in sys.modules so legacy `import gama_update_worker` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import update_worker as _impl
_sys.modules[__name__] = _impl
