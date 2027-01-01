"""Compatibility shim; implementation lives in gama_core.memory.global_fact_match.

Aliased in sys.modules so legacy `import gama_global_fact_match` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.memory import global_fact_match as _impl
_sys.modules[__name__] = _impl
