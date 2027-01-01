"""Compatibility shim; implementation lives in gama_core.runtime.decision_context.

Aliased in sys.modules so legacy `import gama_decision_context` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import decision_context as _impl
_sys.modules[__name__] = _impl
