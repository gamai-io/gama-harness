"""Compatibility shim; implementation lives in gama_core.media.nt3_board.

Aliased in sys.modules so legacy `import gama_nt3_board` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import nt3_board as _impl
_sys.modules[__name__] = _impl
