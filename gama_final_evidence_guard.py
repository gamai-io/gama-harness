"""Compatibility shim; implementation lives in gama_core.validation.final_evidence_guard.

Aliased in sys.modules so legacy `import gama_final_evidence_guard` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import final_evidence_guard as _impl
_sys.modules[__name__] = _impl
