"""Compatibility shim; implementation lives in gama_core.tools.git_tool.

Aliased in sys.modules so legacy `import gama_git_tool` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import git_tool as _impl
_sys.modules[__name__] = _impl
