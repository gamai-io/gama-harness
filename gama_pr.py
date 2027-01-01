"""Compatibility shim; implementation lives in gama_core.integrations.pr.

Aliased in sys.modules so legacy `import gama_pr` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import pr as _impl
_sys.modules[__name__] = _impl
