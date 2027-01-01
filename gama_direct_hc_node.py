"""Compatibility shim; implementation lives in gama_core.integrations.direct_hc_node.

Aliased in sys.modules so legacy `import gama_direct_hc_node` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import direct_hc_node as _impl
_sys.modules[__name__] = _impl
