"""Compatibility shim; implementation lives in gama_core.llm.token_ledger.

Aliased in sys.modules so legacy `import gama_token_ledger` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import token_ledger as _impl
_sys.modules[__name__] = _impl
