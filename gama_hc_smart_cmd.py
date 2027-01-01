"""Compatibility shim; implementation lives in gama_core.integrations.hc_smart_cmd.

Aliased in sys.modules so legacy `import gama_hc_smart_cmd` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import hc_smart_cmd as _impl
_sys.modules[__name__] = _impl
