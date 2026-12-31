"""Compatibility shim; implementation lives in gama_core.utils.route_phase.

Aliased in sys.modules so legacy `import gama_route_phase` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.utils import route_phase as _impl
_sys.modules[__name__] = _impl
