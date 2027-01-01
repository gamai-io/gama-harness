"""Compatibility shim; implementation lives in gama_core.validation.prompt_guard.

Aliased in sys.modules so legacy `import gama_prompt_guard` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import prompt_guard as _impl
_sys.modules[__name__] = _impl
