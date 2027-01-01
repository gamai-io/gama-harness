"""Compatibility shim; implementation lives in gama_core.agent.stall_guard_start.

Aliased in sys.modules so legacy `import gama_stall_guard_start` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import stall_guard_start as _impl
_sys.modules[__name__] = _impl
