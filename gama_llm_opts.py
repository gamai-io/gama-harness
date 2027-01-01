"""Compatibility shim; implementation lives in gama_core.llm.llm_opts.

Aliased in sys.modules so legacy `import gama_llm_opts` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import llm_opts as _impl
_sys.modules[__name__] = _impl
