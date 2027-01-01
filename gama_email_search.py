"""Compatibility shim; implementation lives in gama_core.web.email_search.

Aliased in sys.modules so legacy `import gama_email_search` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.web import email_search as _impl
_sys.modules[__name__] = _impl
