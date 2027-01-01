"""Compatibility shim; implementation lives in gama_core.tools.code_constraint_gate.

Aliased in sys.modules so legacy `import gama_code_constraint_gate` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import code_constraint_gate as _impl
_sys.modules[__name__] = _impl
