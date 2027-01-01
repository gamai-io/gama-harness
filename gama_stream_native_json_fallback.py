"""Compatibility shim; implementation lives in gama_core.llm.stream_native_json_fallback.

Aliased in sys.modules so legacy `import gama_stream_native_json_fallback` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import stream_native_json_fallback as _impl
_sys.modules[__name__] = _impl
