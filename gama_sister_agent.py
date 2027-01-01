"""Compatibility shim; implementation lives in gama_core.integrations.sister_agent.

Aliased in sys.modules so legacy `import gama_sister_agent` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import sister_agent as _impl
_sys.modules[__name__] = _impl
