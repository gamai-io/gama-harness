"""Compatibility shim; implementation lives in gama_core.web.http_client.

Aliased in sys.modules so legacy `import gama_http_client` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.web import http_client as _impl
_sys.modules[__name__] = _impl
