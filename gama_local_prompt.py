"""Compatibility shim; implementation lives in gama_core.llm.local_prompt.

Aliased in sys.modules so legacy `import gama_local_prompt` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import local_prompt as _impl
_sys.modules[__name__] = _impl
