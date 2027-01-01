"""Compatibility shim; implementation lives in gama_core.plugins.plugin_call.

Aliased in sys.modules so legacy `import gama_plugin_call` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.plugins import plugin_call as _impl
_sys.modules[__name__] = _impl
