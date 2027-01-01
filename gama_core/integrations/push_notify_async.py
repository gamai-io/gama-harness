"""Extracted from gama_harness (_push_notify_async) into gama_core.integrations.push_notify_async; live harness context resolved at call time."""


def _push_notify_async(harness, title, body="", tag="gamacode", url="/ui"):
    """WEBPUSH_NOTIFY_V1: fire-and-forget push to subscribed devices (SW suppresses when app visible)."""
    h = harness
    _push_notify_sync = h._push_notify_sync
    _push_subs_get = h._push_subs_get
    threading = h.threading
    try:
        if not _push_subs_get():
            return
        threading.Thread(target=_push_notify_sync, args=(title, body, tag, url), daemon=True, name="webpush").start()
    except Exception:
        pass

