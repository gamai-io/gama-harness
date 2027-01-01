"""Compatibility shim; implementation lives in gama_core.llm.chat_only.

Aliased in sys.modules so legacy `import gama_chat_only` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import chat_only as _impl
_sys.modules[__name__] = _impl
