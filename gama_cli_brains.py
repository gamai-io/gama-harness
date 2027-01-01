"""Compatibility shim; implementation lives in gama_core.runtime.cli_brains.

Aliased in sys.modules so legacy `import gama_cli_brains` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import cli_brains as _impl
_sys.modules[__name__] = _impl
