"""Compatibility shim; implementation lives in gama_core.integrations.harbor_bridge_call.

Aliased in sys.modules so legacy `import gama_harbor_bridge_call` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import harbor_bridge_call as _impl
_sys.modules[__name__] = _impl
