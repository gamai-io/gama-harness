"""Compatibility shim; implementation lives in gama_core.media.image_gen.

Aliased in sys.modules so legacy `import gama_image_gen` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import image_gen as _impl
_sys.modules[__name__] = _impl
