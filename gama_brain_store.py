"""Compatibility shim; implementation lives in gama_core.storage.brain_store.

Aliased in sys.modules so legacy `import gama_brain_store` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import brain_store as _impl
_sys.modules[__name__] = _impl
