#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_index.py — hibridni retrieval (dense bge-m3 + sparse BM25) nad Qdrantom. CLI: create|index [dir]|query <q>"""
import sys,os,json,re,hashlib,urllib.request,glob,uuid
Q=os.environ.get("QDRANT","http://127.0.0.1:6333"); E=os.environ.get("EMBED","http://127.0.0.1:8064/v1/embeddings")
COL="gama_hybrid_v1"
def _req(method,url,body=None,t=60):
    data=json.dumps(body).encode() if body is not None else None
    req=urllib.request.Request(url,data=data,method=method,headers={'Content-Type':'application/json'})
    return json.loads(urllib.request.urlopen(req,timeout=t).read().decode())
def embed(texts):
    texts=[t[:2000] for t in texts]
    r=_req('POST',E,{'model':'bge-m3','input':texts})
    return [d['embedding'] for d in r['data']]
def sparse(text,dim=1<<20):
    tf={}
    for tk in re.findall(r'[a-zA-Z0-9]{2,}', text.lower()):
        h=int(hashlib.md5(tk.encode()).hexdigest(),16)%dim; tf[h]=tf.get(h,0)+1
    idx=list(tf.keys()); return {'indices':idx,'values':[float(tf[i]) for i in idx]}
def ensure():
    try:
        _req('GET',Q+'/collections/'+COL,t=5); print("collection postoji"); return
    except Exception: pass
    _req('PUT',Q+'/collections/'+COL,{'vectors':{'dense':{'size':1024,'distance':'Cosine'}},'sparse_vectors':{'sparse':{}}})
    print("collection kreirana")
def upsert(docs):
    pts=[]
    for i in range(0,len(docs),16):
        ch=docs[i:i+16]; vecs=embed([d['text'] for d in ch])
        for d,v in zip(ch,vecs):
            pid=str(uuid.uuid5(uuid.NAMESPACE_URL, d.get('src','')+d['text'][:120]))
            pts.append({'id':pid,'vector':{'dense':v,'sparse':sparse(d['text'])},'payload':{'text':d['text'][:1800],'src':d.get('src','')}})
    _req('PUT',Q+'/collections/'+COL+'/points?wait=true',{'points':pts}); return len(pts)
def query(q,k=6):
    v=embed([q])[0]; sp=sparse(q)
    d=_req('POST',Q+'/collections/'+COL+'/points/query',{'query':v,'using':'dense','limit':20,'with_payload':True}).get('result',{}).get('points',[])
    s=_req('POST',Q+'/collections/'+COL+'/points/query',{'query':{'indices':sp['indices'],'values':sp['values']},'using':'sparse','limit':20,'with_payload':True}).get('result',{}).get('points',[])
    rrf={}
    for lst in (d,s):
        for rank,h in enumerate(lst): rrf[h['id']]=rrf.get(h['id'],0)+1.0/(60+rank)
    pm={h['id']:h.get('payload',{}) for h in d+s}
    top=sorted(rrf.items(),key=lambda x:-x[1])[:k]
    return [{'rrf':round(sc,4),'src':pm.get(i,{}).get('src',''),'text':pm.get(i,{}).get('text','')[:120]} for i,sc in top]
if __name__=='__main__':
    c=sys.argv[1] if len(sys.argv)>1 else 'create'
    if c=='create': ensure()
    elif c=='index':
        d=sys.argv[2] if len(sys.argv)>2 else '/opt/gama-harness/.agents/memory/gama'
        docs=[]
        for fp in sorted(glob.glob(d+'/*.md'))[:50]:
            t=open(fp,encoding='utf-8',errors='replace').read()
            for i in range(0,min(len(t),4800),1200):
                ch=t[i:i+1200]
                if len(ch.strip())>60: docs.append({'text':ch,'src':os.path.basename(fp)})
        ensure(); print("indexed",upsert(docs))
    elif c=='query': print(json.dumps(query(' '.join(sys.argv[2:])),ensure_ascii=False,indent=1))
