"""Compatibility shim; implementation lives in gama_core.tools.project_rules_for.

Aliased in sys.modules so legacy `import gama_project_rules_for` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import project_rules_for as _impl
_sys.modules[__name__] = _impl
