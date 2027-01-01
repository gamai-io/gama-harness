"""Compatibility shim; implementation lives in gama_core.text.trace_html.

Aliased in sys.modules so legacy `import gama_trace_html` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import trace_html as _impl
_sys.modules[__name__] = _impl
