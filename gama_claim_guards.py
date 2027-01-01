"""Compatibility shim; implementation lives in gama_core.validation.claim_guards.

Aliased in sys.modules so legacy `import gama_claim_guards` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import claim_guards as _impl
_sys.modules[__name__] = _impl
