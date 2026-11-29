from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from rank_bm25 import BM25Okapi

load_dotenv(override=True)

POLICIES_PATH = Path(__file__).resolve().parent.parent / "data" / "policies.json"
EMBEDDING_MODEL = "gemini-embedding-001"


def _tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer for BM25 keyword matching."""
    return re.findall(r"[a-z0-9_.]+", text.lower())


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two dense vectors."""
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class PolicyHybridRetriever:
    """In-memory Hybrid RAG combining BM25 (sparse) + Gemini Embeddings (dense) via RRF."""

    def __init__(self, policies_path: Path = POLICIES_PATH) -> None:
        with open(policies_path, "r", encoding="utf-8") as f:
            self.policies: list[dict[str, Any]] = json.load(f)

        self._corpus_texts = [
            f"{p['policy_code']} {p['title']} {p['content']}" for p in self.policies
        ]

        # 1. Build Sparse BM25 Index
        tokenized_corpus = [_tokenize(doc) for doc in self._corpus_texts]
        self._bm25 = BM25Okapi(tokenized_corpus)

        # 2. Build Dense Vector Index lazily on first search
        self._embeddings: list[list[float]] | None = None

    def _get_client(self) -> genai.Client:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set in environment.")
        return genai.Client(api_key=api_key)

    def _ensure_embeddings(self) -> list[list[float]]:
        if self._embeddings is None:
            client = self._get_client()
            resp = client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=self._corpus_texts,
            )
            self._embeddings = [e.values for e in resp.embeddings]
        return self._embeddings

    def search(self, query: str, top_k: int = 2, rrf_k: int = 60) -> list[dict[str, Any]]:
        """Retrieve top_k policies using Reciprocal Rank Fusion (BM25 + Dense)."""
        # Sparse ranking (BM25)
        bm25_scores = self._bm25.get_scores(_tokenize(query))
        bm25_ranked = sorted(
            range(len(self.policies)), key=lambda i: bm25_scores[i], reverse=True
        )

        # Dense ranking (Cosine similarity)
        doc_embeddings = self._ensure_embeddings()
        client = self._get_client()
        query_vec = client.models.embed_content(
            model=EMBEDDING_MODEL, contents=query
        ).embeddings[0].values

        dense_scores = [
            _cosine_similarity(query_vec, doc_vec) for doc_vec in doc_embeddings
        ]
        dense_ranked = sorted(
            range(len(self.policies)), key=lambda i: dense_scores[i], reverse=True
        )

        # Reciprocal Rank Fusion: score(d) = 1 / (k + rank_bm25) + 1 / (k + rank_dense)
        rrf_scores: dict[int, float] = {i: 0.0 for i in range(len(self.policies))}
        for rank, doc_idx in enumerate(bm25_ranked, start=1):
            rrf_scores[doc_idx] += 1.0 / (rrf_k + rank)
        for rank, doc_idx in enumerate(dense_ranked, start=1):
            rrf_scores[doc_idx] += 1.0 / (rrf_k + rank)

        top_indices = sorted(
            rrf_scores.keys(), key=lambda i: rrf_scores[i], reverse=True
        )[:top_k]

        return [
            {
                "policy_code": self.policies[i]["policy_code"],
                "title": self.policies[i]["title"],
                "content": self.policies[i]["content"],
                "rrf_score": round(rrf_scores[i], 4),
            }
            for i in top_indices
        ]


if __name__ == "__main__":
    retriever = PolicyHybridRetriever()
    results = retriever.search("charged twice at coffee shop 8 seconds apart", top_k=2)
    print(json.dumps(results, indent=2))