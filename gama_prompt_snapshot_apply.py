"""Compatibility shim; implementation lives in gama_core.text.prompt_snapshot_apply.

Aliased in sys.modules so legacy `import gama_prompt_snapshot_apply` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import prompt_snapshot_apply as _impl
_sys.modules[__name__] = _impl
