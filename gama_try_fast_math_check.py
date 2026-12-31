"""Compatibility shim; implementation lives in gama_core.utils.try_fast_math_check."""
from gama_core.utils import try_fast_math_check as _impl
for _k, _v in vars(_impl).items():
    if _k not in ("__name__", "__loader__", "__package__", "__spec__", "__file__", "__cached__", "__builtins__"):
        globals()[_k] = _v
del _impl, _k, _v
