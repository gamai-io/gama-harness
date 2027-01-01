"""Compatibility shim; implementation lives in gama_core.business.numeric_claim_gate.

Aliased in sys.modules so legacy `import gama_numeric_claim_gate` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.business import numeric_claim_gate as _impl
_sys.modules[__name__] = _impl
