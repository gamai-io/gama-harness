"""Compatibility shim; implementation lives in gama_core.llm.litellm_code.

Aliased in sys.modules so legacy `import gama_litellm_code` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import litellm_code as _impl
_sys.modules[__name__] = _impl
