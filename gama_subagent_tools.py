"""Compatibility shim; implementation lives in gama_core.agent.subagent_tools.

Aliased in sys.modules so legacy `import gama_subagent_tools` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import subagent_tools as _impl
_sys.modules[__name__] = _impl
