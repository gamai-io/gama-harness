"""Compatibility shim; implementation lives in gama_core.web.fetch_pdf_text.

Aliased in sys.modules so legacy `import gama_fetch_pdf_text` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.web import fetch_pdf_text as _impl
_sys.modules[__name__] = _impl
