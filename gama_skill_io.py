"""Compatibility shim; implementation lives in gama_core.integrations.skill_io.

Aliased in sys.modules so legacy `import gama_skill_io` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import skill_io as _impl
_sys.modules[__name__] = _impl
