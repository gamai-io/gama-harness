"""Compatibility shim; implementation lives in gama_core.web.fetch_page_text_ex.

Aliased in sys.modules so legacy `import gama_fetch_page_text_ex` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.web import fetch_page_text_ex as _impl
_sys.modules[__name__] = _impl
