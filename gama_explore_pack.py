"""Compatibility shim; implementation lives in gama_core.tools.explore_pack.

Aliased in sys.modules so legacy `import gama_explore_pack` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import explore_pack as _impl
_sys.modules[__name__] = _impl
