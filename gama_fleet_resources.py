"""Compatibility shim; implementation lives in gama_core.integrations.fleet_resources.

Aliased in sys.modules so legacy `import gama_fleet_resources` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import fleet_resources as _impl
_sys.modules[__name__] = _impl
