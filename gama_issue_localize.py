"""Compatibility shim; implementation lives in gama_core.text.issue_localize.

Aliased in sys.modules so legacy `import gama_issue_localize` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import issue_localize as _impl
_sys.modules[__name__] = _impl
