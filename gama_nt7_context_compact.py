"""Compatibility shim; implementation lives in gama_core.tools.nt7_context_compact.

Aliased in sys.modules so legacy `import gama_nt7_context_compact` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt7_context_compact as _impl
_sys.modules[__name__] = _impl
