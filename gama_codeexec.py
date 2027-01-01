"""Compatibility shim; implementation lives in gama_core.runtime.codeexec.

Aliased in sys.modules so legacy `import gama_codeexec` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import codeexec as _impl
_sys.modules[__name__] = _impl
