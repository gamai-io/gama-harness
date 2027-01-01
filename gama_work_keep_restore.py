"""Compatibility shim; implementation lives in gama_core.agent.work_keep_restore.

Aliased in sys.modules so legacy `import gama_work_keep_restore` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import work_keep_restore as _impl
_sys.modules[__name__] = _impl
