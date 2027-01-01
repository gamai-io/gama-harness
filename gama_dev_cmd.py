"""Compatibility shim; implementation lives in gama_core.tools.dev_cmd.

Aliased in sys.modules so legacy `import gama_dev_cmd` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import dev_cmd as _impl
_sys.modules[__name__] = _impl
