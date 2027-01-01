"""Compatibility shim; implementation lives in gama_core.agent.run_agent_capped.

Aliased in sys.modules so legacy `import gama_run_agent_capped` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import run_agent_capped as _impl
_sys.modules[__name__] = _impl
