"""Standalone, safe, self-contained HTML session export (SESSION_EXPORT_HTML_V1).

Pure stdlib (html, json, time). No gama_harness import, no network, no logging,
no <script>. All user/content text is HTML-escaped; content is rendered as
plain pre-wrap text (never raw HTML, no markdown conversion).
"""
import html
import json
import time

_CSP = "default-src 'none'; style-src 'unsafe-inline'"

_CSS = (
    ":root{color-scheme:light dark}"
    "body{margin:0;background:#f7f7f5;color:#1f2328;font:15px/1.55 system-ui,-apple-system,Segoe UI,sans-serif}"
    "main{max-width:860px;margin:0 auto;padding:24px 16px 40px}"
    "header{margin-bottom:20px;border-bottom:1px solid #d0d7de;padding-bottom:12px}"
    "h1{margin:0 0 6px;font-size:22px;line-height:1.3;word-break:break-word}"
    ".session{margin:0;color:#57606a;font-size:13px;word-break:break-word}"
    ".msg{margin:0 0 14px;padding:10px 12px;border:1px solid #d0d7de;border-left:4px solid #8c959f;border-radius:6px;background:#fff}"
    ".msg.user{border-left-color:#0969da}.msg.assistant{border-left-color:#1a7f37}"
    ".msg.system{border-left-color:#9a6700}.msg.tool{border-left-color:#8250df}"
    ".role{margin:0 0 4px;font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:#57606a}"
    ".meta{margin:0 0 6px;color:#6e7781;font-size:12px}"
    ".meta .model{margin-right:8px}.meta .ts{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}"
    ".content{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;"
    "font:13px/1.5 ui-monospace,SFMono-Regular,Consolas,monospace}"
    ".truncated{margin:0 0 14px;padding:8px 10px;border:1px solid #d4a72c;border-radius:6px;background:#fff8c5;color:#4d2d00;font-size:13px}"
    "@media (prefers-color-scheme:dark){"
    "body{background:#0d1117;color:#e6edf3}"
    "header{border-color:#30363d}.session,.role,.meta{color:#8b949e}"
    ".msg{background:#161b22;border-color:#30363d}"
    ".msg.user{border-left-color:#58a6ff}.msg.assistant{border-left-color:#3fb950}"
    ".msg.system{border-left-color:#d29922}.msg.tool{border-left-color:#bc8cff}"
    ".truncated{background:#2d2100;border-color:#9e6a03;color:#f2cc60}}"
    "@media print{body{background:#fff;color:#000}.msg{break-inside:avoid;background:#fff}"
    ".truncated{background:#fff;color:#000}}"
)

_ROLE_LABELS = {"user": "User", "assistant": "Assistant", "system": "System", "tool": "Tool"}
_SAFE_CLASS_CHARS = set("abcdefghijklmnopqrstuvwxyz0123456789_-")


def _esc(v):
    """Escape text for HTML text/attribute context (quotes included)."""
    if v is None:
        return ""
    if not isinstance(v, str):
        v = str(v)
    return html.escape(v, quote=True)


def _fmt_ts(v):
    if v is None or isinstance(v, bool):
        return ""
    if isinstance(v, (int, float)):
        try:
            return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(float(v)))
        except (OverflowError, OSError, ValueError):
            return str(v)
    return str(v).strip()


def _content_text(content):
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, (dict, list)):
        try:
            return json.dumps(content, ensure_ascii=False, default=str)
        except Exception:
            try:
                return json.dumps(content, ensure_ascii=False, default=str, sort_keys=True)
            except Exception:
                return str(content)
    return str(content)


def _role_info(raw_role):
    role = "" if raw_role is None else str(raw_role).strip()
    low = role.lower() or "message"
    label = _ROLE_LABELS.get(low, low.title() or "Message")
    safe = "".join(c for c in low if c in _SAFE_CLASS_CHARS)[:32] or "message"
    return low, label, safe


