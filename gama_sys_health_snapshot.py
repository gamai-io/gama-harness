"""Compatibility shim; implementation lives in gama_core.text.sys_health_snapshot.

Aliased in sys.modules so legacy `import gama_sys_health_snapshot` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import sys_health_snapshot as _impl
_sys.modules[__name__] = _impl
