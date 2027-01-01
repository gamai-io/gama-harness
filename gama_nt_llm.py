"""Compatibility shim; implementation lives in gama_core.tools.nt_llm.

Aliased in sys.modules so legacy `import gama_nt_llm` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt_llm as _impl
_sys.modules[__name__] = _impl
