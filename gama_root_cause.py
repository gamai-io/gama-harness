"""Compatibility shim; implementation lives in gama_core.text.root_cause.

Aliased in sys.modules so legacy `import gama_root_cause` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import root_cause as _impl
_sys.modules[__name__] = _impl
