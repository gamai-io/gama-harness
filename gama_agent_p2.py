"""Compatibility shim; implementation lives in gama_core.agent.agent_p2.

Aliased in sys.modules so legacy `import gama_agent_p2` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import agent_p2 as _impl
_sys.modules[__name__] = _impl
