"""Read-only shared-session viewer assets extracted from gama_harness (SHARE_VIEW_V1)."""
from __future__ import annotations


def share_view_css():
    """SHARE_VIEW_V1: style is a separate file (CSP 'self' blocks inline <style> and <script>)."""
    return """body{margin:0;background:#0e1116;color:#e6edf3;font:14px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{position:sticky;top:0;display:flex;gap:10px;align-items:center;padding:10px 16px;background:#151a21;border-bottom:1px solid #2a2f3a;font-size:13px}
header b{font-weight:600}
.badge{padding:1px 8px;border-radius:10px;border:1px solid #2f3a4a;opacity:.85;font-size:11px}
main{max-width:900px;margin:0 auto;padding:16px}
.msg{padding:10px 14px;border-radius:10px;margin:10px 0;white-space:pre-wrap;word-break:break-word;border:1px solid #242b36}
.user{background:#1b2430}
.assistant{background:#141a22}
.tool{background:#171c24;opacity:.9;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px}
.meta{font-size:11px;opacity:.55;margin-bottom:4px;text-transform:uppercase;letter-spacing:.04em}
.dim{opacity:.6}
.grow{flex:1}
footer{padding:10px 16px;opacity:.5;font-size:11px;text-align:center}
"""


def share_view_html(tok):
    """SHARE_VIEW_V1 (2026-12-02): read-only HTML for a shared session (live, no external resources).

    Harness CSP is `script-src 'self'` -> JS/CSS MUST be separate files on the same origin
    (/share/<tok>/view.js and /view.css), otherwise the script does not execute and the page stays empty.
    """
    _q = str(tok)
    return """<!doctype html><html lang="bs"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>GAMA · dijeljena sesija (read-only)</title>
<link rel="stylesheet" href="/share/__TOK__/view.css">
</head><body>
<header><b>GAMA</b><span class="badge" id="live">live</span>
  <span id="sid" class="dim"></span><span class="grow"></span>
  <span id="cnt" class="dim"></span></header>
<main id="log" aria-live="polite"></main>
<footer>Read-only kopija sesije · osvježava se automatski · link istječe</footer>
<script src="/share/__TOK__/view.js"></script>
</body></html>""".replace("__TOK__", _q)


def share_view_js(tok):
    """SHARE_VIEW_V1: viewer logika (poll /share/<tok>/json?since=N svake 2 s)."""
    return """(function(){
  var parts=location.pathname.split('/').filter(Boolean);   // share,<tok>,view
  var TOK=parts.length>1?parts[1]:'';
  var since=0, timer=null, alive=true;
  var log=document.getElementById('log'), cnt=document.getElementById('cnt'), liv=document.getElementById('live');
  function add(m){
    var d=document.createElement('div');
    var r=String(m.role||'');
    d.className='msg '+(r==='user'?'user':(r==='assistant'?'assistant':(r==='tool'?'tool':'')));
    var h=document.createElement('div'); h.className='meta'; h.textContent=r||'\u2014';
    var b=document.createElement('div'); b.textContent=String(m.content||'');
    d.appendChild(h); d.appendChild(b); log.appendChild(d);
  }
  function esc(s){ return String(s||''); }
  function apply(j){
    if(!j || !j.ok) throw new Error('bad');
    (j.messages||[]).forEach(add);
    if(typeof j.total==='number') since=j.total;
    if(j.sid) document.getElementById('sid').textContent=esc(j.sid);
    cnt.textContent=(j.total||0)+' poruka';
    var sc=document.scrollingElement;
    if(sc && (sc.scrollTop+window.innerHeight) > (sc.scrollHeight-120)) window.scrollTo(0, sc.scrollHeight);
  }
  function poll(){
    fetch('/share/'+encodeURIComponent(TOK)+'/json?since='+since, {cache:'no-store'})
      .then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); })
      .then(apply).catch(function(){
        if(!alive) return;
        alive=false; liv.textContent='link istekao ili sesija obrisana'; liv.style.color='#ff7b72';
        if(timer) clearInterval(timer);
      });
  }
  // SHARE_SSE_V1: prvo push (EventSource); ako SSE padne, predji na polling 2 s.
  var started=false;
  function startPoll(){ if(started) return; started=true; poll(); timer=setInterval(poll, 2000); }
  try {
    if(window.EventSource){
      var es=new EventSource('/share/'+encodeURIComponent(TOK)+'/events?since='+since);
      var got=false;
      es.onmessage=function(ev){
        got=true;
        try { apply(JSON.parse(ev.data)); } catch(e){}
      };
      es.addEventListener('end', function(){ try{es.close();}catch(e){} });
      es.onerror=function(){ try{es.close();}catch(e){} startPoll(); };
      // ako u prvih 2.5 s nema push-a, upali i polling kao sigurnu mrezu
      setTimeout(function(){ if(!got) startPoll(); }, 2500);
    } else startPoll();
  } catch(e){ startPoll(); }
})();
"""
