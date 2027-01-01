"""Compatibility shim; implementation lives in gama_core.text.turn.

Aliased in sys.modules so legacy `import gama_turn` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import turn as _impl
_sys.modules[__name__] = _impl
