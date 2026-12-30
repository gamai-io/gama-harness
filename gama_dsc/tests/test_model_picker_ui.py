"""Static regression checks for the distinct model picker UI and streaming guards."""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _read(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


def test_model_menu_markup_and_aria():
    html = _read("index.html")
    assert 'id="modelPill"' in html
    assert 'id="modelPillLabel"' in html
    assert 'id="modelPillProv"' in html
    assert 'id="modelMenu" class="model-menu" role="dialog" aria-label="Choose model" hidden' in html
    assert ('id="modelFilter" type="search"' in html
            and 'role="combobox" aria-expanded="true" aria-controls="modelMenuList" aria-autocomplete="list"' in html)
    assert 'id="modelMenuList" class="model-menu-list" role="listbox"' in html
    assert 'id="modelMenuClose"' in html
    # query strings used by test_ui_i18n must not change
    assert "/ui/i18n.js?v=20261230a" in html
    assert "/ui/app.js?v=20261230a" in html


def test_model_row_and_group_accessibility():
    js = _read("app.js")
    group = js[js.index("function modelGroup("):js.index("function modelVisibleRows(")]
    assert 'el("div", "model-menu-group")' in group
    assert 'document.createElement("details")' not in group
    assert 'setAttribute("role", "group")' in group
    assert 'setAttribute("aria-label"' in group
    assert 'setAttribute("role", "presentation")' in group
    assert "details" not in group and "summary" not in group
    assert "open" not in group.split("\n")[0]
    assert "modelGroup(key, grouped[key], cur)" in js
    assert "modelGroup(key, grouped[key], cur, i === 0)" not in js

    row = js[js.index("function modelRow("):js.index("function modelHead(")]
    assert 'row.id = "mm-" + (_modelRowSeq++)' in row
    assert "_modelRowSeq = 0;" in js
    assert 'setAttribute("role", "option")' in row
    assert 'setAttribute("aria-selected", sel ? "true" : "false")' in row
    assert 'row.setAttribute("data-value", e.id)' in row
    assert 'row.title = _titleBits.join(" · ") || e.id || e.label' in row
    assert "e.id !== e.label" in row and "_titleBits.push(e.id)" in row
    assert '"model-item model-menu-item" + (sel ? " selected" : "")' in row
    assert "lab.style" not in row and "code.style" not in row
    assert "prov.style" not in row and "meta.style" not in row
    assert '"model-menu-prov"' in row and '"model-menu-meta"' in row
    assert '"model-menu-id"' in row


def test_model_set_active_uses_kbd_not_selection():
    js = _read("app.js")
    seg = js[js.index("function modelSetActive("):js.index("function renderModelMenuList(")]
    assert 'classList.toggle("kbd", i === idx)' in seg
    assert "aria-activedescendant" in seg
    assert 'classList.toggle("active"' not in seg
    assert 'setAttribute("aria-selected"' not in seg
    assert "scrollIntoView" in seg
    # render resets keyboard cursor and clears stale activedescendant
    rend = js[js.index("function renderModelMenuList("):js.index("function openModelMenu(")]
    assert "_modelRowSeq = 0;" in rend
    assert 'removeAttribute("aria-activedescendant")' in rend


def test_effort_chips_radiogroup_and_filter_preserved():
    js = _read("app.js")
    rend = js[js.index("function renderModelMenuList("):js.index("function openModelMenu(")]
    assert 'erow.setAttribute("role", "radiogroup")' in rend
    assert 'erow.setAttribute("aria-label", "Reasoning effort")' in rend
    assert 'b.setAttribute("role", "radio")' in rend
    assert 'b.setAttribute("aria-checked", curE === ef ? "true" : "false")' in rend
    assert 'renderModelMenuList(_f ? _f.value : "")' in rend
    assert "erow.style.cssText" not in rend
    assert "b.style.cssText" not in rend
    assert 'role", "option"' not in rend
    assert 'aria-selected' not in rend


def test_model_picker_localized_labels_and_pill():
    js = _read("app.js")
    assert 'function _uiT(en, bs)' in js
    assert '_uiT("Recent", "Nedavni")' in js
    assert 'modelSection("Nedavni"' not in js
    assert '_uiT("auto", "automatski")' in js
    assert 'provider = "automatski"' not in js
    assert '_uiT("no models", "nema modela")' in js
    assert '_uiT("no results", "nema rezultata")' in js
    assert '_uiT("0 models", "0 modela")' in js
    assert 'count.textContent = "0 modela"' not in js
    sync = js[js.index("function syncModelPillLabel("):js.index("function modelMenuOpen(")]
    assert 'getElementById' not in sync  # uses $ helper
    assert '"modelPillProv"' in sync
    assert 'pill.setAttribute("aria-label", _tip)' in sync
    assert 'pill.setAttribute("title", _tip)' in sync
    assert 'lab.textContent = _l' in sync


def test_model_menu_open_close_focus_and_expanded():
    js = _read("app.js")
    close = js[js.index("function closeModelMenu("):js.index("function modelReadJSON(")]
    assert "function closeModelMenu(restoreFocus)" in close
    assert 'filt.setAttribute("aria-expanded", "false")' in close
    assert "if (restoreFocus && pill)" in close and "pill.focus()" in close
    opn = js[js.index("function openModelMenu("):js.index("function chooseModel(")]
    assert 'filt.setAttribute("aria-expanded", "true")' in opn
    assert 'closeModelMenu(true)' in js
    assert 'closeModelMenu(false)' in js
    assert 'modelMenuClose' in js and 'closeModelMenu(true); });' in js
    # outside click must not steal focus
    assert 'closeModelMenu(false);\n    });' in js


def test_model_picker_css_block():
    css = _read("polish.css")
    assert "MODEL_PICKER_UI_V1" in css
    for needle in (
        ".model-menu-item.kbd",
        ".model-menu-item.selected",
        ".model-menu-head",
        ".model-menu-meta",
        ".model-menu-prov",
        ".model-effort-row",
        ".model-effort-item",
        '.model-effort-item[aria-checked="true"]',
        "#modelPill:focus-visible",
        ".model-menu-item:focus-visible",
        "--p-hover",
        "--p-panel",
        "--p-line",
        "--p-fg",
        "--c-accent",
        ".model-pill-prov",
    ):
        assert needle in css, needle
    tail = css[css.index("/* ===== MODEL_PICKER_UI_V1"):]
    assert "position:sticky" in tail and "text-transform:uppercase" in tail


def test_open_stream_no_double_eventsource_race():
    js = _read("app.js")
    seg = js[js.index("function openStream("):js.index("function makeLineStream(")]
    then_at = seg.index(".then(function (r) {")
    es_at = seg.index("var _es = new EventSource(url);")
    guard = seg.rindex("if (_stO.es) return false;", then_at, es_at)
    assert then_at < guard < es_at
    near = seg[guard:es_at]
    assert "mySeq !== undefined" in near and "_stO.sending" in near
    assert "!_stO.sending && !_stO.remoteActive" in near


def test_sse_retry_cap_not_reset_on_open_only_on_message():
    js = _read("app.js")
    seg = js[js.index("function openStream("):js.index("function makeLineStream(")]
    assert 'addEventListener("open", function () { _stO._sseRetries = 0; }' not in seg
    assert '_stO._sseRetries = 0' not in seg[seg.index("_es.onerror = function"):]
    msg = seg[seg.index("_es.onmessage = function"):seg.index("var _curNow = _isCurSid();")]
    assert "_stO._sseRetries = 0" in msg
    assert "addEventListener(\"open\", _finOpen)" in seg


def test_background_stream_handles_control_events_without_dom():
    js = _read("app.js")
    seg = js[js.index("function openStream("):js.index("function makeLineStream(")]
    assert "STREAM_BG_CONTROL_V1" in seg
    ctrl_at = seg.index("STREAM_BG_CONTROL_V1")
    ctrl_if = seg.rindex("if (!_curNow &&", 0, ctrl_at)
    bg_at = seg.index("if (!_curNow) {", ctrl_at)
    assert ctrl_if < ctrl_at < bg_at
    bg = seg[ctrl_if:bg_at]
    assert 'if (!_curNow && (d.type === "gama_stop" || d.type === "done" || d.type === "error" || d.type === "reconnect"))' in bg
    assert 'if (typeof onEvent === "function")' in bg
    assert 'if (d.type === "reconnect")' in bg
    assert "_stO._streamResume" in bg
    assert "_sseFallbackReplay()" in bg
    assert "_es.close()" in bg
    assert "_stO.streamDone = true" in bg
    assert "_stO._streamResume = null" in bg
    assert "_stO._sseTimer" in bg and "clearTimeout" in bg
    assert "_stO._doneGuard" in bg and "clearTimeout" in bg
    # background control path never touches visible DOM helpers
    for bad in ("finishTurn(", "showToast(", "showStop(", "setSendBusy(", "renderQueueChip(", "liveStatus("):
        assert bad not in bg, bad
    # foreground handlers remain present after the background branch
    fg = seg[bg_at:]
    assert 'else if (d.type === "gama_stop")' in fg
    assert 'else if (d.type === "done")' in fg
    assert 'else if (d.type === "error")' in fg
    assert 'else if (d.type === "reconnect")' in fg
