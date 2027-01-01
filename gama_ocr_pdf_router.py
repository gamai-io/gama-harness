"""Compatibility shim; implementation lives in gama_core.media.ocr_pdf_router.

Aliased in sys.modules so legacy `import gama_ocr_pdf_router` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import ocr_pdf_router as _impl
_sys.modules[__name__] = _impl
