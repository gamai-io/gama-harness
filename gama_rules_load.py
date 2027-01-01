"""Compatibility shim; implementation lives in gama_core.text.rules_load.

Aliased in sys.modules so legacy `import gama_rules_load` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import rules_load as _impl
_sys.modules[__name__] = _impl
