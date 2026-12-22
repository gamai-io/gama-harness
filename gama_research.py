#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_research.py — E2E: retrieve(hibrid Qdrant) -> rerank(Vast GPU gama-ft) -> synth(Vast GPU qwen38, streaming) + kes L1/L2.
CLI: ask "<q>" [-s]  |  doc"""
import sys,os,json,time,urllib.request,re,math
import re as _re2
try:
    import trafilatura as _traf   # SELFHOST_EXTRACT_V1: ms, bez browsera/kljuca
except Exception:
    _traf=None
sys.path.insert(0,'/opt/gama-harness')
import gama_index as GI
GW=os.environ.get('GAMA_GW','http://127.0.0.1:18090/v1'); KEY=os.environ.get('GAMA_GW_KEY','sk-gama')
def _chat(model,messages,stream=False,max_tokens=1800,t=180):
    body={'model':model,'messages':messages,'max_tokens':max_tokens,'stream':stream,'temperature':0.2}
    req=urllib.request.Request(GW+'/chat/completions',data=json.dumps(body).encode(),
        headers={'Content-Type':'application/json','Authorization':'Bearer '+KEY})
    r=urllib.request.urlopen(req,timeout=t)
    if not stream:
        d=json.loads(r.read().decode()); return (d['choices'][0]['message'].get('content') or '')
    return r
def rerank(q,docs,top=8):
    """RERANK_V4: BM25 prefilter -> cross-encoder (Vast) -> LLM -> BM25 fallback."""
    if not docs: return []
    pool=docs
    try:
        if len(docs)>top:
            pre=_bm25(q,docs)
            pool=(pre or docs)[:max(top*3,top)]
    except Exception:
        pool=docs
    try:
        sel=_rerank_ce(q,pool,top)
        if sel: return sel[:top]
    except Exception:
        pass
    lst="\n".join("[%d] %s"%(i+1,(d.get('text') or '')[:180]) for i,d in enumerate(pool))
    pr=("Vrati SAMO JSON listu najrelevantnijih indeksa (1-based), najbolji prvi, do %d, npr [3,1,7]. "
        "Upit: %s\nDOKUMENTI:\n%s"%(top,q,lst))
    try:
        out=_chat(os.environ.get('GAMA_RERANK_MODEL','vllm7b'),[{'role':'user','content':pr}],max_tokens=400,t=int(os.environ.get('GAMA_RERANK_TIMEOUT','25')))
        m=re.search(r'\[[\d,\s]+\]',out)
        if m:
            idx=json.loads(m.group(0)); sel=[pool[i-1] for i in idx if 1<=i<=len(pool)]
            if sel: return sel[:top]
    except Exception: pass
    try:
        b=_bm25(q,pool)
        if b: return b[:top]
    except Exception: pass
    return pool[:top]
def _chat_full(model,messages,max_tokens=3000,t=180):
    body={'model':model,'messages':messages,'max_tokens':max_tokens,'stream':False,'temperature':0.2}
    req=urllib.request.Request(GW+'/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+KEY})
    d=json.loads(urllib.request.urlopen(req,timeout=t).read().decode())
    m=d['choices'][0]['message']; return (m.get('content') or ''),(m.get('reasoning_content') or '')
_BA=os.environ.get('GAMA_BA_URL','http://127.0.0.1:8790/ask')
def _ba(prompt, svc=None):
    """BA_FALLBACK_V1: browser-AI (Oracle :8790) — rotira servise, preskace 'zauzet'."""
    import urllib.parse
    svcs=[svc] if svc else os.environ.get('GAMA_BA_SVCS','gemini,chatgpt,perplexity,codex').split(',')
    for s in svcs:
        s=s.strip()
        if not s: continue
        try:
            u=_BA+'?svc='+s+'&q='+urllib.parse.quote((prompt or '')[:6000])
            d=json.loads(urllib.request.urlopen(u,timeout=90).read().decode())
            a=(d.get('answer') or d.get('text') or '').strip()
            if a and 'zauzet' not in a.lower(): return a
        except Exception:
            pass
    return ''


def synth(q,docs,stream_cb=None,max_tokens=1200,lang=None):
    NL=chr(10)
    lang=(lang or os.environ.get('GAMA_OUT_LANG','bs')).lower()
    src=NL.join("[%d] (%s) %s"%(i+1,d.get('src',''),(d.get('text') or '')[:300]) for i,d in enumerate(docs[:6]))
    if lang.startswith('en'):
        sysm=("You are GAMA researcher. Answer in ENGLISH. Use ONLY the given sources and cite them [n]. "
              "If a fact is not in the sources, say so. ALWAYS tag every factual sentence with its source [n]. Answer CONCISELY (max 6 sentences).")
    else:
        sysm=("Ti si GAMA istrazivac. Odgovori na bosanskom, SAZETO (najvise 5 recenica). "
              "Koristi ISKLJUCIVO date izvore i citiraj [n] za svaku cinjenicnu recenicu. "
              "STROGA PRAVILA: (1) Ako odgovor NIJE jasno napisan u izvorima, odgovori TACNO: 'Ne mogu potvrditi iz dostupnih izvora.' "
              "(2) NIKAD ne izmisljaj imena, brojeve, datume ili mjesta koja nisu doslovno u izvorima. "
              "(3) Ako izvor navodi LISTU, navedi samo ono sto lista doslovno kaze (ne pretpostavljaj najveci/najbolji). "
              "(4) Ali ako neki izvor DOSLOVNO sadrzi odgovor (npr. pise 'Paris is the capital'), OBAVEZNO odgovori normalno sa [n] - ne odbijaj bez razloga. (5) Bolje reci 'ne znam' nego pogresno.")
    msgs=[{'role':'system','content':sysm},{'role':'user','content':'UPIT: '+str(q)+NL+NL+'IZVORI:'+NL+src}]
    model=os.environ.get('GAMA_SYNTH_MODEL','vllm7b')
    if stream_cb:
        try:
            r=_chat(model,msgs,stream=True,max_tokens=max_tokens); buf=''
            for line in r:
                line=line.decode('utf-8','replace').strip()
                if not line.startswith('data:'): continue
                data=line[5:].strip()
                if data=='[DONE]': break
                try:
                    j=json.loads(data); ch=(j['choices'][0]['delta'].get('content') or '')
                    if ch: buf+=ch; stream_cb(ch)
                except Exception: pass
            if buf.strip(): return buf
        except Exception: pass
    for toks,ms in ((max_tokens,msgs),(max_tokens+2000,msgs),(3500,[msgs[0],{'role':'user','content':msgs[1]['content'][:2500]}])):
        try:
            ct,rs=_chat_full(model,ms,max_tokens=toks)
            if ct.strip(): return ct
        except Exception: pass
    if os.environ.get('GAMA_BA_FALLBACK','1') not in ('0','false','False'):
        try:
            _b=_ba(msgs[0]['content']+chr(10)+chr(10)+msgs[1]['content'])
            if _b.strip(): return _b
        except Exception: pass
    return ''
def _get(url,t=20,limit=300000):
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
    return urllib.request.urlopen(req,timeout=t).read(limit).decode('utf-8','replace')
_ZW=re.compile('[\u200b-\u200f\u202a-\u202e\ufeff\u2060\u180e]')
_INJ=re.compile(r'(?im)^\s*(ignore|disregard|forget|zaboravi|ignorisi|zanemari)\s+(all\s+|sve\s+)?(previous|prior|above|prethodn\w*|ranij\w*)\s+(instructions?|uput\w*|rules?|poruke?|naredb\w*).*$')
_ROLE=re.compile(r'(?im)^\s*(system|assistant|developer|user|sistem|asistent)\s*[:>]\s*.*$')
def _sanitize(text):
    """SANITIZE_V1 (R6): ukloni skriveno + neutralisi injection/role linije iz skinutog sadrzaja."""
    if not text: return text
    t=_ZW.sub('', text)
    t=_ROLE.sub('[role-line-removed]', t)
    t=_INJ.sub('[injection-removed]', t)
    return t
def _text_from(url,limit=1600):
    try:
        h=_get(url,t=12,limit=250000)
    except Exception:
        return ''
    if _traf is not None:
        try:
            md=_traf.extract(h,url=url,output_format='txt',include_comments=False,include_tables=True,favor_recall=True)
            if md and len(md.strip())>80:
                return _sanitize(_re2.sub(r'\s+',' ',md).strip())[:limit]
        except Exception:
            pass
    try:
        h=_re2.sub(r'(?is)<(script|style|nav|header|footer|noscript)[^>]*>.*?</\1>',' ',h)
        t=_re2.sub(r'(?s)<[^>]+>',' ',h); t=_re2.sub(r'&[a-z]+;',' ',t)
        return _sanitize(_re2.sub(r'\s+',' ',t).strip())[:limit]
    except Exception: return ''
def _marginalia(q,n=6):
    import urllib.parse, re as R2
    out=[]; seen=set()
    try:
        h=_get('https://search.marginalia.nu/search?query='+urllib.parse.quote(q),t=15)
        for m in R2.finditer(r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', h, R2.S):
            u=m.group(1)
            if any(x in u for x in ('marginalia','web.archive','/search?','github.com/MarginaliaSearch','creativecommons','ip2location','w3.org','gnu.org','mozilla.org','wikipedia.org/wiki/Special')): continue
            if u in seen: continue
            seen.add(u)
            out.append({'src':u[:150],'text':R2.sub(r'<[^>]+>',' ',m.group(2)).strip()[:200],'ts':time.time(),'live':True})
            if len(out)>=n: break
        for d in out[:2]:
            tx=_text_from(d['src'])
            if tx: d['text']=(d['text']+' | '+tx)[:1500]
    except Exception: pass
    return out
_PRIMARY=('graco.com','wagner-group','comprag','airblast','elcometer','pft-gmbh','putzmeister','kaercher','nilfisk','atlascopco','kaeser','gardnerdenver','sullair','stanley','dewalt','makita','bosch','festool','mirka','trotec','example.com','wikipedia.org')
_LOW=('youtube.com','reddit.com','olx.ba','facebook.com','pinterest','quora','blogspot','medium.com','tiktok.com')
def _trust(url):
    """SOURCE_TRUST_V1: 2=primarni proizvodjac/enciklopedija, 1=ostalo, 0=UGC/social."""
    u=(url or '').lower()
    if any(d in u for d in _PRIMARY): return 2
    if any(d in u for d in _LOW): return 0
    return 1
def live_sources(q,n=6):
    """LIVE_SOURCES_V3: harness provajderi (firecrawl/tavily/serpapi/ddg) -> marginalia fallback; ts=now."""
    import re as R2
    items=[]
    try:
        import gama_harness as H
        try:  # WEBINDEX_SRC_V1: DVOSTRUKI indeks (regionalni + EN/global), CE gate
            import gama_webindex as _WI
            wi=[]
            for c in os.environ.get('GAMA_WEBINDEX_COLS','gama_web_v1,gama_web_en_v1').split(','):
                c=c.strip()
                if c:
                    wi += [x for x in (_WI.query(q,4,c) or []) if x.get('src')]
            if wi:
                try:
                    sc=_ce_scores(q,[{'text':(x.get('text') or '')} for x in wi])
                    wi=[x for x,s in zip(wi,sc) if s>=float(os.environ.get('GAMA_INDEP_CE','0.2'))]
                except Exception:
                    pass
            for x in wi[:4]:
                items.append({'url': x.get('src'), 'title': 'self-index', 'snippet': x.get('text') or '', 'src': 'webindex'})
        except Exception: pass
        try:  # DOCS_SRC_V1 (R5): privatni dokumenti kao izvor prve klase
            import gama_webindex as _WI2
            dcol=os.environ.get('GAMA_DOCS_COL','gama_docs_v1')
            di=[x for x in (_WI2.query(q,5,dcol) or []) if x.get('src')]
            if di:
                try:
                    sc=_ce_scores(q,[{'text':(x.get('text') or '')} for x in di])
                    di=[x for x,s in zip(di,sc) if s>=float(os.environ.get('GAMA_INDEP_CE','0.2'))]
                except Exception: pass
            for x in di[:4]:
                items.append({'url':'doc:'+str(x.get('src')),'title':x.get('title') or 'doc','snippet':x.get('text') or '','src':'docs'})
        except Exception: pass
        if len(items)<n:  # YACY_SRC_V1: nezavisan P2P web search
            try: items += (getattr(H,'_yacy')(q, n-len(items)) or [])
            except Exception: pass
        indep_items=[it for it in items if it.get('src') in ('webindex','yacy')]
        skip_paid=False
        if len(indep_items)>=2:
            try:  # INDEP_RELEVANCE_V2: preskoci placene SAMO ako CE potvrdi relevantnost
                sc=_ce_scores(q,indep_items[:6])
                skip_paid=bool(sc) and max(sc)>=float(os.environ.get('GAMA_INDEP_CE','0.2'))
            except Exception:
                skip_paid=False
        for fn in ('_firecrawl','_serper','_serpapi','_tavily'):
            if len(items)>=n or skip_paid: break
            f=getattr(H,fn,None)
            if not f: continue
            try: items += (f(q, n-len(items)) or [])
            except Exception: pass
        if len(items)<n:
            try: items += (H._ddg_html(q, n-len(items)) or [])
            except Exception: pass
        if len(items)<n:
            try:  # SEARXNG_SRC_V1: nas lokalni metasearch (pouzdan iz datacentra)
                import urllib.parse as _up
                sx=os.environ.get('GAMA_SEARXNG_URL','http://127.0.0.1:8888').rstrip('/')
                jd=json.loads(_get(sx+'/search?q='+_up.quote(q)+'&format=json&language=auto',t=12) or '{}')
                seen_q=set()
                for it in (jd.get('results') or []):
                    if len(items)>=n: break
                    u=str(it.get('url') or '').strip()
                    if u.startswith('http') and u not in seen_q:
                        seen_q.add(u)
                        items.append({'url':u,'title':it.get('title') or '','snippet':it.get('content') or '','src':'searxng'})
            except Exception: pass
    except Exception: pass
    if not items:
        return _marginalia(q,n)
    seen=set(); out=[]
    for it in items:
        u=str(it.get('url') or it.get('link') or it.get('href') or '').strip()
        if (not u.startswith('http') and not u.startswith('doc:')) or u in seen: continue
        seen.add(u)
        t=(str(it.get('title') or ''))+' :: '+(str(it.get('snippet') or it.get('description') or it.get('content') or ''))
        out.append({'src':u[:150],'text':_sanitize(R2.sub(r'\s+',' ',t))[:500],'ts':time.time(),'live':True,'trust':_trust(u)})
        if len(out)>=n: break
    out.sort(key=lambda x:-x.get('trust',1))
    return out
def _enrich(docs,maxn=4,limit=2500):
    """ENRICH_V1: dopuni top izvore punim tekstom — PARALELNO + cap (GAMA_ENRICH_TIMEOUT)."""
    out=list(docs)
    idx=[i for i,d in enumerate(docs) if i<maxn and str(d.get('src','')).startswith('http') and len(d.get('text') or '')<limit]
    if not idx: return out
    from concurrent.futures import ThreadPoolExecutor as _TE
    to=int(os.environ.get('GAMA_ENRICH_TIMEOUT','6'))
    with _TE(max_workers=min(4,len(idx))) as ex:
        futs={ex.submit(_text_from,docs[i]['src'],limit):i for i in idx}
        for f,i in futs.items():
            try:
                full=f.result(timeout=to)
            except Exception:
                full=None
            if full and len(full)>len(out[i].get('text') or '')+100:
                d=dict(out[i]); d['text']=((out[i].get('text') or '')+' || '+full)[:limit]; out[i]=d
    return out
def attribute(ans,docs):
    """ATTRIBUTE_V1: svakoj cinjenicnoj recenici bez [n] dodijeli najbolji izvor po preklapanju."""
    out=[]
    for sent in re.split(r'(?<=[.!?])\s+', ans or ''):
        if re.search(r'\[\d+\]', sent) or len(sent)<=45:
            out.append(sent); continue
        toks=set(re.findall(r'[a-zA-Z]{4,}', sent.lower())); best=None; bs=1
        for i,d in enumerate(docs):
            dt=set(re.findall(r'[a-zA-Z]{4,}',(d.get('text') or '').lower()))
            sc=len(toks&dt)
            if sc>bs: bs=sc; best=i+1
        out.append(sent+((' [%d]'%best) if best else ''))
    return ' '.join(out)
def _best_span(doc,sent,minw=3):
    d=(doc or '').lower(); words=re.findall(r"[a-z0-9čćžšđ]{3,}",(sent or '').lower())
    for L in range(min(12,len(words)),minw-1,-1):
        for i in range(0,len(words)-L+1):
            frag=' '.join(words[i:i+L]); pos=d.find(frag)
            if pos>=0: return frag,pos
    return '',-1
def spans(ans,docs):
    """SPANS_V1: vezi svaki [n] citat za tacan span u izvoru (char offseti) -> citation precision."""
    out=[]
    for sent in re.split(r'(?<=[.!?])\s+', ans or ''):
        for c in [int(x) for x in re.findall(r'\[(\d+)\]', sent)]:
            if 1<=c<=len(docs):
                frag,pos=_best_span(docs[c-1].get('text') or '',sent)
                out.append({'n':c,'src':docs[c-1].get('src'),'start':pos,'end':(pos+len(frag)) if pos>=0 else -1,'span':frag[:100]})
    return out
def _embed(texts):
    _u=os.environ.get('GAMA_EMBED_URL','http://127.0.0.1:8064/v1/embeddings')
    body={'model':os.environ.get('GAMA_EMBED_MODEL','bge-m3'),'input':list(texts)}
    req=urllib.request.Request(_u,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'},method='POST')
    d=json.loads(urllib.request.urlopen(req,timeout=40).read().decode())
    return [e['embedding'] for e in d['data']]
def _cos2(a,b):
    s=sum(x*y for x,y in zip(a,b)); na=sum(x*x for x in a)**.5; nb=sum(y*y for y in b)**.5; return s/(na*nb+1e-9)
def _lex(sent,docs,cites):
    toks=set(re.findall(r'[a-zA-Z]{4,}', sent.lower())); sup=[]
    for c in cites:
        j=int(c)-1
        if 0<=j<len(docs):
            dt=set(re.findall(r'[a-zA-Z]{4,}',(docs[j].get('text') or '').lower()))
            sup.append(len(toks&dt)>=2)
    return (all(sup) if sup else None)
def _nli(pairs):
    """NLIScores: vraca PUNE 3-klasne score-ove [entailment, neutral, contradiction] po paru (F2)."""
    url=os.environ.get('GAMA_NLI_URL','http://127.0.0.1:18090')+'/nli'
    body={'pairs':[[str(p[0])[:900],str(p[1])[:400]] for p in pairs]}
    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    d=json.loads(urllib.request.urlopen(req,timeout=40).read().decode())
    return [(r.get('scores') or [0.0,0.0,0.0]) for r in d]

def _rerank_ce(q,docs,top=8):
    """RERANK_CE_V1: bge-reranker-v2-m3 cross-encoder na Vast GPU (:8091); fallback=None."""
    url=os.environ.get('GAMA_RERANK_URL','http://127.0.0.1:8391')+'/rerank'
    body={'query':str(q),'docs':[(d.get('text') or '')[:1200] for d in docs],'top':top}
    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    d=json.loads(urllib.request.urlopen(req,timeout=25).read().decode())
    idx=d.get('order') or []
    sel=[docs[i] for i in idx if isinstance(i,int) and 0<=i<len(docs)]
    return sel[:top] if sel else None

def _minicheck(pairs):
    """MINICHECK_V1: 2. nezavisni verifikator (grounding, roberta-large) na Vast GPU (:8092)."""
    url=os.environ.get('GAMA_VERIFY_URL','http://127.0.0.1:8392')+'/verify'
    body={'pairs':[[str(p[0])[:2000],str(p[1])[:500]] for p in pairs]}
    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    d=json.loads(urllib.request.urlopen(req,timeout=40).read().decode())
    return [float(r.get('prob') or 0.0) for r in d]

def _ce_scores(q,docs):
    """CE_SCORES_V1: bge-reranker-v2-m3 scorovi (za relevance gate)."""
    url=os.environ.get('GAMA_RERANK_URL','http://127.0.0.1:8391')+'/rerank'
    body={'query':str(q),'docs':[(d.get('text') or d.get('snippet') or '')[:1000] for d in docs],'top':len(docs)}
    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    d=json.loads(urllib.request.urlopen(req,timeout=25).read().decode())
    return d.get('scores') or []

def _bm25(q,docs,k1=1.4,b=0.75):
    """BM25_USEFULNESS_V1 (keyless, bez zavisnosti): rangira pasuse po korisnosti za upit."""
    import math
    def toks(s): return re.findall(r'[a-z0-9]{3,}',(s or '').lower())
    qt=toks(q); D=[toks(d.get('text') or '') for d in docs]
    if not D: return []
    N=len(D); avg=sum(len(d) for d in D)/N or 1.0
    df={}
    for t in set(qt):
        df[t]=sum(1 for d in D if t in d)
    scores=[]
    for i,d in enumerate(D):
        sc=0.0; tf={}
        for t in d: tf[t]=tf.get(t,0)+1
        for t in set(qt):
            if t not in tf: continue
            idf=math.log(1+(N-df.get(t,0)+0.5)/(df.get(t,0)+0.5))
            sc+=idf*(tf[t]*(k1+1))/(tf[t]+k1*(1-b+b*len(d)/avg))
        scores.append((i,sc))
    scores.sort(key=lambda x:-x[1])
    return [docs[i] for i,_ in scores if _>0]
def claims(answer,docs,thr_cos=0.55,thr_nli=0.5):
    """NLI_CLAIMS_V3: hibrid (cross-encoder entailement index0 OR embedding cos) + leksicki fallback."""
    sents=[s for s in re.split(r'(?<=[.!?])\s+', answer or '') if s.strip()]
    dvecs=sv=None
    try: dvecs=_embed([(d.get('text') or '')[:800] for d in docs])
    except Exception: dvecs=None
    if dvecs:
        try: sv=_embed([s[:400] for s in sents])
        except Exception: sv=None
    pairs=[]; idxmap=[]
    for i,sent in enumerate(sents):
        for c in [int(x) for x in re.findall(r'\[(\d+)\]', sent)]:
            if 1<=c<=len(docs):
                pairs.append([(docs[c-1].get('text') or ''),sent]); idxmap.append((i,c))
    nres=mcres=None
    if pairs:
        from concurrent.futures import ThreadPoolExecutor as _TT
        with _TT(max_workers=2) as ex:
            fn=ex.submit(_nli,pairs); fm2=ex.submit(_minicheck,pairs)
            try: nres=fn.result(timeout=40)
            except Exception: nres=None
            try: mcres=fm2.result(timeout=40)
            except Exception: mcres=None
    nli_by={}; mc_by={}
    if nres:
        for (i,c),sc in zip(idxmap,nres):
            nli_by.setdefault(i,[]).append(sc)
    if mcres:
        for (i,c),p in zip(idxmap,mcres):
            mc_by.setdefault(i,[]).append(p)
    thr_con=float(os.environ.get('GAMA_NLI_CONTHR','0.5'))
    thr_mc=float(os.environ.get('GAMA_MINICHECK_THR','0.5'))
    res=[]
    for i,sent in enumerate(sents):
        cites=[int(c) for c in re.findall(r'\[(\d+)\]', sent)]
        if not cites:
            if len(sent)>50: res.append({'claim':sent[:120],'cited':[],'supported':None,'sim':None,'nli':None,'con':None,'mc':None,'gate':'no-cite'})
            continue
        cos=None
        if sv and dvecs:
            vals=[_cos2(sv[i],dvecs[c-1]) for c in cites if 1<=c<=len(dvecs)]
            if vals: cos=round(max(vals),3)
        ent=con=None; gate='none'
        if i in nli_by and nli_by[i]:
            ent=round(max(s[0] for s in nli_by[i]),3)          # entailment
            con=round(max((s[2] if len(s)>2 else 0.0) for s in nli_by[i]),3)  # contradiction
        mc=round(max(mc_by[i]),3) if (i in mc_by and mc_by[i]) else None
        # F2 STAGED GATE + CONTRADICTION VETO + MINICHECK (2. verifikator)
        sup=None
        if con is not None and con>=thr_con and (ent is None or con>ent):
            sup=False; gate='contradiction-veto'
        elif ent is not None and ent>=thr_nli:
            sup=True; gate='nli'
        elif mc is not None and mc>=thr_mc:
            sup=True; gate='minicheck'
        elif cos is not None and cos>=thr_cos:
            sup=True; gate='embed'
        elif ent is not None or cos is not None or mc is not None:
            sup=False; gate='below-thr'
        if sup is None:
            sup=_lex(sent,docs,cites); gate='lexical'
        res.append({'claim':sent[:120],'cited':[str(c) for c in cites],'supported':sup,'sim':cos,'nli':ent,'con':con,'mc':mc,'gate':gate})
    return res
def verify(q,answer,docs):
    """NLI_VERIFY_V1: LLM verifikator pokrivenosti tvrdnji izvorima -> JSON."""
    src="\n".join("[%d] %s"%(i+1,(d.get('text') or '')[:500]) for i,d in enumerate(docs))
    sysm=("Ti si GAMA verifikator. Za svaku cinjenicnu tvrdnju iz ODGOVORA provjeri da li je podrzana IZVORIMA. "
          "Vrati ISKLJUCIVO JSON: {\"potvrdjeno\":N,\"nepotvrdjeno\":M,\"problemi\":[\"kratko\"]}")
    try:
        out=_chat('vllm7b',[{'role':'system','content':sysm},{'role':'user','content':"ODGOVOR:\n%s\n\nIZVORI:\n%s"%(answer[:3000],src)}],max_tokens=700,t=45)
        m=re.search(r'\{.*\}', out, re.S)
        return json.loads(m.group(0)) if m else {'raw':out[:200]}
    except Exception as e:
        return {'err':str(e)[:100]}

_L1={}; _L2=[]
_CACHE_FILE=os.environ.get('GAMA_RESEARCH_CACHE','/opt/gama-harness/out/research_cache.json')
_CACHE_TTL=float(os.environ.get('GAMA_RESEARCH_TTL','3600'))
def _cache_load():
    try:
        with open(_CACHE_FILE) as f: d=json.load(f)
        for k,v in (d.get('L1') or {}).items(): _L1[k]=v
        for row in (d.get('L2') or []):
            if len(row)>=3: _L2.append((row[0],row[1],row[2]))
    except Exception: pass
def _cache_save():
    try:
        os.makedirs(os.path.dirname(_CACHE_FILE),exist_ok=True)
        with open(_CACHE_FILE,'w') as f:
            json.dump({'L1':_L1,'L2':[(v,qq,ans) for v,qq,ans in _L2[-500:]]},f)
    except Exception: pass
_cache_load()
def _norm(q): return re.sub(r'\s+',' ',q.lower().strip())
def _cos(a,b):
    s=sum(x*y for x,y in zip(a,b)); na=sum(x*x for x in a)**.5; nb=sum(y*y for y in b)**.5; return s/(na*nb+1e-9)
_QM=[None]
def _query_model():
    """Auto-izbor RADNOG modela za query-expansion/HyDE (GW deepseek je mrtav -> probaj redom)."""
    if _QM[0]: return _QM[0]
    for m in [os.environ.get('GAMA_QUERY_MODEL',''),'deepseek-v4.1-flash','deepseek','deepseek-flash','qwen38','vllm7b']:
        if not m: continue
        try:
            o=_chat(m,[{'role':'user','content':'ping'}],max_tokens=5,t=15)
            if (o or '').strip(): _QM[0]=m; return m
        except Exception: pass
    _QM[0]='vllm7b'; return _QM[0]
def _variants(q,n=3):
    """RAG_FUSION_V1: deterministicke varijante (keyword permutacije) — najstabilnije."""
    w=re.findall(r'[a-zA-Z0-9čćžšđČĆŽŠĐ]{4,}', q.lower())
    if len(w)<2: return []
    return [' '.join(w), ' '.join(reversed(w)), ' '.join(w[:2])][:n]
_QDR=os.environ.get('QDRANT','http://127.0.0.1:6333').rstrip('/')
_QDR2=os.environ.get('QDRANT2','http://127.0.0.1:6340').rstrip('/')
_QDR2_COLS=[c.strip() for c in os.environ.get('GAMA_QDRANT2_COLS','gama_wiki_v1').split(',') if c.strip()]
_EMBQ=os.environ.get('GAMA_EMBED_URL','http://127.0.0.1:11434/v1/embeddings')
_EMBQ_LIST=[u.strip() for u in os.environ.get('GAMA_EMBED_URLS','http://127.0.0.1:8064/v1/embeddings,http://127.0.0.1:11434/v1/embeddings,http://127.0.0.1:11435/v1/embeddings').split(',') if u.strip()]
_EMBM=os.environ.get('GAMA_EMBED_MODEL','bge-m3')
_RCOLS=[c for c in os.environ.get('GAMA_RESEARCH_COLS','gama_wiki_v1,gama_openalex_v1,gama_arxiv_v1,gama_pubmed_v1,gama_keyless_v1,gama_web_v1,gama_web_en_v1,gama_brain_v1,gama_hybrid_v1,gama_epmc_v1,gama_crossref_v1,gama_biorxiv_v1,gama_doaj_v1,gama_zenodo_v1,gama_datacite_v1,gama_hal_v1,gama_s2_v1,gama_pmc_v1,gama_gdelt_v1,gama_ol_v1,gama_rss_v1,gama_reddit_v1,gama_hf_v1,gama_openaire_v1,gama_cc_v1,gama_figshare_v1,gama_dryad_v1,gama_books_v1,gama_se_v1,gama_plos_v1,gama_elife_v1,gama_reactome_v1,gama_openfda_v1,gama_chembl_v1,gama_ct_v1,gama_dailymed_v1,gama_nasa_v1,gama_osti_v1,gama_who_v1,gama_worldbank_v1,gama_rfc_v1,gama_gbif_v1,gama_bhs_v1,gama_ia_books_v1,gama_bhs_books_v1,gama_gbooks_v1,gama_fitness_v1,gama_cve_v1,gama_law_uk_v1,gama_news_v1,gama_hn_v1,gama_doab_v1,gama_radio_v1').split(',') if c]


def _post(url,body,t=40):
    r=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'},method='POST')
    return json.loads(urllib.request.urlopen(r,timeout=t).read().decode())


_EMBCACHE={}
# ---------------- CACHE L4: embedding (SQLite, cross-process) ----------------
_EMBDB = os.environ.get("GAMA_EMB_CACHE_DB", "/opt/gama-harness/out/_emb_cache.db")


def _emb_key(t):
    import hashlib as _h
    return _h.sha1((str(_EMBM) + "|" + t).encode("utf-8", "replace")).hexdigest()


def _emb_get(texts):
    """Vrati {text: vektor} iz perzistentnog keša."""
    import sqlite3, struct
    out = {}
    try:
        os.makedirs(os.path.dirname(_EMBDB), exist_ok=True)
        c = sqlite3.connect(_EMBDB, timeout=3)
        c.execute("CREATE TABLE IF NOT EXISTS emb(k TEXT PRIMARY KEY, n INTEGER, v BLOB)")
        ks = [_emb_key(t) for t in texts]
        q = ",".join("?" * len(ks))
        rows = c.execute("SELECT k,n,v FROM emb WHERE k IN (%s)" % q, ks).fetchall()
        byk = {k: (n, v) for k, n, v in rows}
        for t, k in zip(texts, ks):
            if k in byk:
                n, b = byk[k]
                out[t] = list(struct.unpack("%df" % n, b))
        c.close()
    except Exception:
        pass
    return out


def _emb_put(texts, vecs):
    import sqlite3, struct
    try:
        os.makedirs(os.path.dirname(_EMBDB), exist_ok=True)
        c = sqlite3.connect(_EMBDB, timeout=3)
        c.execute("CREATE TABLE IF NOT EXISTS emb(k TEXT PRIMARY KEY, n INTEGER, v BLOB)")
        c.executemany("INSERT OR REPLACE INTO emb(k,n,v) VALUES(?,?,?)",
                      [(_emb_key(t), len(v), struct.pack("%df" % len(v), *v))
                       for t, v in zip(texts, vecs) if v])
        c.commit(); c.close()
    except Exception:
        pass


def _embed_many(texts):
    keys=[t if isinstance(t,str) else str(t) for t in texts]
    # L4: prvo perzistentni keš (cross-process, ~5ms)
    _lost=[t for t in keys if t not in _EMBCACHE]
    if _lost:
        for t,v in _emb_get(_lost).items():
            _EMBCACHE[t]=v
    miss=[t for t in keys if t not in _EMBCACHE]
    if miss:
        try:
            import threading as _th
            _res={'data':None,'url':None}
            def _try(u):
                try:
                    r=[d['embedding'] for d in _post(u,{'model':_EMBM,'input':miss})['data']]
                    if r and _res['data'] is None: _res['data']=r; _res['url']=u
                except Exception: pass
            _ts=[_th.Thread(target=_try,args=(u,),daemon=True) for u in _EMBQ_LIST]
            for _t in _ts: _t.start()
            for _t in _ts: _t.join(timeout=15)
            data=_res['data']
            if data: _EMBCACHE['_last']=_res['url']
            if data:
                for kk,vv in zip(miss,data):
                    if len(_EMBCACHE)<3000: _EMBCACHE[kk]=vv
                try: _emb_put(miss,data)
                except Exception: pass
        except Exception:
            pass
    return [_EMBCACHE.get(t) for t in keys]  # EMB_ALIGN_V1 (None za promasaj, indeksi ostaju tacni)


def _multi_query(qq,k):
    vs=_embed_many([qq])
    return _multi_query_v(vs[0],k,text=qq) if vs else []


_ACT_CACHE={}
def _active_cols():
    import time as _tm
    c=_ACT_CACHE.get('t',0)
    if _tm.time()-c<600 and _ACT_CACHE.get('cols'): return _ACT_CACHE['cols']
    good=[]
    for col in _RCOLS:
        try:
            d=json.loads(urllib.request.urlopen(_QDR+'/collections/'+col,timeout=6).read())['result']
            if d.get('points_count',0)>=300: good.append(col)
        except Exception: pass
    _ACT_CACHE['t']=_tm.time(); _ACT_CACHE['cols']=good or _RCOLS
    return _ACT_CACHE['cols']

def _sparse_q(text):
    try:
        import gama_webindex as WI; return WI.sparse(text)  # HYBRID_V1
    except Exception: return None
def _multi_query_v(v,k,text=None):
    """MULTI_COL_V1: dense pretraga preko SVIH kolekcija (wiki/openalex/arxiv/pubmed/keyless/web/brain)."""
    out=[]
    from concurrent.futures import ThreadPoolExecutor as _TPE
    _SP=_sparse_q(text) if text else None
    def _one(c):
        rows=[]
        try:
            body={'query':v,'using':'dense','limit':k,'with_payload':True,'params':{'hnsw_ef':int(os.environ.get('GAMA_HNSW_EF','64'))}}
            try:
                r=_post(_QDR+'/collections/'+c+'/points/query',body)
            except Exception:
                body.pop('using',None)
                r=_post(_QDR+'/collections/'+c+'/points/query',body)
            for h in r.get('result',{}).get('points',[]):
                pl=h.get('payload',{}) or {}
                rows.append({'src':pl.get('src',''),'text':(pl.get('text','') or '')[:1600],'title':pl.get('title',''),'col':c})
        except Exception:
            pass
        if _SP is not None:
            try:
                rs=_post(_QDR+'/collections/'+c+'/points/query',{'query':_SP,'using':'sparse','limit':k,'with_payload':True})
                for h in rs.get('result',{}).get('points',[]):
                    pl=h.get('payload',{}) or {}
                    rows.append({'src':pl.get('src',''),'text':(pl.get('text','') or '')[:1600],'title':pl.get('title',''),'col':c})
            except Exception:
                pass
        if c in _QDR2_COLS:
            try:
                body={'query':v,'using':'dense','limit':k,'with_payload':True,'params':{'hnsw_ef':int(os.environ.get('GAMA_HNSW_EF','64'))}}
                try:
                    r2=_post(_QDR2+'/collections/'+c+'/points/query',body,t=12)
                except Exception:
                    body.pop('using',None)
                    r2=_post(_QDR2+'/collections/'+c+'/points/query',body,t=12)
                for h in r2.get('result',{}).get('points',[]):
                    pl=h.get('payload',{}) or {}
                    rows.append({'src':pl.get('src',''),'text':(pl.get('text','') or '')[:1600],'title':pl.get('title',''),'col':c})
            except Exception:
                pass
        return rows
    with _TPE(max_workers=16) as ex:
        for rows in ex.map(_one,_active_cols()):
            out.extend(rows)
    return out


def _os_bm25(q, k=20, timeout_ms=1500):
    """Leksička pretraga (OpenSearch :9200 preko SSH tunela). Fail-open."""
    try:
        body = json.dumps({
            "size": k,
            "query": {"multi_match": {"query": q, "fields": ["title^2", "content"],
                                      "type": "best_fields"}},
            "_source": ["title", "content", "path", "source"],
        }).encode()
        req = urllib.request.Request("http://127.0.0.1:9200/gama,gama-docs/_search",
                                     data=body, headers={"Content-Type": "application/json"})
        d = json.loads(urllib.request.urlopen(req, timeout=max(0.2, timeout_ms / 1000.0)).read())
        out = []
        for h in d.get("hits", {}).get("hits", []):
            src = h.get("_source") or {}
            txt = src.get("content") or ""
            key = src.get("path") or ("os:" + h.get("_id", ""))
            out.append({"src": key, "title": src.get("title") or "", "text": txt[:1200],
                        "col": "opensearch", "score": h.get("_score")})
        return out
    except Exception:
        return []


_RET_CACHE = {}
_RET_TTL = int(os.environ.get("GAMA_RET_CACHE_TTL", "600"))


def _retrieve_fused(q):
    """RAG_FUSION_V1: N varijanti upita -> Qdrant (varijante) + live_sources (original) -> RRF."""
    # L3: retrieval keš (TTL 600s) — mora biti PRIJE ijednog mrežnog poziva
    import hashlib as _h3
    _ck = _h3.md5((_norm(q) + "|" + os.environ.get('GAMA_RRF_K', '60') + "|" +
                   os.environ.get('GAMA_RAGFUSION_N', '3') + "|" + os.environ.get('GAMA_RAG_LIVE', '') + "|" +
                   os.environ.get('GAMA_HYDE', '0') + "|" + str(os.environ.get('GAMA_RAG_COLS', ''))).encode()).hexdigest()  # CACHE_KEY_PARAMS_V1
    _ce = _RET_CACHE.get(_ck)
    if _ce and time.time() - _ce[0] < _RET_TTL:
        return list(_ce[1])
    use=os.environ.get('GAMA_RAGFUSION','1') not in ('0','false','False')
    qhyde=''
    if os.environ.get('GAMA_HYDE','0') not in ('0','false','False'):
        try:
            qhyde=(_chat(_query_model(),[{'role':'system','content':'Napiši kratak (2-3 recenice) cinjenicni hipoteticki odgovor na upit, kao isjecak iz dokumenta. Bez uvoda.'},{'role':'user','content':q}],max_tokens=150,t=25) or '').strip()
        except Exception: qhyde=''
    _t0=int(os.environ.get('GAMA_RETR_TOP0','20')); _tv=int(os.environ.get('GAMA_RETR_TOPV','12'))
    qs=[q]+(_variants(q,int(os.environ.get('GAMA_RAGFUSION_N','3'))) if use else [])+([qhyde] if len(qhyde)>30 else [])
    try: _vecs=_embed_many(qs)
    except Exception: _vecs=[]
    def _one_rank(item):
        qi,qq=item
        _vf=(_vecs[qi] if qi<len(_vecs) else None)
        def _mq(): 
            return (_multi_query_v(_vf,_t0) if _vf else _multi_query(qq,_t0)) if qi==0 else (_multi_query_v(_vf,_tv) if _vf else _multi_query(qq,_tv))
        def _mqv():
            return _multi_query_v(_vf,_t0) if _vf else _multi_query(qq,_t0)
        from concurrent.futures import ThreadPoolExecutor as _TPE3
        if qi==0:
            with _TPE3(max_workers=2) as ex:
                fm=ex.submit(lambda: ((_multi_query_v(_vf,_t0) if _vf else _multi_query(qq,_t0)) or list(GI.query(qq,_t0))))
                fl=ex.submit(lambda: (live_sources(qq,6) if os.environ.get('GAMA_RAG_LIVE','0') not in ('0','false','False') else []))
                try: c=fm.result(timeout=30)
                except Exception: c=[]
                try: c=fl.result(timeout=int(os.environ.get('GAMA_LIVE_TIMEOUT','12')))+c
                except Exception: pass
        else:
            try: c=(_multi_query_v(_vf,_tv) if _vf else _multi_query(qq,_tv)) or list(GI.query(qq,_tv))
            except Exception: c=[]
        seen=set(); row=[]
        for d in c:
            k=d.get('src','')
            if k in seen: continue
            seen.add(k); row.append(d)
        return qi,row
    from concurrent.futures import ThreadPoolExecutor as _TPE2
    ranks=[None]*len(qs)
    _os_fut=None
    with _TPE2(max_workers=len(qs)+1) as ex:
        if os.environ.get('GAMA_OS_BM25','1') not in ('0','false','False'):
            _os_fut=ex.submit(_os_bm25, q, int(os.environ.get('GAMA_OS_K','20')))
        for qi,row in ex.map(_one_rank,list(enumerate(qs))):
            ranks[qi]=row
    # L3b: OpenSearch BM25 (paralelno sa Qdrantom — ne dodaje latenciju)
    if _os_fut is not None:
        try:
            _os = _os_fut.result(timeout=2.5)
            if _os: ranks.append(_os)
        except Exception:
            pass
    K=int(os.environ.get('GAMA_RRF_K','60')); score={}; byk={}
    try: _COLW=json.loads(os.environ.get('GAMA_COL_W','{}'))  # RRF_WEIGHTS_V1
    except Exception: _COLW={}
    for row in ranks:
        for i,d in enumerate(row):
            k=d.get('src','')
            if k not in byk: byk[k]=d
            _w=_COLW.get(d.get('col',''),1.0)
            score[k]=score.get(k,0.0)+_w/(K+i+1)
    _res = [byk[k] for k in sorted(score, key=lambda x: -score[x])]
    try:
        if len(_RET_CACHE) > 500:
            _RET_CACHE.clear()
        _RET_CACHE[_ck] = (time.time(), list(_res))
    except Exception:
        pass
    return _res


def ask(q,stream=False,lang=None):
    t0=time.time(); nq=_norm(q)
    if nq in _L1 and (time.time()-_L1[nq].get('ts',0))<_CACHE_TTL: return dict(_L1[nq],cached='L1')
    qv=None
    try:
        qv=GI.embed([q])[0]
        for vec,qq,ans in _L2[-300:]:
            if (time.time()-ans.get('ts',0))>=_CACHE_TTL: continue
            if _cos(qv,vec)>=float(os.environ.get('GAMA_CACHE_L2','0.88')): return dict(ans,cached='L2',similar=qq)
    except Exception: pass
    _ol=os.environ.get('GAMA_RAG_LIVE')
    os.environ['GAMA_RAG_LIVE']='1'          # dubinsko istraživanje: uvijek sa web izvorima
    ta=time.time(); cand=_retrieve_fused(q); t_ret=round(time.time()-ta,2)
    if _ol is None: os.environ.pop('GAMA_RAG_LIVE',None)
    else: os.environ['GAMA_RAG_LIVE']=_ol
    ta=time.time(); top=rerank(q,cand,8); t_rr=round(time.time()-ta,2)
    top=_enrich(top,4,2500)
    ta=time.time()
    if stream:
        def cb(ch): sys.stdout.write(ch); sys.stdout.flush()
        ans=synth(q,top,cb,lang=lang); sys.stdout.write("\n")
    else:
        ans=synth(q,top,lang=lang)
    t_sy=round(time.time()-ta,2)
    try: ans=attribute(ans,top)
    except Exception: pass
    from concurrent.futures import ThreadPoolExecutor as _TV2
    with _TV2(max_workers=2) as _exv:
        _f1=_exv.submit(claims,ans,top); _f2=_exv.submit(verify,q,ans,top)
        try: _cl=_f1.result(timeout=int(os.environ.get('GAMA_CLAIMS_TIMEOUT','45')))
        except Exception: _cl=[]
        try: _vf=_f2.result(timeout=int(os.environ.get('GAMA_CLAIMS_TIMEOUT','45')))
        except Exception: _vf={}
    if not _vf or not (_vf.get('potvrdjeno') or _vf.get('nepotvrdjeno')):
        _vf={'potvrdjeno':sum(1 for c in _cl if c.get('supported')),'nepotvrdjeno':sum(1 for c in _cl if c.get('supported') is False),'metod':'lexical-claim'}
    # ACC_GATE_V2: blokiraj SAMO ako odgovor sadrzi ime/broj kojeg NEMA u izvorima (anti-halucinacija)
    try:
        import re as _re2, unicodedata as _ud
        def _fold(t):
            t=(t or '').lower()
            return ''.join(c for c in _ud.normalize('NFKD',t) if not _ud.combining(c))
        _src=_fold(' '.join(((d.get('text','') or '')+' '+(d.get('title','') or '')) for d in top))
        _ents=set()
        for m in _re2.finditer(r'\b([A-Z\u010c\u0106\u0160\u0110\u017d][\w\u010c\u0106\u0160\u0110\u017d\u010d\u0107\u0161\u0111\u017e\-]{3,})\b', ans): _ents.add(m.group(1))
        for m in _re2.finditer(r'\b\d[\d\.,]{2,}\b', ans): _ents.add(m.group(0))
        _miss=[e for e in _ents if len(e)>=4 and _fold(e) not in _src]
        if _miss and not _vf.get('potvrdjeno'):
            ans='Ne mogu potvrditi iz dostupnih izvora (nepotvrdjeni podaci: %s).'%', '.join(_miss[:3])
    except Exception:
        pass
    res={'answer':ans,'sources':[d.get('src') for d in top],'fresh_sources':sum(1 for d in top if d.get('live')),
         'claims':_cl,'verification':_vf,
         'timing':{'retrieve':t_ret,'rerank':t_rr,'synth':t_sy,'total':round(time.time()-t0,2)}}
    try: res['citations']=spans(ans,top)
    except Exception: res['citations']=[]
    res['ts']=time.time()
    _L1[nq]=res
    if qv is not None: _L2.append((qv,q,res))
    _cache_save()
    return res
def ask_stream(q,on_token=None,on_stage=None,lang=None):
    if on_stage: on_stage('retrieve')
    cand=_retrieve_fused(q)
    if on_stage: on_stage('rerank')
    top=rerank(q,cand,8)
    top=_enrich(top,4,2500)
    if on_stage: on_stage('synth')
    ans=synth(q,top,on_token,lang=lang)
    try: ans=attribute(ans,top)
    except Exception: pass
    try: cl=claims(ans,top)
    except Exception: cl=[]
    try: vf=verify(q,ans,top)
    except Exception: vf={}
    if not vf or not (vf.get('potvrdjeno') or vf.get('nepotvrdjeno')):
        vf={'potvrdjeno':sum(1 for c in cl if c.get('supported')),'nepotvrdjeno':sum(1 for c in cl if c.get('supported') is False),'metod':'nli'}
    return {'answer':ans,'sources':[d.get('src') for d in top],'fresh_sources':sum(1 for d in top if d.get('live')),'claims':cl,'verification':vf,'citations':spans(ans,top) if 'spans' in globals() else []}
def deep(q,breadth=4,depth=2,budget_tokens=60000,on_stage=None,on_token=None,fanout=6,plan_first=False,auto=False,subq=None,steer=None,should_stop=None,lang=None):
    """DEEP_BUDGET_V1 (F3): wave-planner + gaps-frontier + token budzet + dedup.
    breadth = pod-pitanja po talasu, depth = broj talasa, budget_tokens = gornja granica konteksta."""
    def st(s):
        if on_stage:
            try: on_stage(s)
            except Exception: pass
    def tcount(s): return max(1,int(len(s or ''))/4)
    def plan(subq_,n):
        if subq:
            return list(subq)[:max(1,int(n))]
        pers=os.environ.get('GAMA_PLAN_PERSONAS','prakticar (upotreba), tehnicar (specifikacije), ekonomista (cijena/isplativost), kriticar (rizici/alternative)')
        pr=("Generisi tacno %d razlicitih kratkih pod-pitanja za dubinsko istrazivanje teme: %s. "
            "Pokrij vise perspektiva: %s. "
            "Vazno: %d linija, svaka linija jedno pitanje, bez numeracije i bez uvoda."%(n,subq_,pers,n))
        try:
            out=_chat(os.environ.get('GAMA_PLAN_MODEL','vllm7b'),[{'role':'user','content':pr}],max_tokens=500,t=30)
            qs=[re.sub(r'^[\-\*\d\.\)\s]+','',x).strip() for x in (out or '').splitlines()]
            qs=[x for x in qs if len(x)>8][:n]
            return qs or [subq_]
        except Exception:
            return [subq_]
    if auto:  # ADAPTIVE_EFFORT_V1 (Anthropic/jina stil): tier po tezini upita
        s=(str(q) or '').lower()
        if any(k in s for k in ('uporedi',' vs ','razlika','poredjenje','compare','alternative')): breadth,depth,budget_tokens=4,2,50000
        elif any(k in s for k in ('detaljno','duboko','sve o','analiziraj','istrazi','izvjestaj','report')): breadth,depth,budget_tokens=6,3,90000
        else: breadth,depth,budget_tokens=2,1,20000
    frontier=[q]; seen=set(); cand=[]; waves=[]; budget=budget_tokens
    import concurrent.futures as _cf
    def _fetch(sq):
        try: return sq,(live_sources(sq,5) or [])
        except Exception: return sq,[]
    def _collect(src):
        nonlocal budget
        for s in src:
            k=s.get('src','')
            if k and k not in seen:
                seen.add(k); cand.append(s); budget-=tcount(s.get('text') or '')
    if plan_first:
        st('plan')
        tasks=plan(q, int(breadth)*max(1,int(depth)))
        with _cf.ThreadPoolExecutor(max_workers=max(2,int(fanout))) as _ex:
            for sq,src in _ex.map(_fetch,tasks): _collect(src)
        waves=[{'wave':0,'tasks':len(tasks),'sources':len(cand),'budget_left':budget,'mode':'plan-first'}]
    else:
        prev=0
        for d in range(max(1,int(depth))):
            if budget<=0: break
            if should_stop and should_stop():
                waves.append({'wave':d+1,'mode':'cancelled'}); break
            if steer:
                extra=steer.get('q') or []
                if extra: frontier=list(frontier)+list(extra); steer['q']=[]
            st('wave%d'%(d+1))
            tasks=[]
            for g in frontier:
                for sq in plan(g,breadth):
                    tasks.append(sq)
                if len(tasks)>=breadth*2: break
            newfront=[]
            with _cf.ThreadPoolExecutor(max_workers=max(2,int(fanout))) as _ex:
                for sq,src in _ex.map(_fetch,tasks):
                    _collect(src); newfront.append(sq)
            grew=len(cand)-prev; prev=len(cand)
            waves.append({'wave':d+1,'tasks':len(tasks),'sources':len(cand),'new':grew,'budget_left':budget})
            if d>0 and grew==0:  # DEADEND_V1: nema novih izvora -> stop (steti budzetu)
                waves.append({'wave':d+1,'mode':'dead-end','sources':len(cand)}); break
            frontier=newfront or [q]
    st('rerank')
    top=rerank(q,cand,10)
    top=_enrich(top,4,2500)
    st('synth')
    ans=synth(q,top,on_token,max_tokens=3000,lang=lang)
    try: ans=attribute(ans,top)
    except Exception: pass
    try: cl=claims(ans,top)
    except Exception: cl=[]
    try: vf=verify(q,ans,top)
    except Exception: vf={}
    if not vf or not (vf.get('potvrdjeno') or vf.get('nepotvrdjeno')):
        vf={'potvrdjeno':sum(1 for c in cl if c.get('supported')),'nepotvrdjeno':sum(1 for c in cl if c.get('supported') is False),'metod':'nli-staged'}
    return {'answer':ans,'sources':[d.get('src') for d in top],'waves':waves,'claims':cl,
            'verification':vf,'citations':spans(ans,top),
            'budget':{'cap':budget_tokens,'used':tcount(ans)+sum(tcount(d.get('text') or '') for d in top)}}

def mass(text,n=1000):
    """MASS_FANOUT_V1: posalji N zadataka u gama_fanout_api (:8900, 21 engine) -> report."""
    url=os.environ.get('GAMA_FANOUT_URL','http://127.0.0.1:8900')+'/fanout'
    body=json.dumps({'text':str(text),'n':int(n)}).encode()
    req=urllib.request.Request(url,data=body,headers={'Content-Type':'application/json'})
    return json.loads(urllib.request.urlopen(req,timeout=900).read().decode())

def gen_plan(q,n=6):
    """PLAN_V1 (R7): vrati pod-pitanja BEZ izvrsenja (za human approve/revise)."""
    pers=os.environ.get('GAMA_PLAN_PERSONAS','prakticar, tehnicar, ekonomista, kriticar')
    pr=("Generisi tacno %d razlicitih kratkih pod-pitanja za dubinsko istrazivanje teme: %s. "
        "Pokrij perspektive: %s. Vazno: %d linija, jedno pitanje po liniji, bez numeracije."%(n,q,pers,n))
    for _ in range(2):
        try:
            out=_chat(os.environ.get('GAMA_PLAN_MODEL','vllm7b'),[{'role':'user','content':pr}],max_tokens=500,t=30)
            qs=[re.sub(r'^[\-\*\d\.\)\s]+','',x).strip() for x in (out or '').splitlines()]
            qs=[x for x in qs if len(x)>8][:n]
            if qs: return qs
        except Exception:
            pass
    return [q]

_JOBS={}
_JOBS_DIR=os.environ.get('GAMA_JOBS_DIR','/opt/gama-harness/out/jobs')
def _jsave(j):
    try:
        os.makedirs(_JOBS_DIR,exist_ok=True)
        json.dump({k:v for k,v in j.items() if k!='events'},open(_JOBS_DIR+'/'+j['id']+'.json','w'),ensure_ascii=False)
    except Exception: pass
def job_start(q,plan_first=False,auto=False,breadth=4,depth=2,n=6):
    import uuid
    jid=uuid.uuid4().hex[:12]
    plan=gen_plan(q,n)
    j={'id':jid,'q':q,'state':'awaiting_approval','plan':plan,'events':[{'type':'plan_ready','plan':plan}],
       'steer':{'q':[]},'stop':False,'plan_first':plan_first,'auto':auto,'breadth':breadth,'depth':depth}
    _JOBS[jid]=j; _jsave(j); return j
def job_approve(jid,subq=None):
    j=_JOBS.get(jid)
    if not j or j['state'] not in ('awaiting_approval','planning'): return None
    j['state']='running'; j['plan']=subq or j['plan']
    def run():
        try:
            def ev(o): j['events'].append(o)
            r=deep(j['q'],breadth=j['breadth'],depth=j['depth'],plan_first=j['plan_first'],auto=j['auto'],
                   subq=j['plan'],steer=j['steer'],should_stop=lambda: j['stop'],
                   on_stage=lambda s:ev({'type':'stage','stage':s}),on_token=lambda t:ev({'type':'token','t':t}))
            ev({'type':'done','sources':r.get('sources'),'verification':r.get('verification'),
                'citations':r.get('citations'),'waves':r.get('waves')}); j['state']='done'
        except Exception as e:
            j['events'].append({'type':'error','err':str(e)[:200]}); j['state']='failed'
        _jsave(j)
    import threading; threading.Thread(target=run,daemon=True).start(); _jsave(j); return j
def job_steer(jid,text,mode='queue'):
    j=_JOBS.get(jid)
    if not j: return None
    j['steer']['q'].append(str(text)); return {'ok':True,'queued':len(j['steer']['q'])}
def job_cancel(jid):
    j=_JOBS.get(jid)
    if j: j['stop']=True
    return {'ok':bool(j)}

def serve(port=8088):
    import json as J, urllib.parse as UP
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    NL=chr(10)
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            u=UP.urlparse(self.path); qs=UP.parse_qs(u.query); q=(qs.get('q') or [''])[0]
            if u.path=='/health':
                self.send_response(200); self.send_header('Content-Type','text/plain'); self.end_headers(); self.wfile.write(b'ok'); return
            if u.path=='/deep/plan':
                n=int((qs.get('n') or ['6'])[0])
                b=J.dumps({'q':q,'plan':gen_plan(q,n)},ensure_ascii=False).encode()
                self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(b); return
            if u.path=='/deep/start' and q:
                j=job_start(q,(qs.get('plan_first') or ['0'])[0] in ('1','true','yes'),
                            (qs.get('auto') or ['0'])[0] in ('1','true','yes'),
                            int((qs.get('breadth') or ['4'])[0]),int((qs.get('depth') or ['2'])[0]),
                            int((qs.get('n') or ['6'])[0]))
                b=J.dumps({'job':j['id'],'state':j['state'],'plan':j['plan']},ensure_ascii=False).encode()
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b);return
            if u.path.startswith('/deep/') and qs.get('job'):
                jid=qs['job'][0]; j=_JOBS.get(jid)
                if u.path=='/deep/state':
                    b=J.dumps({k:(j or {}).get(k) for k in ('id','q','state','plan')},ensure_ascii=False).encode()
                    self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b);return
                if u.path=='/deep/approve':
                    sub=None
                    if qs.get('subq'):
                        try: sub=J.loads(qs['subq'][0])
                        except Exception: sub=None
                    jj=job_approve(jid,sub)
                    b=J.dumps({'ok':bool(jj),'state':(jj or {}).get('state')},ensure_ascii=False).encode()
                    self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b);return
                if u.path=='/deep/steer':
                    job_steer(jid,(qs.get('text') or [''])[0],(qs.get('mode') or ['queue'])[0])
                    b=b'{"ok":true}';self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b);return
                if u.path=='/deep/cancel':
                    job_cancel(jid);b=b'{"ok":true}';self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b);return
                if u.path=='/deep/stream' and j:
                    since=int((qs.get('since') or ['0'])[0])
                    self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Cache-Control','no-cache');self.send_header('Connection','keep-alive');self.end_headers()
                    def evs(o):
                        try: self.wfile.write(('data: '+J.dumps(o,ensure_ascii=False)+NL+NL).encode()); self.wfile.flush()
                        except Exception: pass
                    i=since; t0=time.time()
                    while time.time()-t0<150:
                        while i<len(j['events']):
                            e=j['events'][i]; i+=1; evs(e)
                            if e.get('type') in ('done','error'): return
                        if j['state'] in ('done','failed','cancelled'): return
                        time.sleep(0.4)
                    return
                self.send_response(404);self.end_headers();self.wfile.write(b'no job');return
            if u.path not in ('/research','/deep') or not q:
                self.send_response(400); self.end_headers(); self.wfile.write(b'need ?q='); return
            self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.send_header('Cache-Control','no-cache'); self.send_header('Connection','keep-alive'); self.end_headers()
            def ev(o):
                try: self.wfile.write(('data: '+J.dumps(o,ensure_ascii=False)+NL+NL).encode()); self.wfile.flush()
                except Exception: pass
            try:
                if u.path=='/deep':
                    br=int((qs.get('breadth') or ['4'])[0]); dp=int((qs.get('depth') or ['2'])[0])
                    pf=((qs.get('plan_first') or qs.get('pf') or ['0'])[0] in ('1','true','yes'))
                    au=((qs.get('auto') or ['0'])[0] in ('1','true','yes'))
                    lg=(qs.get('lang') or [''])[0] or None
                    sub=None
                    if qs.get('subq'):
                        try: sub=J.loads(qs.get('subq')[0])
                        except Exception: sub=None
                    r=deep(q,breadth=br,depth=dp,plan_first=pf,auto=au,subq=sub,lang=lg,on_token=lambda t:ev({'type':'token','t':t}),on_stage=lambda s:ev({'type':'stage','stage':s}))
                else:
                    lg=(qs.get('lang') or [''])[0] or None
                    r=ask_stream(q,lang=lg,on_token=lambda t:ev({'type':'token','t':t}),on_stage=lambda s:ev({'type':'stage','stage':s}))
                ev({'type':'done','sources':r.get('sources'),'fresh_sources':r.get('fresh_sources'),'verification':r.get('verification'),'waves':r.get('waves')})
            except Exception as e: ev({'type':'error','err':str(e)[:200]})
        def log_message(self,*a): pass
    print('gama_research SSE :%d  GET /research?q=...'%port); ThreadingHTTPServer(('0.0.0.0',port),H).serve_forever()

if __name__=='__main__':
    c=sys.argv[1] if len(sys.argv)>1 else 'ask'
    if c=='ask':
        st=('-s' in sys.argv); args=[a for a in sys.argv[2:] if a!='-s' and not a.startswith('--lang=')]
        lg=next((a.split('=',1)[1] for a in sys.argv[2:] if a.startswith('--lang=')),None)
        r=ask(' '.join(args),stream=st,lang=lg)
        if not st: print(json.dumps(r,ensure_ascii=False,indent=1))
    elif c=='deep':
        br=4; dp=2; pf=False; au=False; lg=None; args=[]
        for a in sys.argv[2:]:
            if a.startswith('--breadth='): br=int(a.split('=')[1])
            elif a.startswith('--depth='): dp=int(a.split('=')[1])
            elif a=='--plan-first': pf=True
            elif a=='--auto': au=True
            elif a.startswith('--lang='): lg=a.split('=',1)[1]
            else: args.append(a)
        r=deep(' '.join(args),breadth=br,depth=dp,plan_first=pf,auto=au,lang=lg)
        print(json.dumps(r,ensure_ascii=False,indent=1))
    elif c=='plan':
        n=6; args=[]
        for a in sys.argv[2:]:
            if a.startswith('--n='): n=int(a.split('=')[1])
            else: args.append(a)
        print(json.dumps(gen_plan(' '.join(args),n),ensure_ascii=False,indent=1))
    elif c=='mass':
        n=1000
        args=[]
        for a in sys.argv[2:]:
            if a.startswith('--n='): n=int(a.split('=')[1])
            else: args.append(a)
        r=mass(' '.join(args),n)
        print(json.dumps(r,ensure_ascii=False,indent=1)[:4000])
    elif c=='serve':
        serve(int(sys.argv[2]) if len(sys.argv)>2 else 8088)
