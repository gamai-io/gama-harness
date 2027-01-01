"""Compatibility shim; implementation lives in gama_core.media.shot_describe.

Aliased in sys.modules so legacy `import gama_shot_describe` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import shot_describe as _impl
_sys.modules[__name__] = _impl
