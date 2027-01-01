"""Compatibility shim; implementation lives in gama_core.agent.agent_stop.

Aliased in sys.modules so legacy `import gama_agent_stop` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import agent_stop as _impl
_sys.modules[__name__] = _impl
