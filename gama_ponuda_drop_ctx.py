"""Compatibility shim; implementation lives in gama_core.business.ponuda_drop_ctx.

Aliased in sys.modules so legacy `import gama_ponuda_drop_ctx` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.business import ponuda_drop_ctx as _impl
_sys.modules[__name__] = _impl
