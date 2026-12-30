"""Static checks for edit-and-resend UI (EDIT_RESEND_UI_V1)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_edit_resend_ui_markers_and_api():
    js = _read("app.js")
    assert "EDIT_RESEND_UI_V1" in js
    assert "function editAndResend(" in js
    assert '"/message/edit"' in js
    assert "Edit & resend" in js
    assert "Save & resend" in js
    # posts sid/index/text then reloads /session and resends via normal send()
    fn = js[js.index("function editAndResend("):js.index("function makeMsgActions(")]
    assert "sid: sid, index: idx, text: txt" in fn
    assert 'method: "POST"' in fn
    assert 'fetchJSON("/session?sid="' in fn
    assert "renderHistory(j)" in fn
    assert "send(txt, sid, [], { preserveInput: true })" in fn
    # guarded while a turn is active
    assert "st.sending || st.es || st.remoteActive" in fn
    # safe DOM only
    assert "innerHTML" not in fn
    assert "textContent" in fn


def test_edit_resend_ui_button_only_on_user_history_messages():
    js = _read("app.js")
    actions = js[js.index("function makeMsgActions("):js.index("/* ATTACH_MEDIA_RENDER_V1")]
    assert 'mk("Edit & resend"' in actions
    idx_edit = actions.index('mk("Edit & resend"')
    idx_fork = actions.index('mk("Fork before"')
    assert idx_edit < idx_fork  # inside role === "user" history branch


def test_edit_resend_css_and_proto_guard():
    css = _read("polish.css")
    assert "/* EDIT_RESEND_UI_V1 */" in css
    for needle in (".edit-resend-box", ".edit-resend-input", ".edit-resend-actions"):
        assert needle in css
    js = _read("app.js")
    assert "SESSION_TREE_PROTO_GUARD_V1" in js
    tree = js[js.index("function renderSessionTree("):js.index("function syncSessionSelect(")]
    assert "Object.create(null)" in tree
    assert "var byId = {}" not in tree and "var children = {}" not in tree
    # existing asset query version unchanged
    assert "/ui/app.js?v=20261230b" in _read("index.html")
