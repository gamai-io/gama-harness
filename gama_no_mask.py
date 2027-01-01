"""Compatibility shim; implementation lives in gama_core.validation.no_mask.

Aliased in sys.modules so legacy `import gama_no_mask` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import no_mask as _impl
_sys.modules[__name__] = _impl