def _render_message(m, max_content_chars=None):
    if not isinstance(m, dict):
        m = {"role": "message", "content": m}
    role_low, label, cls = _role_info(m.get("role"))
    out = ['<section class="msg %s">' % _esc(cls)]
    out.append('<h2 class="role">%s</h2>' % _esc(label))
    model = m.get("model")
    ts = m.get("ts")
    ts_str = _fmt_ts(ts)
    model_str = "" if model is None else str(model).strip()
    if model_str or ts_str:
        out.append('<div class="meta">')
        if model_str:
            out.append('<span class="model">%s</span>' % _esc(model_str))
        if ts_str:
            out.append('<time class="ts" data-ts="%s">%s</time>' % (_esc(ts), _esc(ts_str)))
        out.append("</div>")
    _txt = _content_text(m.get("content"))
    if max_content_chars is not None and len(_txt) > max_content_chars:
        _txt = _txt[:max(0, int(max_content_chars))] + "\n\u2026 [message truncated]"
    out.append('<div class="content">%s</div>' % _esc(_txt))
    out.append("</section>")
    return "".join(out)


def _exported_at_text(meta):
    v = meta.get("exported_at")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        try:
            return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(float(v)))
        except (OverflowError, OSError, ValueError):
            pass
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())


def export_html(export, title=None, max_bytes=2000000):
    """Render a session export dict into a standalone, safe HTML document."""
    if not isinstance(export, dict) or export.get("ok") is False:
        return {"ok": False, "err": "invalid export"}

    meta = export.get("meta")
    if not isinstance(meta, dict):
        meta = {}
    sid = export.get("sid")
    sid_s = "" if sid is None else str(sid)

    raw_msgs = export.get("messages")
    messages = [m for m in raw_msgs if True] if isinstance(raw_msgs, list) else []
    total_n = len(messages)

    if title is not None and str(title).strip():
        doc_title = str(title)
    elif meta.get("title") is not None and str(meta.get("title")).strip():
        doc_title = str(meta.get("title"))
    else:
        doc_title = "Session"

    try:
        cap = int(max_bytes)
    except (TypeError, ValueError):
        cap = 2000000
    if cap < 1:
        cap = 1

    exported_text = _exported_at_text(meta)
    head = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="' + _CSP + '">'
        '<title>' + _esc(doc_title) + '</title>'
        '<style>' + _CSS + '</style></head><body><main>'
    )
    header = (
        '<header><h1>' + _esc(doc_title) + '</h1>'
        '<p class="session"><span class="sid">' + _esc(sid_s) + '</span>'
        ' &middot; <span class="exported">' + _esc(exported_text) + '</span>'
        ' &middot; <span class="count">' + str(total_n) + ' messages</span></p></header>'
    )
    tail = "</main></body></html>"

    def nbytes(s):
        return len(s.encode("utf-8"))

    base_head = head + header
    min_notice_reserve = 180
    msg_budget = max(256, cap)
    # Bounded incremental render: never materialize more than ~cap bytes of messages.
    kept_html = []
    kept_bytes = 0
    prefix_bytes = nbytes(base_head)
    tail_bytes = nbytes(tail)
    truncated = False
    for i, m in enumerate(messages):
        mh = _render_message(m, max_content_chars=msg_budget)
        ab = nbytes(mh)
        if prefix_bytes + kept_bytes + ab + tail_bytes + min_notice_reserve > cap:
            truncated = True
            break
        kept_html.append(mh)
        kept_bytes += ab
    if not truncated and len(kept_html) == total_n:
        doc = base_head + "".join(kept_html) + tail
        if nbytes(doc) <= cap:
            return {"ok": True, "sid": sid, "format": "html", "html": doc,
                    "meta": meta, "chars": len(doc)}
        truncated = True
    # truncated output: fit as many kept messages as possible plus the notice
    k = len(kept_html)
    while True:
        notice = ('<p class="truncated">Output truncated: showing %d of %d messages '
                  '(size cap %d bytes).</p>' % (k, total_n, cap))
        doc = base_head + notice + "".join(kept_html[:k]) + tail
        if nbytes(doc) <= cap:
            break
        if k > 0:
            k -= 1
            kept_html = kept_html[:k]
            continue
        minimal = (
            '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="' + _CSP + '">'
            '<title>Session</title></head><body>'
            '<p class="truncated">truncated</p></body></html>'
        )
        if nbytes(minimal) <= cap:
            doc = minimal
            break
        return {"ok": False, "err": "max_bytes too small"}

    return {
        "ok": True,
        "sid": sid,
        "format": "html",
        "html": doc,
        "meta": meta,
        "chars": len(doc),
    }
