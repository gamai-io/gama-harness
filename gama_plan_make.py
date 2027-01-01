"""Compatibility shim; implementation lives in gama_core.agent.plan_make.

Aliased in sys.modules so legacy `import gama_plan_make` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import plan_make as _impl
_sys.modules[__name__] = _impl
