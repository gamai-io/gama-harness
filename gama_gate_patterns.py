"""Compatibility shim; implementation lives in gama_core.security.gate_patterns.

Aliased in sys.modules so legacy `import gama_gate_patterns` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.security import gate_patterns as _impl
_sys.modules[__name__] = _impl
