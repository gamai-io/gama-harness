"""Compatibility shim; implementation lives in gama_core.integrations.opencode_cli.

Aliased in sys.modules so legacy `import gama_opencode_cli` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import opencode_cli as _impl
_sys.modules[__name__] = _impl
