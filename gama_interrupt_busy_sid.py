"""Compatibility shim; implementation lives in gama_core.agent.interrupt_busy_sid.

Aliased in sys.modules so legacy `import gama_interrupt_busy_sid` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import interrupt_busy_sid as _impl
_sys.modules[__name__] = _impl
