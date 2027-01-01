"""Compatibility shim; implementation lives in gama_core.tools.nt6_rss.

Aliased in sys.modules so legacy `import gama_nt6_rss` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt6_rss as _impl
_sys.modules[__name__] = _impl
