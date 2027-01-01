"""Compatibility shim; implementation lives in gama_core.text.ui_human_result.

Aliased in sys.modules so legacy `import gama_ui_human_result` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import ui_human_result as _impl
_sys.modules[__name__] = _impl
