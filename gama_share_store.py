"""Compatibility shim; implementation lives in gama_core.integrations.share_store.

Aliased in sys.modules so legacy `import gama_share_store` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import share_store as _impl
_sys.modules[__name__] = _impl
