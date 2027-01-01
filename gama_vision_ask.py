"""Compatibility shim; implementation lives in gama_core.media.vision_ask.

Aliased in sys.modules so legacy `import gama_vision_ask` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import vision_ask as _impl
_sys.modules[__name__] = _impl
