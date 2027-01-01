"""Compatibility shim; implementation lives in gama_core.storage.token_budget.

Aliased in sys.modules so legacy `import gama_token_budget` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import token_budget as _impl
_sys.modules[__name__] = _impl
