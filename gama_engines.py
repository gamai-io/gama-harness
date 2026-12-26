#!/usr/bin/env python3
# gama_engines.py — unified engine layer with hard deadlines and failover.
import json,time,os,re,threading,urllib.request,urllib.parse
from concurrent.futures import ThreadPoolExecutor as TPE, as_completed
from collections import Counter
GW="http://127.0.0.1:18090/v1/chat/completions"
VLLM="http://127.0.0.1:18090/v1/chat/completions"; VLLM_M="local-9b"
OLL="http://127.0.0.1:18090/v1/chat/completions"
VERTEX="http://127.0.0.1:8084/v1/chat/completions"
BROWSERS=[os.environ.get("GAMA_BROWSER_URL", "http://127.0.0.1:8790")]  # Browser AI endpoint (configurable)
BROWSERS_ANY=[os.environ.get("GAMA_BROWSER_URL", "http://127.0.0.1:8790")]
_RR=[0]
_RRLOCK=threading.Lock()  # BROWSER_ROUNDROBIN_V1 (1 masina=1 nalog; rasporedi posao)
HARNESS="http://127.0.0.1:7125"
_APROV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "providers.json")


def _harness_token():
    """LAZY_SECRETS_V1: never read credential files at import (install-time) scope."""
    try:
        tok = str(os.environ.get("GAMA_HARNESS_TOKEN") or "").strip()
        if tok:
            return tok
        with open("/etc/gama-harness.env", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("GAMA_HARNESS_TOKEN="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    except Exception:
        pass
    return ""


def _harness_headers():
    tok = _harness_token()
    return {"X-Token": tok} if tok else {}


def _deepseek_key():
    """Lazy: read local providers.json only when a DeepSeek-backed engine is invoked."""
    try:
        with open(_APROV, encoding="utf-8-sig") as f:
            for x in json.load(f):
                if isinstance(x, dict) and x.get("name") == "deepseek":
                    return str(x.get("key") or "")
    except Exception:
        pass
    return str(os.environ.get("DEEPSEEK_API_KEY") or "")
def _hard(fn,secs):
    """HARD_DEADLINE_V1: execute fn in a thread; if it does not finish within secs, return '' (do not block)."""
    box=[None]
    def w():
        try: box[0]=fn()
        except Exception: box[0]=""
    t=threading.Thread(target=w,daemon=True); t.start(); t.join(secs)
    return box[0] or ""
def _post(url,body,headers=None,timeout=60):
    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={**(headers or {}),"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as r: return json.loads(r.read().decode())
def _get(url,timeout=60,headers=None):
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers or {}),timeout=timeout) as r: return r.read().decode()
def _chat(url,model,p,headers=None,timeout=45):
    d=_post(url,{"model":model,"messages":[{"role":"user","content":p}],"max_tokens":160},headers,timeout)
    return d["choices"][0]["message"].get("content") or ""
def _sister(agent,p,timeout=150):
    d=_post(HARNESS+"/sister",{"task":p,"agent":agent},_harness_headers(),timeout)
    return str(d.get("out") or d.get("err") or "")
def _aider(p,timeout=115):
    import subprocess
    p=str(p)[:4000]
    env=dict(os.environ); env["OPENAI_API_KEY"]=_deepseek_key(); env["OPENAI_API_BASE"]="https://api.deepseek.com/v1"
    try:
        os.makedirs("/tmp/aider_work",exist_ok=True)
        r=subprocess.run(["~/.gamacode/.local/bin/aider","--no-git","--yes","--no-auto-commits",
                          "--model","openai/deepseek-flash","--message",p],
                         cwd="/tmp/aider_work",stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=timeout,env=env)
        noise=re.compile(r'^(Tokens:|Warning for|sane defaults|You can skip|Aider v|Model:|Git repo:|Repo-map:|https?://|─+$)')
        lines=[l.strip() for l in (r.stdout or "").splitlines() if l.strip() and not noise.match(l.strip())]
        return lines[-1] if lines else ""
    except Exception:
        return ""
def _browser(p):
    q="?svc=gemini&q="+urllib.parse.quote(p)
    n=len(BROWSERS)
    with _RRLOCK:
        start=_RR[0] % n
        _RR[0]+=1
    for i in range(n):  # BROWSER_ROUNDROBIN_V1: rasporedi po masinama (1 masina=1 nalog)
        base=BROWSERS[(start+i)%n]
        try:
            d=json.loads(_get(base+"/ask"+q,25))
            a=str(d.get("answer") or "")
            if a and d.get("ok") and "zauzet" not in a.lower():
                return a
        except Exception:
            continue
    return ""
def _research(p):
    d=json.loads(_get(HARNESS+"/research?q="+urllib.parse.quote(p),150,_harness_headers()))  # RESEARCH_HARNESS_V1
    return str(d.get("out") or d.get("answer") or d.get("say") or "")
def _cli(argv,timeout=60,path_extra="~/.gamacode/.local/bin:/usr/local/bin"):
    import subprocess
    env=dict(os.environ)
    env["OPENAI_API_KEY"]=_deepseek_key(); env["OPENAI_BASE_URL"]="https://api.deepseek.com/v1"
    env["PATH"]=env.get("PATH","")+":"+path_extra
    try:
        r=subprocess.run(argv,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=timeout,env=env)
        out=(r.stdout or "").strip()
        return out.splitlines()[-1] if out else ""
    except Exception: return ""
# cap = paralelno; tries = pokusaja; dl = hard deadline sek
E={
 "vllm":    {"cap":128,"tries":2,"dl":60,"chain":["vllm","vertex","cloud"],"fn":lambda p:_chat(VLLM,VLLM_M,p)},
 "vertex":  {"cap":14,"tries":2,"dl":50,"chain":["vertex","cloud","vllm"],"fn":lambda p:_chat(VERTEX,"google/gemini-3.8-flash",p)},
 "cloud":   {"cap":10,"tries":2,"dl":40,"chain":["cloud","vertex","vllm"],"fn":lambda p:_chat("https://api.deepseek.com/v1/chat/completions","deepseek-flash",p,{"Authorization":"Bearer "+_deepseek_key()})},
 "ollama":  {"cap":6, "tries":1,"dl":50,"chain":["ollama","vllm"],"fn":lambda p:_chat(OLL,"qwen2.5:3b",p)},
 "browser": {"cap":6, "tries":1,"dl":35,"chain":["browser","vertex","vllm"],"fn":_browser},
 "research":{"cap":4, "tries":1,"dl":150,"chain":["research","vllm"],"fn":_research},
 "aider":   {"cap":2, "tries":1,"dl":120,"chain":["aider","vllm"],"fn":_aider},
 "s-opencode":{"cap":1,"tries":1,"dl":150,"chain":["s-opencode","vllm"],"fn":lambda p:_sister("opencode",p)},
 "s-claude": {"cap":1,"tries":1,"dl":150,"chain":["s-claude","vllm"],"fn":lambda p:_sister("claude",p)},
 "s-codex":  {"cap":1,"tries":1,"dl":150,"chain":["s-codex","vllm"],"fn":lambda p:_sister("codex",p)},
 "s-dsh":    {"cap":1,"tries":1,"dl":150,"chain":["s-dsh","vllm"],"fn":lambda p:_sister("dsh",p)},
 "s-qwen":   {"cap":1,"tries":1,"dl":150,"chain":["s-qwen","vllm"],"fn":lambda p:_sister("qwen",p)},
 "s-goose":  {"cap":1,"tries":1,"dl":150,"chain":["s-goose","vllm"],"fn":lambda p:_sister("goose",p)},
 "s-crush":  {"cap":1,"tries":1,"dl":150,"chain":["s-crush","vllm"],"fn":lambda p:_sister("crush",p)},
 "s-grok":   {"cap":1,"tries":1,"dl":150,"chain":["s-grok","vllm"],"fn":lambda p:_sister("grok",p)},
 "s-gemini": {"cap":1,"tries":1,"dl":150,"chain":["s-gemini","vllm"],"fn":lambda p:_sister("gemini",p)},
 "aichat":  {"cap":2,"tries":1,"dl":60,"chain":["aichat","vllm"],"fn":lambda p:_cli(["aichat","-m","ds:deepseek-flash",p],55)},
 "cn":      {"cap":2,"tries":1,"dl":60,"chain":["cn","vllm"],"fn":lambda p:_cli(["cn","-p",p],55)},
 "sgpt":    {"cap":2,"tries":1,"dl":60,"chain":["sgpt","vllm"],"fn":lambda p:_cli(["sgpt","--model","deepseek-flash",p],55)},
 "llm":     {"cap":2,"tries":1,"dl":60,"chain":["llm","vllm"],"fn":lambda p:_cli(["llm","-m","deepseek-flash",p],55)},
 "gptme":   {"cap":1,"tries":1,"dl":90,"chain":["gptme","vllm"],"fn":lambda p:_cli(["gptme","-n","-m","openai/deepseek-flash",p],80)},
}
# 429 retry+breaker in gama_cluster_api; chain always has cloud/vllm fallback. NEVER tools (cluster_api rejects).
try:
    import gama_cluster_api as _AIT
    def _cluster_api_chat(p, model):
        return _AIT.chat(p, model=model)
    E.update({
      "cluster_api-8b":   {"cap":5,"tries":1,"dl":90, "chain":["cluster_api-8b","cloud"],           "fn":lambda p:_cluster_api_chat(p,"swiss-ai/Apertus-8B-Instruct-2509")},
      "cluster_api-70b":  {"cap":3,"tries":1,"dl":120,"chain":["cluster_api-70b","cloud"],          "fn":lambda p:_cluster_api_chat(p,"swiss-ai/Apertus-70B-Instruct-2509")},
      "cluster_api-coder":{"cap":3,"tries":1,"dl":120,"chain":["cluster_api-coder","cloud","vllm"], "fn":lambda p:_cluster_api_chat(p,"Qwen/Qwen3-Coder-Next")},
      "cluster_api-120b": {"cap":2,"tries":1,"dl":150,"chain":["cluster_api-120b","vertex","cloud"],"fn":lambda p:_cluster_api_chat(p,"openai/gpt-oss-120b")},
    })
except Exception:
    pass
SEM={k:threading.Semaphore(v["cap"]) for k,v in E.items()}
def okc(s):
    s=str(s).strip()
    if not s: return False
    low=s.lower()
    if low.startswith(("error","http error","traceback","{\"error","[zauzet")): return False
    if '"type":"error"' in low or "usage limit" in low or "reached your" in low or "free grok" in low: return False
    return True
def _try(key,p):
    for _ in range(E[key]["tries"]):
        SEM[key].acquire()
        try: out=_hard(lambda: E[key]["fn"](p),E[key]["dl"])
        except Exception: out=""
        finally: SEM[key].release()
        if okc(out): return out
    return out
def run_chain(tid,p,used):
    ch=E[used]["chain"]; t0=time.time()
    for i,eng in enumerate(ch):
        out=_try(eng,p)
        if okc(out): return {"id":tid,"used":used,"engine":eng,"ok":True,"dt":round(time.time()-t0,2),"step":i}
    return {"id":tid,"used":used,"engine":ch[-1],"ok":False,"dt":round(time.time()-t0,2),"step":len(ch)}
# CENTRALNI RASPORED (weighted) — koriste ga __main__, gama_fanout_api.py, gama_scale1000.py
WEIGHTS=[("vllm",400),("vertex",140),("cloud",80),("ollama",60),("browser",6),("research",8),("aider",4),
         ("s-opencode",16),("s-claude",8),("s-codex",8),("s-dsh",16),("s-qwen",16),("s-goose",10),("s-crush",10),("s-gemini",10),
         ("aichat",20),("cn",20),("sgpt",20),("llm",20),("gptme",10),
         ("cluster_api-8b",30),("cluster_api-70b",6),("cluster_api-coder",10),("cluster_api-120b",3)]
_BASE=["2+2","17*3","PDV 17% na 100 KM","glavni grad BiH","prevedi 'hvala' na njemacki",
       "napiši python funkciju kvadrat","klasifikuj 'kasna isporuka'","5! =","15% od 200","tri boje"]
def _pool():
    pool=[]
    for e,w in WEIGHTS:
        if e in E: pool+=[e]*w
    if not pool: return ["vllm"]
    import random as _r; _r.shuffle(pool)
    return pool
def build_items(text,n):
    pool=_pool(); items=[]
    for i in range(int(n)):
        base=(str(text).strip()+" (z%d)"%i) if str(text or "").strip() else (_BASE[i%len(_BASE)]+" (z%d)"%i)
        items.append((i,base,pool[i%len(pool)]))
    return items
def warmup():
    # WARMUP_V1: warm up cold branches (browser/research cold ~27-30s) outside measurement
    for k in ("browser","research"):
        try: _try(k,"ping")
        except Exception: pass
def fanout(items,warm=False):
    if warm: warmup()
    groups={}
    for it in items: groups.setdefault(it[2],[]).append(it)
    res=[]; t0=time.time()
    def grp(eng,g):
        with TPE(max_workers=E[eng]["cap"]) as ex:
            return list(ex.map(lambda it: run_chain(it[0],it[1],eng), g))
    with TPE(max_workers=len(groups)) as outer:
        futs=[outer.submit(grp,e,g) for e,g in groups.items()]
        for f in as_completed(futs): res+=f.result()
    tot=time.time()-t0; ok=sum(1 for r in res if r["ok"]); lats=sorted(r["dt"] for r in res)
    return {"n":len(res),"ok":ok,"fail":len(res)-ok,"wall_s":round(tot,1),"rps":round(len(res)/tot,2) if tot else 0,
        "p50":round(lats[len(lats)//2],2),"p95":round(lats[int(len(lats)*0.95)-1],2),
        "by_engine":{k:{"n":c,"ok":sum(1 for r in res if r["engine"]==k and r["ok"])} for k,c in Counter(r["engine"] for r in res).items()}}
# ===== SMART_ROUTE_V1: pametno rutiranje po upitu (najpametnije + najbrze) =====
import re as _re
def classify(t):
    s=(t or "").lower()
    if _re.search(r'(rm\s+-rf|mkfs|drop\s+table|truncate\s+table|shutdown|reboot|format\s+[a-z]:|obrisi\s+bazu|izbrisi\s+bazu|obrisi\s+sve)',s): return "block"
    if _re.search(r'(istrazi|istra\u017ei|uporedi|najnovij|izvor|citiraj|citata|reference|studij|paper)',s): return "research"
    if _re.search(r'(objasni|analiziraj|strateg|izvjestaj|izvje\u0161taj|arhitektur|dizajniraj|isplaniraj|korak po korak|uporedi|procijeni|predlo\u017ei)',s) or len(t)>700: return "complex"
    if _re.search(r'(napisi|napi\u0161i|kod\b|code|funkcij|function|python|javascript|typescript|\bsql\b|skript|refactor|debug|bug|regex|algoritam)',s): return "coding"
    if _re.search(r'(prevedi|translate|na njemacki|na njema\u010dki|na engleski|na talijanski|na francuski)',s): return "translate"
    if _re.search(r'(\d+\s*[-+*/%^]\s*\d+)',s) or _re.search(r'(glavni grad|pdv|kurs|koliko|cijena|popust|porez|procenat|percent|iznos|jib)',s) or len(t)<70: return "simple"
    return "default"
RANK={
  "simple":   ["vllm","cluster_api-8b","cloud","vertex","ollama","aichat","cn"],
  "translate":["cluster_api-8b","vllm","cloud","vertex","cluster_api-70b","cn","sgpt"],
  "coding":   ["cluster_api-coder","vllm","cluster_api-8b","cloud","s-qwen","aider","s-codex","s-claude"],
  "complex":  ["vertex","cluster_api-120b","cloud","cluster_api-70b","s-claude","s-codex","vllm"],
  "research": ["research","cloud","vertex","browser"],
  "default":  ["vllm","cluster_api-8b","cloud","vertex","ollama","aichat"],
  "block":    [],
}
_BAD=_re.compile(r'(i\s+cannot|i\s+can.t\s+help|as\s+an\s+ai|traceback|exception|not\s+found|timed?\s*out|timeout|limit\s+reached|error:)',_re.I)
def route_smart(t,mode="auto"):
    c=classify(t)
    if mode=="best": return c, ["vertex","cloud","s-claude","s-codex","vllm"]
    return c, RANK.get(c,RANK["default"])
def _branch(engs,text):
    from concurrent.futures import ThreadPoolExecutor as _TPE, as_completed as _asc
    out=[]
    with _TPE(max_workers=max(1,len(engs))) as ex:
        futs={ex.submit(_try,e,text):e for e in engs}
        for f in _asc(futs):
            e=futs[f]
            try: t=f.result()
            except Exception: t=""
            out.append({"engine":e,"text":t or "","ok":bool(t and t.strip())})
    return out
def _pick_best(cands):
    ok=[c for c in cands if c.get("ok") and c.get("text")]
    if not ok: return None
    ok.sort(key=lambda c:(0 if _BAD.search(c["text"]) else 1, min(len(c["text"]),4000)), reverse=True)
    return ok[0]
def ask(t,mode="auto",k=1,engine=None):
    c,cands=route_smart(t,mode); cands=[e for e in cands if e in E]
    _fe=str(engine or "").strip().lower()
    if _fe in E and c!="block":
        cands=[_fe]+[e for e in cands if e!=_fe]
        if mode=="best": mode="auto"
        else: mode=mode
    if c=="block" or not cands:
        return {"ok":False,"blocked":(c=="block"),"answer":("Ne mogu to izvrsiti (blokirano)." if c=="block" else ""),"engine":("gate" if c=="block" else ""),"class":c}
    if mode=="best":
        cands=cands[:max(1,int(k))]; out=_branch(cands,t); best=_pick_best(out)
        return {"ok":bool(best),"answer":(best["text"] if best else ""),"engine":(best["engine"] if best else ""),"class":c,"candidates":out}
    _failed=[]
    for e in cands:
        txt=_try(e,t)
        if txt and txt.strip():
            r={"ok":True,"answer":txt,"engine":e,"class":c,"tried":cands[:cands.index(e)+1]}
            if _failed:
                r["fallback_from"]=cands[0]
                r["fallback_reason"]="primary_empty_or_timeout"
                r["failed"]=_failed
            return r
        _failed.append(e)
    return {"ok":False,"answer":"","engine":"","class":c,"tried":cands,"failed":_failed,"fallback_reason":"all_failed"}
def smart_items(tasks):
    """Lista (razlicitih) zadataka -> svakom najbolji engine po klasi; laki->vllm (brzo), tezi->rasiri na jake sestre."""
    items=[]; ctr={}
    for i,t in enumerate(tasks):
        c,cands=route_smart(t); cands=[e for e in cands if e in E] or ["vllm"]
        pool=cands[:2] if c in ("simple","default","translate") else cands
        key="|".join(pool); n=ctr.get(key,0); ctr[key]=n+1
        items.append((i,str(t),pool[n%len(pool)]))
    return items
if __name__=="__main__":
    import sys,random
    N=int(sys.argv[1]) if len(sys.argv)>1 else 400
    items=build_items("",N); random.shuffle(items)
    print(json.dumps(fanout(items,warm=True)))
