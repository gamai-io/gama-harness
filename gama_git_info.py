"""Compatibility shim; implementation lives in gama_core.tools.git_info.

Aliased in sys.modules so legacy `import gama_git_info` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import git_info as _impl
_sys.modules[__name__] = _impl
