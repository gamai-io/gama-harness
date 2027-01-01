"""Compatibility shim; implementation lives in gama_core.tools.repo_from_text.

Aliased in sys.modules so legacy `import gama_repo_from_text` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import repo_from_text as _impl
_sys.modules[__name__] = _impl
