"""Compatibility shim; implementation lives in gama_core.text.turnplan.

Aliased in sys.modules so legacy `import gama_turnplan` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import turnplan as _impl
_sys.modules[__name__] = _impl
