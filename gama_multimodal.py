"""Compatibility shim; implementation lives in gama_core.media.multimodal.

Aliased in sys.modules so legacy `import gama_multimodal` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import multimodal as _impl
_sys.modules[__name__] = _impl
