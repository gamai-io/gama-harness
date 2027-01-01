"""Compatibility shim; implementation lives in gama_core.validation.review_gate_v2.

Aliased in sys.modules so legacy `import gama_review_gate_v2` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import review_gate_v2 as _impl
_sys.modules[__name__] = _impl
