"""Compatibility shim; implementation lives in gama_core.validation.citation_gate.

Aliased in sys.modules so legacy `import gama_citation_gate` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import citation_gate as _impl
_sys.modules[__name__] = _impl
