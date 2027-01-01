"""Compatibility shim; implementation lives in gama_core.validation.claim_without_tools.

Aliased in sys.modules so legacy `import gama_claim_without_tools` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import claim_without_tools as _impl
_sys.modules[__name__] = _impl
