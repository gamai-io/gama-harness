"""Compatibility shim; implementation lives in gama_core.agent.phase_tick.

Aliased in sys.modules so legacy `import gama_phase_tick` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import phase_tick as _impl
_sys.modules[__name__] = _impl
