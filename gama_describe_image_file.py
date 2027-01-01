"""Compatibility shim; implementation lives in gama_core.media.describe_image_file.

Aliased in sys.modules so legacy `import gama_describe_image_file` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import describe_image_file as _impl
_sys.modules[__name__] = _impl
