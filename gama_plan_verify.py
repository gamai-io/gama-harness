"""Compatibility shim; implementation lives in gama_core.agent.plan_verify.

Aliased in sys.modules so legacy `import gama_plan_verify` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import plan_verify as _impl
_sys.modules[__name__] = _impl
