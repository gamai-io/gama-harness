"""Compatibility shim; implementation lives in gama_core.parsers.vision_text.

Aliased in sys.modules so legacy `import gama_vision_text` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import vision_text as _impl
_sys.modules[__name__] = _impl
