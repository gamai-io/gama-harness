"""Compatibility shim; implementation lives in gama_core.runtime.budget_precheck.

Aliased in sys.modules so legacy `import gama_budget_precheck` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import budget_precheck as _impl
_sys.modules[__name__] = _impl
