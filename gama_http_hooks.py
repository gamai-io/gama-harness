"""Compatibility shim; implementation lives in gama_core.runtime.http_hooks.

Aliased in sys.modules so legacy `import gama_http_hooks` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import http_hooks as _impl
_sys.modules[__name__] = _impl
