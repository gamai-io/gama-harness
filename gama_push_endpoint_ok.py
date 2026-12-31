"""Compatibility shim; implementation lives in gama_core.parsers.push_endpoint_ok.

Aliased in sys.modules so legacy `import gama_push_endpoint_ok` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import push_endpoint_ok as _impl
_sys.modules[__name__] = _impl
