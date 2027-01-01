"""Compatibility shim; implementation lives in gama_core.tools.nt4_llm.

Aliased in sys.modules so legacy `import gama_nt4_llm` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt4_llm as _impl
_sys.modules[__name__] = _impl
