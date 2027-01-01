"""Compatibility shim; implementation lives in gama_core.integrations.skills_admin.

Aliased in sys.modules so legacy `import gama_skills_admin` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import skills_admin as _impl
_sys.modules[__name__] = _impl
