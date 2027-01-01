"""Compatibility shim; implementation lives in gama_core.plugins.plugin_validate.

Aliased in sys.modules so legacy `import gama_plugin_validate` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.plugins import plugin_validate as _impl
_sys.modules[__name__] = _impl
