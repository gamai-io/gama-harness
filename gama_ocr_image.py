"""Compatibility shim; implementation lives in gama_core.media.ocr_image.

Aliased in sys.modules so legacy `import gama_ocr_image` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import ocr_image as _impl
_sys.modules[__name__] = _impl
