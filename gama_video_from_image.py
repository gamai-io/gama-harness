"""Compatibility shim; implementation lives in gama_core.media.video_from_image.

Aliased in sys.modules so legacy `import gama_video_from_image` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import video_from_image as _impl
_sys.modules[__name__] = _impl
