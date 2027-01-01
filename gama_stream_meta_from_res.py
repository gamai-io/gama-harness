"""Compatibility shim; implementation lives in gama_core.llm.stream_meta_from_res.

Aliased in sys.modules so legacy `import gama_stream_meta_from_res` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import stream_meta_from_res as _impl
_sys.modules[__name__] = _impl
