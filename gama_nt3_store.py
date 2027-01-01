"""Compatibility shim; implementation lives in gama_core.storage.nt3_store.

Aliased in sys.modules so legacy `import gama_nt3_store` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import nt3_store as _impl
_sys.modules[__name__] = _impl
