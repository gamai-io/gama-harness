"""Compatibility shim; implementation lives in gama_core.media.comfy_img.

Aliased in sys.modules so legacy `import gama_comfy_img` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import comfy_img as _impl
_sys.modules[__name__] = _impl
