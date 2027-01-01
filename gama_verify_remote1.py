"""Compatibility shim; implementation lives in gama_core.validation.verify_remote1.

Aliased in sys.modules so legacy `import gama_verify_remote1` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import verify_remote1 as _impl
_sys.modules[__name__] = _impl
