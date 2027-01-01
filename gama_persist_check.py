"""Compatibility shim; implementation lives in gama_core.tools.persist_check.

Aliased in sys.modules so legacy `import gama_persist_check` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import persist_check as _impl
_sys.modules[__name__] = _impl
