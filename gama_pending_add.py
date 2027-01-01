"""Compatibility shim; implementation lives in gama_core.validation.pending_add.

Aliased in sys.modules so legacy `import gama_pending_add` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import pending_add as _impl
_sys.modules[__name__] = _impl
