"""Compatibility shim; implementation lives in gama_core.llm.route_v2.

Aliased in sys.modules so legacy `import gama_route_v2` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import route_v2 as _impl
_sys.modules[__name__] = _impl
