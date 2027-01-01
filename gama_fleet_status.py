"""Compatibility shim; implementation lives in gama_core.integrations.fleet_status.

Aliased in sys.modules so legacy `import gama_fleet_status` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import fleet_status as _impl
_sys.modules[__name__] = _impl
