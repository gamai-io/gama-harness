"""Compatibility shim; implementation lives in gama_core.media.media_attach_block.

Aliased in sys.modules so legacy `import gama_media_attach_block` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import media_attach_block as _impl
_sys.modules[__name__] = _impl
