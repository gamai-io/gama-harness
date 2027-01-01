"""Compatibility shim; implementation lives in gama_core.llm.extract_text_toolcalls.

Aliased in sys.modules so legacy `import gama_extract_text_toolcalls` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import extract_text_toolcalls as _impl
_sys.modules[__name__] = _impl
