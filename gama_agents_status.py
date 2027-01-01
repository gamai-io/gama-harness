"""Compatibility shim; implementation lives in gama_core.agent.agents_status.

Aliased in sys.modules so legacy `import gama_agents_status` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import agents_status as _impl
_sys.modules[__name__] = _impl
