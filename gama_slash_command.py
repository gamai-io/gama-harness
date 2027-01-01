"""Compatibility shim; implementation lives in gama_core.text.slash_command.

Aliased in sys.modules so legacy `import gama_slash_command` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import slash_command as _impl
_sys.modules[__name__] = _impl
