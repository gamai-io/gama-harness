"""Compatibility shim; implementation lives in gama_core.integrations.agent_defs.

Aliased in sys.modules so legacy `import gama_agent_defs` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import agent_defs as _impl
_sys.modules[__name__] = _impl
