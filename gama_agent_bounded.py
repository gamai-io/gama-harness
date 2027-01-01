"""Compatibility shim; implementation lives in gama_core.agent.agent_bounded.

Aliased in sys.modules so legacy `import gama_agent_bounded` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import agent_bounded as _impl
_sys.modules[__name__] = _impl
