"""Compatibility shim; implementation lives in gama_core.utils.plugin_validate_args.

Aliased in sys.modules so legacy `import gama_plugin_validate_args` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.utils import plugin_validate_args as _impl
_sys.modules[__name__] = _impl
