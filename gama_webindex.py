#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_webindex.py — SELF-HOST verticalni web indeks.
crawl (trafilatura) -> embed (bge-m3) -> Qdrant 'gama_web_v1' (hibrid dense+sparse, RRF).
CLI: ensure | index <seeds.txt> [max_pages] | query <q...> | status
"""
import sys, os, json, re, hashlib, time, urllib.request, urllib.parse, uuid

Q = os.environ.get('QDRANT', 'http://127.0.0.1:6333')
E = os.environ.get('EMBED', 'http://127.0.0.1:8064/v1/embeddings')
COL = os.environ.get('WEBINDEX_COL', 'gama_web_v1')
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) GAMA-Indexer/1.0'}
try:
    import trafilatura as _traf
except Exception:
    _traf = None


def _req(method, url, body=None, t=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=t).read().decode())


_EMBEDS = [u.strip() for u in os.environ.get(
    'EMBEDS',
    E + ',http://127.0.0.1:8064/v1/embeddings,http://127.0.0.1:8064/v1/embeddings'
).split(',') if u.strip()]


def embed(texts, tries=6):
    _eq = os.environ.get('EQ')
    if _eq:
        try:
            _tok = os.environ.get('EQ_TOKEN', 'gama_eq_2026')
            r = _req('POST', _eq + '/put', {'token': _tok, 'texts': [str(t)[:2000] for t in texts]}, t=30)
            _i = r['id']
            _t0 = time.time()
            while time.time() - _t0 < 120:
                rr = _req('GET', _eq + '/result?token=%s&id=%s' % (_tok, _i), None, t=30)
                if rr.get('vectors'):
                    return rr['vectors']
                time.sleep(0.15)
        except Exception:
            pass
    last = None
    for u in _EMBEDS:
        for _ in range(tries):
            try:
                r = _req('POST', u, {'model': 'bge-m3', 'input': [str(t)[:2000] for t in texts]}, t=120)
                return [d['embedding'] for d in r['data']]
            except Exception as e:
                last = e
                time.sleep(2.0)
    raise last


def sparse(text, dim=1 << 20):
    tf = {}
    for tk in re.findall(r'[a-zA-Z0-9]{2,}', (text or '').lower()):
        h = int(hashlib.md5(tk.encode()).hexdigest(), 16) % dim
        tf[h] = tf.get(h, 0) + 1
    idx = list(tf.keys())
    return {'indices': idx, 'values': [float(tf[i]) for i in idx]}


def existing_ids(col=None):
    c = col or COL
    ids = set()
    off = None
    while True:
        body = {'limit': 2000, 'with_payload': False, 'with_vector': False}
        if off is not None:
            body['offset'] = off
        r = _req('POST', Q + '/collections/' + c + '/points/scroll', body, t=60)
        res = r['result']['points']
        for p in res:
            ids.add(str(p['id']))
        off = r['result'].get('next_page_offset')
        if not off or not res:
            break
    return ids


def ensure(col=None):
    c = col or COL
    try:
        _req('GET', Q + '/collections/' + c, t=5)
        return False
    except Exception:
        pass
    _req('PUT', Q + '/collections/' + c,
         {'vectors': {'dense': {'size': 1024, 'distance': 'Cosine'}}, 'sparse_vectors': {'sparse': {}}})
    return True


def fetch(url, t=15):
    try:
        req = urllib.request.Request(url, headers=UA)
        return urllib.request.urlopen(req, timeout=t).read(400000).decode('utf-8', 'replace')
    except Exception:
        return ''


def extract(html, url):
    if _traf is None:
        return ''
    try:
        md = _traf.extract(html, url=url, output_format='txt', include_comments=False, include_tables=True, favor_recall=True)
        return md if (md and len(md.strip()) > 200) else ''
    except Exception:
        return ''


def _links(html, base):
    from urllib.parse import urljoin, urlparse
    out = []
    for m in re.finditer(r'href="([^"#]+)"', html or ''):
        u = urljoin(base, m.group(1))
        if urlparse(u).scheme in ('http', 'https'):
            out.append(u.split('#')[0])
    return out


def upsert(docs, col=None):
    c = col or COL
    pts = []
    for i in range(0, len(docs), 64):
        ch = docs[i:i + 64]
        vecs = embed([d['text'] for d in ch])
        for d, v in zip(ch, vecs):
            pid = str(uuid.uuid5(uuid.NAMESPACE_URL, d.get('doc_id', '') + d.get('src', '') + d['text'][:120]))
            payload = {'text': d['text'][:1800], 'src': d.get('src', ''), 'title': d.get('title', '')}
            for k in ('doc_id', 'section', 'page', 'lang'):
                if d.get(k) is not None:
                    payload[k] = d.get(k)
            pts.append({'id': pid, 'vector': {'dense': v, 'sparse': sparse(d['text'])}, 'payload': payload})
    if pts:
        _req('PUT', Q + '/collections/' + c + '/points?wait=false', {'points': pts})
    return len(pts)


def _title(html):
    m = re.search(r'<title[^>]*>(.*?)</title>', html or '', re.I | re.S)
    if m:
        return re.sub(r'\s+', ' ', m.group(1)).strip()[:160]
    return ''


def crawl(seeds, max_pages=40, depth=1, same_domain=True):
    from urllib.parse import urlparse
    seen = set()
    queue = [(s, 0) for s in seeds]
    docs = []
    while queue and len(docs) < max_pages:
        u, dp = queue.pop(0)
        if u in seen:
            continue
        seen.add(u)
        html = fetch(u)
        if not html:
            continue
        txt = extract(html, u)
        if txt:
            dom = urlparse(u).netloc
            ttl = _title(html) or dom
            lead = re.sub(r'\s+', ' ', txt[:220]).strip()
            head = '%s (%s) — %s' % (ttl, dom, lead)  # CONTEXTUAL_HEADER_V1
            for j in range(0, min(len(txt), 8000), 1500):
                ch = txt[j:j + 1500]
                if len(ch.strip()) > 150:
                    docs.append({'text': '[%s] %s' % (head, ch), 'src': u, 'title': ttl})
        if dp < depth:
            base = urlparse(u)
            for l in _links(html, u):
                lp = urlparse(l)
                if same_domain and lp.netloc != base.netloc:
                    continue
                if re.search(r'\.(pdf|jpg|jpeg|png|gif|zip|mp4|css|js|svg)$', lp.path.lower()):
                    continue
                if len(queue) < 400:
                    queue.append((l, dp + 1))
    return docs


def index(seeds, max_pages=40, depth=1):
    created = ensure()
    docs = crawl(seeds, max_pages, depth)
    n = upsert(docs) if docs else 0
    return {'created': created, 'pages_indexed': n, 'seeds': len(seeds)}


def query(q, k=6, col=None):
    c = col or COL
    try:
        v = embed([q])[0]
        sp = sparse(q)
        d = _req('POST', Q + '/collections/' + c + '/points/query',
                 {'query': v, 'using': 'dense', 'limit': 20, 'with_payload': True}).get('result', {}).get('points', [])
        s = _req('POST', Q + '/collections/' + c + '/points/query',
                 {'query': {'indices': sp['indices'], 'values': sp['values']}, 'using': 'sparse', 'limit': 20, 'with_payload': True}).get('result', {}).get('points', [])
    except Exception:
        return []
    rrf = {}
    for lst in (d, s):
        for rank, h in enumerate(lst):
            rrf[h['id']] = rrf.get(h['id'], 0) + 1.0 / (60 + rank)
    pm = {h['id']: h.get('payload', {}) for h in d + s}
    top = sorted(rrf.items(), key=lambda x: -x[1])[:k]
    return [{'src': pm.get(i, {}).get('src', ''), 'text': pm.get(i, {}).get('text', '')[:500], 'live': False} for i, _ in top]


if __name__ == '__main__':
    c = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if c == 'ensure':
        print(json.dumps({'created': ensure()}))
    elif c == 'index':
        seeds = [l.strip() for l in open(sys.argv[2], encoding='utf-8') if l.strip().startswith('http')] if len(sys.argv) > 2 else []
        print(json.dumps(index(seeds, int(sys.argv[3]) if len(sys.argv) > 3 else 40, int(sys.argv[4]) if len(sys.argv) > 4 else 1)))
    elif c == 'query':
        print(json.dumps(query(' '.join(sys.argv[2:])), ensure_ascii=False, indent=1))
    else:
        try:
            print(json.dumps(_req('GET', Q + '/collections/' + COL)['result'], ensure_ascii=False)[:300])
        except Exception as e:
            print('nema kolekcije:', e)
