"""Compatibility shim; implementation lives in gama_core.integrations.vast_state_live.

Aliased in sys.modules so legacy `import gama_vast_state_live` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import vast_state_live as _impl
_sys.modules[__name__] = _impl
