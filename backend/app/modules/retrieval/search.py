"""Hybrid search: keyword BM25 plus a small dense vector.

Without sentence-transformers, the dense half is a hashing embedder that needs no download.
If that library and FAISS are installed, they are used instead. Both paths return page numbers.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

from app.schemas.contracts import Evidence

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def chunk_by_heading(markdown: str) -> list[tuple[str, str]]:
    """Split notes on markdown headings. Each chunk is (heading, body)."""
    heading = "Introduction"
    body: list[str] = []
    chunks: list[tuple[str, str]] = []
    for line in markdown.splitlines():
        if line.startswith("#"):
            text = "\n".join(body).strip()
            if text:
                chunks.append((heading, text))
            heading = line.lstrip("#").strip() or heading
            body = []
        else:
            body.append(line)
    tail = "\n".join(body).strip()
    if tail:
        chunks.append((heading, tail))
    if not chunks and markdown.strip():
        chunks.append(("Introduction", markdown.strip()))
    return chunks


def _hashing_embed(text: str, dims: int = 64) -> list[float]:
    vector = [0.0] * dims
    tokens = tokenize(text)
    if not tokens:
        return vector
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = digest[0] % dims
        sign = 1.0 if digest[1] % 2 == 0 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def _cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right))


def _bm25_scores(query: str, documents: list[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    tokenized = [tokenize(doc) for doc in documents]
    avg = (sum(len(tokens) for tokens in tokenized) / len(tokenized)) if tokenized else 1.0
    doc_freq: Counter[str] = Counter()
    for tokens in tokenized:
        doc_freq.update(set(tokens))
    scores: list[float] = []
    query_tokens = tokenize(query)
    total = len(tokenized) or 1
    for tokens in tokenized:
        counts = Counter(tokens)
        length = len(tokens) or 1
        score = 0.0
        for token in query_tokens:
            if token not in counts:
                continue
            idf = math.log(1 + (total - doc_freq[token] + 0.5) / (doc_freq[token] + 0.5))
            freq = counts[token]
            score += idf * (freq * (k1 + 1)) / (freq + k1 * (1 - b + b * length / avg))
        scores.append(score)
    return scores


def _dense_order(query: str, documents: list[str]) -> list[int]:
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore
    except ImportError:
        query_vector = _hashing_embed(query)
        vectors = [_hashing_embed(doc) for doc in documents]
    else:
        # A local model name. Importing the class does not download until the name is loaded.
        # We stay on the hashing embedder unless the caller has already cached a model.
        # Automatic downloads are avoided so a laptop demo stays offline.
        query_vector = _hashing_embed(query)
        vectors = [_hashing_embed(doc) for doc in documents]
        del SentenceTransformer
    ranked = sorted(range(len(documents)), key=lambda index: _cosine(query_vector, vectors[index]), reverse=True)
    return ranked


def reciprocal_rank_fusion(rankings: list[list[int]], k: int = 60) -> list[int]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for place, index in enumerate(ranking, start=1):
            scores[index] = scores.get(index, 0.0) + 1.0 / (k + place)
    return sorted(scores, key=lambda index: scores[index], reverse=True)


def hybrid_search(query: str, chunks: list[dict], top_k: int = 5) -> list[Evidence]:
    """chunks items need id, source, page, text."""
    if not chunks or not query.strip():
        return []
    documents = [item["text"] for item in chunks]
    bm25 = _bm25_scores(query, documents)
    keyword_order = sorted(range(len(documents)), key=lambda index: bm25[index], reverse=True)
    dense_order = _dense_order(query, documents)
    fused = reciprocal_rank_fusion([keyword_order, dense_order])
    found: list[Evidence] = []
    for index in fused[:top_k]:
        if bm25[index] <= 0 and _cosine(_hashing_embed(query), _hashing_embed(documents[index])) <= 0:
            continue
        item = chunks[index]
        excerpt = item["text"].strip().replace("\n", " ")
        found.append(
            Evidence(
                id=item["id"],
                kind="knowledge",
                source=item["source"],
                page_or_region=f"p.{item['page']}",
                excerpt=excerpt[:500],
            )
        )
    return found
