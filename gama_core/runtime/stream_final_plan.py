"""Extracted from gama_harness (_stream_final_plan) into gama_core.runtime.stream_final_plan; live harness context resolved at call time."""


def _stream_final_plan(harness, _streamed, _say):
    """STREAM_CANON_V1: what to send at the end so the client has EXACTLY `_say`.

    ("delta", remainder) when the stream already sent a prefix; ("replace", _say) when the
    text differs (e.g. gate after live stream changes `say`); ("none", "") when the client
    already has the exact text. Does not buffer the stream — only the final frame.
    """
    h = harness
    _stx = str(_streamed or "")
    _say = str(_say or "")
    if _stx and _say.startswith(_stx):
        _rest = _say[len(_stx):]
        return ("delta", _rest) if _rest else ("none", "")
    if _stx != _say:
        return ("replace", _say)
    return ("none", "")

