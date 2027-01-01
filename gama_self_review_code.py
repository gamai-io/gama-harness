"""Compatibility shim; implementation lives in gama_core.runtime.self_review_code.

Aliased in sys.modules so legacy `import gama_self_review_code` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import self_review_code as _impl
_sys.modules[__name__] = _impl
