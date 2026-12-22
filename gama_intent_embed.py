#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_intent_embed.py — embedding-based intent router with abstention (no LLM).

Semantic-router / SetFit-style classifier:
  * intent examples come from config/intents.yaml (if present) or the built-in set;
  * every text is embedded through a local embedding HTTP service
    (INTENT_EMBED_URL, default http://127.0.0.1:8064/v1/embeddings; optional
    INTENT_EMBED_FALLBACK_URL, default http://127.0.0.1:8066/v1/embeddings);
  * class score = cosine similarity to class exemplars (scorer=knn, semantic-router)
    or to the class centroid (scorer=centroid, INTENT_SCORER);
  * abstention when max_sim < INTENT_SIM_MIN or (top1 - top2) < INTENT_MARGIN_MIN;
  * query embeddings are kept in an LRU (256 entries, 300 s TTL) so a repeated
    query is classified in well under 1 ms;
  * fail-open: if no embedding service answers, classify() returns None and the
    caller must fall through to the LLM router.

API:
    classify(text) -> {"intent", "sim", "second", "margin", "action"|None,
                       "abstained", ...} | None

Note on thresholds: the specification default prag is 0.80 for centroid cosine,
but a multilingual MiniLM compresses paraphrases to 0.5-0.75, so 0.80 abstains on
clear intents (measured 2026-11-15).  Model profiles below are calibrated
thresholds for the local models; overridable with INTENT_SIM_MIN /
INTENT_MARGIN_MIN.  Evidence: bench/intent_embed_bench.json.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None

DEFAULT_URL = os.environ.get("INTENT_EMBED_URL", "http://127.0.0.1:8064/v1/embeddings")
DEFAULT_FALLBACK_URL = os.environ.get(
    "INTENT_EMBED_FALLBACK_URL", "http://127.0.0.1:8066/v1/embeddings"
)
DEFAULT_MODEL = os.environ.get("INTENT_EMBED_MODEL", "minilm-multi")
DEFAULT_TIMEOUT = float(os.environ.get("INTENT_EMBED_TIMEOUT", "2.0"))
DEFAULT_CACHE_SIZE = int(os.environ.get("INTENT_CACHE_SIZE", "256"))
DEFAULT_CACHE_TTL = float(os.environ.get("INTENT_CACHE_TTL", "300"))
DEFAULT_SCORER = os.environ.get("INTENT_SCORER", "knn")
CACHE_DIR = os.environ.get("INTENT_CACHE_DIR", "/opt/gama-harness/cache")
CONFIG_CANDIDATES = [
    os.environ.get("INTENT_CONFIG", ""),
    "/opt/gama-harness/config/intents_embed.yaml",
    "/opt/gama-harness/config/intents.yaml",
]
CONFIG_PATH = next(
    (p for p in CONFIG_CANDIDATES if p and os.path.isfile(p)),
    "/opt/gama-harness/config/intents_embed.yaml",
)

# Calibrated per-model thresholds (measured 2026-11-15, see bench/intent_embed_bench.py).
MODEL_PROFILES = {
    "minilm-multi": {"dim": 384, "sim_min": 0.60, "margin_min": 0.12},
    "e5-small": {"dim": 384, "sim_min": 0.60, "margin_min": 0.12},
    "nomic-v1.5": {"dim": 768, "sim_min": 0.55, "margin_min": 0.10},
    "bge-m3": {"dim": 1024, "sim_min": 0.50, "margin_min": 0.06},
}

ACTIONS = {
    "pozdrav": "chat",
    "status": "status",
    "capability": "capability",
    "screenshot": "screenshot",
    "matematika": "math",
    "fajl": "find",
    "dokument": "doc",
    "novosti": "news",
    "nastavi": "continue",
    "help": "help",
    "ostalo": None,
}

BUILTIN_EXAMPLES: Dict[str, List[str]] = {
    "pozdrav": [
        "zdravo", "dobar dan", "cao", "hej", "dobro jutro", "dobar vecer",
        "lijep pozdrav", "pozdrav", "zdravo gama", "cao cao", "zdravo kako si",
        "dobro jutro svima", "pozdrav druze", "hej hej", "dobro vece",
        "pozdravljam te", "cao gama", "zdravo svima", "dobar dan svima", "cao svima",
    ],
    "status": [
        "kako si", "sta ima", "kako ide", "jesi li tu", "kakvo je stanje",
        "status sistema", "kako radi sistem", "je li sve u redu", "provjeri stanje",
        "ima li problema", "kako je sistem", "radi li sve", "jesi li online",
        "kakvo je trenutno stanje", "da li si dostupan", "ima li gresaka",
        "kako stojimo", "je li sve ok", "provjeri da li radi", "status svih servisa",
    ],
    "capability": [
        "sta mozes", "koje mogucnosti imas", "sta umijes", "koje alate imas",
        "cime se bavis", "sta sve znas", "koje funkcije imas", "mozes li mi pomoci",
        "sta podrzavas", "koje sposobnosti imas", "sta ti mozes",
        "koje su ti mogucnosti", "sta sve umijes", "koje alate imas na raspolaganju",
        "koje zadatke mozes", "sta znas da radis", "koje su tvoje funkcije",
        "mozes li da radis sve", "koje sposobnosti posjedujes", "cime se sve bavis",
    ],
    "screenshot": [
        "napravi screenshot", "slikaj ekran", "snimi ekran", "daj mi snimak ekrana",
        "uslikaj monitor", "screenshot", "pogledaj ekran", "sta je na ekranu",
        "snimi displej", "uhvati sliku ekrana", "napravi snimak ekrana",
        "uslikaj ekran", "snimi mi ekran", "daj screenshot",
        "pokazi mi kako izgleda ekran", "slikaj monitor", "uhvati ekran",
        "napravi print screen", "pogledaj sta je na ekranu", "snimak displeja",
    ],
    "matematika": [
        "koliko je 2 plus 2", "izracunaj 15 puta 4", "rijesi jednacinu",
        "koliko je 10 posto od 200", "saberi 5 i 7", "izracunaj korijen iz 16",
        "koliko je 3 na kvadrat", "podijeli 100 sa 4", "matematicki zadatak",
        "izracunaj prosjek", "koliko je 7 plus 8", "izracunaj 20 minus 5",
        "koliko je 100 podijeljeno sa 4", "izracunaj 15 odsto od 300",
        "rijesi zadatak sa brojevima", "koliko je dva puta dva",
        "izracunaj kvadratni korijen", "saberi ove brojeve", "koliko je 5 na kvadrat",
        "izracunaj zbir",
    ],
    "fajl": [
        "nadi fajl", "gdje je dokument na disku", "pretrazi fajlove", "otvori fajl",
        "kopiraj fajl", "izlistaj folder", "pokazi mi fajlove",
        "trazi pdf na racunaru", "premjesti datoteku", "koliko fajlova ima",
        "pronadji fajl na disku", "gdje se nalazi pdf", "pretrazi fajlove po imenu",
        "izlistaj sadrzaj foldera", "kopiraj datoteku", "premjesti fajl",
        "otvori dokument iz foldera", "pokazi mi listu fajlova",
        "trazi sliku na racunaru", "nadi sve fajlove",
    ],
    "dokument": [
        "napravi word dokument", "generisi pdf", "napravi excel tabelu",
        "sastavi izvjestaj", "napisi dokument", "napravi prezentaciju",
        "formiraj ugovor", "napravi ponudu", "spremi kao docx", "napravi tabelu",
        "napravi dokument u wordu", "generisi pdf fajl", "napravi excel tabelu",
        "sastavi izvjestaj", "napisi ugovor", "pripremi prezentaciju",
        "napravi ponudu u pdf", "formiraj dokument", "napravi tabelu u excelu",
        "spremi kao word",
    ],
    "novosti": [
        "najnovije vijesti", "sta ima novo u svijetu", "novosti danas",
        "daj mi vijesti", "sta se desava u svijetu", "najnovije informacije",
        "pregled dnevnih vijesti", "novosti iz sporta", "aktuelne vijesti",
        "sta pisu mediji", "koje su danasnje vijesti", "sta ima novo",
        "daj mi najnovije vijesti", "pregled vijesti", "sta se pise u medijima",
        "novosti iz svijeta", "najnovija desavanja", "informisi me o novostima",
        "dnevne vijesti", "aktuelna desavanja",
    ],
    "nastavi": [
        "nastavi", "nastavi dalje", "daj dalje", "produzi", "nastavi gdje si stao",
        "kreni dalje", "nastavi prethodni odgovor", "nastavi raditi", "idi dalje",
        "nastavi zadatak", "produzi dalje", "nastavi odakle si stao", "daj nastavak",
        "nastavi sa radom", "nastavi pricu", "produzi odgovor", "nastavi temu",
        "nastavi gdje smo stali", "dalje molim te", "nastavi dalje sa zadatkom",
    ],
    "help": [
        "pomoc", "kako da", "kako mogu", "trebam pomoc", "objasni mi", "upustvo",
        "kako se koristi", "pomozi mi", "kako da uradim", "vodi me",
        "treba mi pomoc", "kako da uradim", "kako mogu ovo", "daj mi uputstvo",
        "pomogni mi", "vodi me kroz to", "trebam savjet", "pomozi oko ovoga",
        "kako da zapocnem", "objasni mi postupak",
    ],
    "ostalo": [
        "koliko je sati", "kakvo je vrijeme", "sta je glavni grad", "reci mi vic",
        "ko si ti", "volim te", "kupi mlijeko", "pjevaj", "hocu kafu",
        "kakav je datum", "koliko je sati", "kakvo je vrijeme", "sta je glavni grad",
        "reci mi vic", "ko si ti", "volim te", "kupi mlijeko", "pjevaj pjesmu",
        "hocu kafu", "koji je datum",
    ],
}


def _log(msg: str) -> None:
    if os.environ.get("INTENT_DEBUG"):
        print("gama_intent_embed: " + msg, flush=True)


def _norm_text(text: Any) -> str:
    return " ".join(str(text or "").split())


def _http_embed(url: str, model: str, texts: List[str], timeout: float) -> List[List[float]]:
    body = json.dumps({"input": list(texts), "model": model}).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    rows = data.get("data")
    if not rows:
        raise ValueError("embedding response has no data")
    return [row["embedding"] for row in rows]


def load_intents(path: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """Return {intent: {"action": str|None, "examples": [..]}}.

    Accepts either {"intents": {name: {action, examples}}} or a flat mapping.
    Falls back to BUILTIN_EXAMPLES on any problem.
    """
    if np is None:
        raise RuntimeError("numpy is required for gama_intent_embed")
    path = path or CONFIG_PATH
    builtin = {
        name: {"action": ACTIONS.get(name), "examples": list(ex)}
        for name, ex in BUILTIN_EXAMPLES.items()
    }
    if not path or not os.path.isfile(path):
        return builtin
    try:
        import yaml  # type: ignore
    except Exception:
        _log("yaml missing, using builtin examples")
        return builtin
    try:
        with open(path, "r", encoding="utf-8") as fh:
            doc = yaml.safe_load(fh) or {}
    except Exception as exc:
        _log("intents.yaml unreadable (%s), using builtin" % exc)
        return builtin
    raw = doc.get("intents") if isinstance(doc, dict) and "intents" in doc else doc
    if not isinstance(raw, dict) or not raw:
        _log("intents file empty/invalid, using builtin")
        return builtin
    out: Dict[str, Dict[str, Any]] = {}
    for name, spec in raw.items():
        if isinstance(spec, dict):
            examples = spec.get("examples") or spec.get("primjeri") or []
            action = spec.get("action", ACTIONS.get(str(name)))
        elif isinstance(spec, list):
            examples, action = spec, ACTIONS.get(str(name))
        else:
            continue
        if not all(isinstance(e, str) for e in examples):
            continue
        examples = [str(e) for e in examples if str(e).strip()]
        if examples:
            out[str(name)] = {"action": action, "examples": examples}
    if not out:
        _log("%s looks like the regex rule registry, not an embedding config; "
             "using builtin examples" % path)
    return out or builtin


class IntentEmbedClassifier:
    def __init__(
        self,
        intents: Optional[Dict[str, Dict[str, Any]]] = None,
        model: str = DEFAULT_MODEL,
        url: Optional[str] = None,
        fallback_url: Optional[str] = None,
        sim_min: Optional[float] = None,
        margin_min: Optional[float] = None,
        scorer: Optional[str] = None,
        cache_size: int = DEFAULT_CACHE_SIZE,
        cache_ttl: float = DEFAULT_CACHE_TTL,
        timeout: float = DEFAULT_TIMEOUT,
        cache_dir: Optional[str] = None,
        config_path: Optional[str] = None,
    ) -> None:
        if np is None:
            raise RuntimeError("numpy is required for gama_intent_embed")
        self.model = model or DEFAULT_MODEL
        profile = MODEL_PROFILES.get(self.model, {})
        self.dim = int(profile.get("dim", 0))
        self.sim_min = float(
            os.environ.get("INTENT_SIM_MIN", sim_min if sim_min is not None
                           else profile.get("sim_min", 0.80))
        )
        self.margin_min = float(
            os.environ.get("INTENT_MARGIN_MIN", margin_min if margin_min is not None
                           else profile.get("margin_min", 0.03))
        )
        self.scorer = (scorer or DEFAULT_SCORER).lower()
        self.timeout = float(timeout)
        self.cache_ttl = float(cache_ttl)
        self.cache_size = max(8, int(cache_size))
        self.cache_dir = cache_dir if cache_dir is not None else CACHE_DIR
        self.intents = intents or load_intents(config_path)

        fb = fallback_url if fallback_url is not None else DEFAULT_FALLBACK_URL
        explicit = (url or os.environ.get("INTENT_EMBED_URL") or "").strip()
        urls: List[str] = []
        for cand in ([explicit] if explicit else []) + ([fb] if fb else []) + (
            [] if explicit else [DEFAULT_URL]
        ):
            if cand and cand not in urls:
                urls.append(cand)
        self._urls = urls or [DEFAULT_URL]
        self._url: Optional[str] = None

        self._lock = threading.RLock()
        self._ready = False
        self._warm_error: Optional[str] = None
        self._unavailable_until = 0.0
        self._X: Optional[Any] = None
        self._locks: List[str] = []
        self._labels: List[str] = []
        self._cache: "OrderedDict[str, Tuple[float, Any]]" = OrderedDict()
        self.stats = {"embed_calls": 0, "cache_hits": 0, "abstained": 0,
                      "classified": 0, "fail_open": 0}

    # -- embedding service -------------------------------------------------
    def _probe(self, url: str) -> Tuple[bool, float, int]:
        t0 = time.perf_counter()
        try:
            vecs = self._embed_http(url, ["ping"])
        except Exception as exc:
            _log("probe %s failed: %s" % (url, exc))
            return False, 0.0, 0
        ms = (time.perf_counter() - t0) * 1000.0
        dim = len(vecs[0]) if vecs else 0
        return dim > 0, ms, dim

    def _embed_http(self, url: str, texts: List[str]) -> List[List[float]]:
        return _http_embed(url, self.model, texts, self.timeout)

    def _pick_endpoint(self) -> Optional[str]:
        best: Optional[Tuple[float, str]] = None
        for url in self._urls:
            ok, ms, dim = self._probe(url)
            if not ok:
                continue
            if self.dim and dim != self.dim:
                _log("skip %s: dim %d != expected %d" % (url, dim, self.dim))
                continue
            if best is None or ms < best[0]:
                best = (ms, url)
        if best:
            _log("endpoint %s (%.0f ms)" % (best[1], best[0]))
            return best[1]
        return None

    def _embed(
        self,
        texts: List[str],
        batch: int = 32,
        timeout: Optional[float] = None,
    ) -> Optional[List[List[float]]]:
        if self._url is None:
            self._url = self._pick_endpoint()
            if self._url is None:
                self._unavailable_until = time.time() + 30.0
                return None
        tmo = float(timeout if timeout is not None else self.timeout)
        out: List[List[float]] = []
        try:
            for i in range(0, len(texts), max(1, int(batch))):
                chunk = texts[i:i + max(1, int(batch))]
                out.extend(_http_embed(self._url, self.model, chunk, tmo))
                self.stats["embed_calls"] += len(chunk)
            return out
        except Exception as exc:
            _log("embed failed on %s: %s" % (self._url, exc))
            self._url = None
            self._unavailable_until = time.time() + 30.0
            return None

    # -- class data --------------------------------------------------------
    def _examples(self) -> Tuple[List[str], List[str]]:
        texts: List[str] = []
        labels: List[str] = []
        for name, spec in self.intents.items():
            for ex in spec["examples"]:
                texts.append(ex)
                labels.append(name)
        return texts, labels

    def _cache_file(self, texts: List[str], labels: List[str]) -> str:
        h = hashlib.sha256()
        h.update(self.model.encode("utf-8"))
        for t, l in zip(texts, labels):
            h.update(b"\x00")
            h.update(l.encode("utf-8"))
            h.update(b"\x00")
            h.update(t.encode("utf-8"))
        return os.path.join(self.cache_dir, "intent_embed_%s.npz" % h.hexdigest()[:16])

    def _build(self) -> bool:
        texts, labels = self._examples()
        if not texts:
            self._warm_error = "no intent examples"
            return False
        path = self._cache_file(texts, labels)
        if os.path.isfile(path):
            try:
                blob = np.load(path, allow_pickle=False)
                X = blob["X"].astype("float32")
                if X.shape[1] == self.dim or not self.dim:
                    self._locks = [str(x) for x in blob["locks"].tolist()]
                    self._labels = [str(x) for x in blob["labels"].tolist()]
                    self._install(X)
                    _log("loaded cached vectors %s" % path)
                    return True
            except Exception as exc:
                _log("cache load failed: %s" % exc)
        vecs = self._embed(texts, batch=32, timeout=max(self.timeout, 20.0))
        if not vecs:
            self._warm_error = "embedding service unavailable"
            return False
        X = np.asarray(vecs, dtype="float32")
        norms = np.linalg.norm(X, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        X = X / norms
        self._locks = labels
        self._labels = sorted(set(labels))
        self._install(X)
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            np.savez_compressed(
                path,
                X=X,
                locks=np.asarray(labels, dtype=str),
                labels=np.asarray(self._labels, dtype=str),
            )
            _log("saved vectors %s" % path)
        except Exception as exc:
            _log("cache save failed: %s" % exc)
        return True

    def _install(self, X: Any) -> None:
        """Cache the example matrix, per-class centroid matrix and label indices."""
        self._X = X
        self._labels = sorted(set(self._locks))
        order = {name: i for i, name in enumerate(self._labels)}
        self._idx = np.asarray([order[name] for name in self._locks], dtype="int32")
        C = np.zeros((len(self._labels), X.shape[1]), dtype="float32")
        for row, name in zip(X, self._locks):
            C[order[name]] += row
        C /= np.maximum(np.linalg.norm(C, axis=1, keepdims=True), 1e-9)
        self._C = C

    def warmup(self) -> bool:
        with self._lock:
            if self._ready:
                return True
            if time.time() < self._unavailable_until:
                return False
            self._ready = self._build()
            return self._ready

    # -- query cache -------------------------------------------------------
    def _cache_get(self, key: str) -> Optional[Any]:
        item = self._cache.get(key)
        if not item:
            return None
        ts, vec = item
        if time.time() - ts > self.cache_ttl:
            self._cache.pop(key, None)
            return None
        self._cache.move_to_end(key)
        self.stats["cache_hits"] += 1
        return vec

    def _cache_put(self, key: str, vec: Any) -> None:
        self._cache[key] = (time.time(), vec)
        self._cache.move_to_end(key)
        while len(self._cache) > self.cache_size:
            self._cache.popitem(last=False)

    def _embed_query(self, text: str) -> Optional[Any]:
        key = _norm_text(text)
        vec = self._cache_get(key)
        if vec is not None:
            return vec
        if not self.warmup():
            return None
        rows = self._embed([key])
        if not rows:
            return None
        v = np.asarray(rows[0], dtype="float32")
        n = float(np.linalg.norm(v))
        if n == 0:
            return None
        v = v / n
        self._cache_put(key, v)
        return v

    # -- classification ----------------------------------------------------
    def _class_scores(self, q: Any) -> Tuple[Any, List[str]]:
        sims = self._X @ q
        knn = np.full((len(self._labels),), -1.0, dtype="float64")
        np.maximum.at(knn, self._idx, sims)
        if self.scorer == "centroid":
            return self._C @ q, self._labels
        if self.scorer == "hybrid":
            return 0.5 * knn + 0.5 * (self._C @ q), self._labels
        return knn, self._labels

    def classify(self, text: str) -> Optional[Dict[str, Any]]:
        clean = _norm_text(text)
        if not clean:
            return self._abstain(None, 0.0, 0.0, 0.0)
        q = self._embed_query(clean)
        if q is None:
            self.stats["fail_open"] += 1
            return None
        scores, labels = self._class_scores(q)
        order = np.argsort(scores)[::-1]
        top = int(order[0])
        second = int(order[1]) if len(order) > 1 else top
        best = labels[top]
        best_sim = float(scores[top])
        second_sim = float(scores[second])
        margin = best_sim - second_sim
        if best_sim < self.sim_min or margin < self.margin_min:
            self.stats["abstained"] += 1
            return self._abstain(
                best, best_sim, second_sim, margin,
                second_label=labels[second],
            )
        self.stats["classified"] += 1
        return {
            "intent": best,
            "sim": round(best_sim, 4),
            "second": round(second_sim, 4),
            "margin": round(margin, 4),
            "action": self.intents.get(best, {}).get("action", ACTIONS.get(best)),
            "abstained": False,
            "intent_second": labels[second],
            "scorer": self.scorer,
            "model": self.model,
        }

    def _abstain(
        self,
        candidate: Optional[str],
        sim: float,
        second: float,
        margin: float,
        second_label: Optional[str] = None,
    ) -> Dict[str, Any]:
        return {
            "intent": None,
            "sim": round(sim, 4),
            "second": round(second, 4),
            "margin": round(margin, 4),
            "action": None,
            "abstained": True,
            "candidate": candidate,
            "intent_second": second_label,
            "scorer": self.scorer,
            "model": self.model,
        }

    def reset(self) -> None:
        with self._lock:
            self._cache.clear()
            self._ready = False
            self._url = None
            self._unavailable_until = 0.0


_SINGLETON: Optional[IntentEmbedClassifier] = None
_SINGLETON_LOCK = threading.Lock()


def get_classifier() -> IntentEmbedClassifier:
    global _SINGLETON
    if _SINGLETON is None:
        with _SINGLETON_LOCK:
            if _SINGLETON is None:
                _SINGLETON = IntentEmbedClassifier()
    return _SINGLETON


def classify(text: str) -> Optional[Dict[str, Any]]:
    try:
        return get_classifier().classify(text)
    except Exception as exc:  # fail-open, never break the caller
        _log("classify failed: %s" % exc)
        return None


def main(argv: Optional[List[str]] = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="GAMA embedding intent router (no LLM)")
    ap.add_argument("text", nargs="*", help="text(s) to classify")
    ap.add_argument("--model", default=None)
    ap.add_argument("--url", default=None)
    ap.add_argument("--scorer", default=None, choices=["knn", "centroid", "hybrid"])
    ap.add_argument("--reset", action="store_true", help="ignore cached vectors")
    args = ap.parse_args(argv)
    clf = IntentEmbedClassifier(
        model=args.model or DEFAULT_MODEL,
        url=args.url,
        scorer=args.scorer,
    )
    if args.reset:
        clf.reset()
    if not clf.warmup():
        print(json.dumps({"err": "embedding service unavailable",
                          "model": clf.model}, ensure_ascii=False))
        return 2
    texts = args.text or [""]
    for text in texts:
        t0 = time.perf_counter()
        res = clf.classify(text)
        ms = (time.perf_counter() - t0) * 1000.0
        if res is None:
            print(json.dumps({"text": text, "err": "fail-open (no service)"},
                             ensure_ascii=False))
            continue
        res["ms"] = round(ms, 3)
        res["text"] = text
        print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
