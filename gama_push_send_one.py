"""Compatibility shim; implementation lives in gama_core.runtime.push_send_one.

Aliased in sys.modules so legacy `import gama_push_send_one` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import push_send_one as _impl
_sys.modules[__name__] = _impl
