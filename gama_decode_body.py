"""Compatibility shim; implementation lives in gama_core.web.decode_body.

Aliased in sys.modules so legacy `import gama_decode_body` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.web import decode_body as _impl
_sys.modules[__name__] = _impl
