"""Compatibility shim; implementation lives in gama_core.media.vision_local_vl.

Aliased in sys.modules so legacy `import gama_vision_local_vl` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import vision_local_vl as _impl
_sys.modules[__name__] = _impl
