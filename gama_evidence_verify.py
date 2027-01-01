"""Compatibility shim; implementation lives in gama_core.validation.evidence_verify.

Aliased in sys.modules so legacy `import gama_evidence_verify` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import evidence_verify as _impl
_sys.modules[__name__] = _impl
