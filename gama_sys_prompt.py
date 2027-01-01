"""Compatibility shim; implementation lives in gama_core.text.sys_prompt.

Aliased in sys.modules so legacy `import gama_sys_prompt` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import sys_prompt as _impl
_sys.modules[__name__] = _impl
