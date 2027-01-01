"""Compatibility shim; implementation lives in gama_core.validation.req_checklist.

Aliased in sys.modules so legacy `import gama_req_checklist` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import req_checklist as _impl
_sys.modules[__name__] = _impl
