"""Compatibility shim; implementation lives in gama_core.web.http_json.

Aliased in sys.modules so legacy `import gama_http_json` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.web import http_json as _impl
_sys.modules[__name__] = _impl
