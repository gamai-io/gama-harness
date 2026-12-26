#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_embed_worker.py — LOCAL embed worker: pulls tasks from queue and embeds via Vast embedder."""
import os, time, json, urllib.request

EQ = os.environ.get('EQ', 'http://127.0.0.1:8087')
def _tok():
    return os.environ.get('EQ_TOKEN', '')
EMBEDS = [u for u in os.environ.get(
    'EMBEDS',
    'http://127.0.0.1:8064/v1/embeddings'
).split(',') if u]


def req(method, url, body=None, t=150):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(r, timeout=t).read().decode())


def embed(texts):
    last = None
    for u in EMBEDS:
        for _ in range(3):
            try:
                rr = req('POST', u, {'model': 'bge-m3', 'input': texts})
                return [d['embedding'] for d in rr['data']]
            except Exception as e:
                last = e
                time.sleep(1.0)
    raise last


while True:
    try:
        g = req('GET', EQ + '/get?token=' + _tok())
    except Exception:
        time.sleep(1.0)
        continue
    if not g.get('id'):
        time.sleep(0.05)
        continue
    try:
        v = embed(g['texts'])
        req('POST', EQ + '/done', {'token': _tok(), 'id': g['id'], 'vectors': v})
    except Exception:
        time.sleep(0.5)
