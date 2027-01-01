"""Compatibility shim; implementation lives in gama_core.tools.sc_news_changelog.

Aliased in sys.modules so legacy `import gama_sc_news_changelog` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import sc_news_changelog as _impl
_sys.modules[__name__] = _impl
