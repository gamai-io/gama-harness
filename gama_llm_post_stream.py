"""Compatibility shim; implementation lives in gama_core.llm.llm_post_stream.

Aliased in sys.modules so legacy `import gama_llm_post_stream` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import llm_post_stream as _impl
_sys.modules[__name__] = _impl
