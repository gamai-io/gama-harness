"""Compatibility shim; implementation lives in gama_core.validation.pending_apply.

Aliased in sys.modules so legacy `import gama_pending_apply` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import pending_apply as _impl
_sys.modules[__name__] = _impl
