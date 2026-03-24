from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import re

from config import get_settings
from utils.helpers import EmbeddingBackend, cosine_similarity

try:
    import chromadb
except Exception:  # pragma: no cover
    chromadb = None


@dataclass
class EvidenceHit:
    claim: str
    evidence: list[str]
    claim_type: str = "qualitative_fact"


class FactRetriever:
    def __init__(self) -> None:
        settings = get_settings()
        self.embedder = EmbeddingBackend(settings.model_name)
        self._memory_docs: dict[str, list[str]] = {}
        self._memory_vecs: dict[str, Any] = {}

        self.client = None
        self.collection = None
        if chromadb is not None:
            try:
                self.client = chromadb.PersistentClient(path=settings.chroma_path)
                self.collection = self.client.get_or_create_collection("evalos_facts")
            except Exception:
                self.client = None
                self.collection = None

    def index_context(self, context_chunks: list[str], namespace: str) -> None:
        if not context_chunks:
            return

        expanded_chunks = self._expand_context(context_chunks)
        if not expanded_chunks:
            expanded_chunks = context_chunks

        # Keep run-scoped memory to avoid cross-request evidence contamination.
        vecs = self.embedder.encode(expanded_chunks)
        self._memory_docs[namespace] = list(expanded_chunks)
        self._memory_vecs[namespace] = vecs

        if self.collection is not None:
            try:
                ids = [f"{namespace}_{i}" for i in range(len(expanded_chunks))]
                metadatas = [{"namespace": namespace}] * len(expanded_chunks)
                self.collection.upsert(ids=ids, documents=expanded_chunks, embeddings=vecs.tolist(), metadatas=metadatas)
            except Exception:
                pass

    def retrieve(self, claims: list[str], namespace: str, top_k: int = 3) -> list[EvidenceHit]:
        if not claims:
            return []

        if self.collection is not None:
            try:
                claim_vecs = self.embedder.encode(claims).tolist()
                results = self.collection.query(query_embeddings=claim_vecs, n_results=top_k, where={"namespace": namespace})
                docs = results.get("documents", [])
                return [EvidenceHit(claim=claim, evidence=docs[i] if i < len(docs) else []) for i, claim in enumerate(claims)]
            except Exception:
                pass

        docs = self._memory_docs.get(namespace, [])
        vecs = self._memory_vecs.get(namespace)
        if not docs or vecs is None:
            return [EvidenceHit(claim=c, evidence=[]) for c in claims]

        claim_vecs = self.embedder.encode(claims)
        hits: list[EvidenceHit] = []
        for idx, claim in enumerate(claims):
            sims = [cosine_similarity(claim_vecs[idx], dvec) for dvec in vecs]
            top_idx = sorted(range(len(sims)), key=lambda i: sims[i], reverse=True)[:top_k]
            hits.append(EvidenceHit(claim=claim, evidence=[docs[i] for i in top_idx]))
        return hits

    def _expand_context(self, context_chunks: list[str]) -> list[str]:
        expanded: list[str] = []
        seen: set[str] = set()
        for chunk in context_chunks:
            text = chunk.strip()
            if not text:
                continue
            candidates = [text]
            candidates.extend([p.strip() for p in text.split("\n") if p.strip()])
            candidates.extend(
                [p.strip() for p in __import__("re").split(r"(?<=[.!?])\s+", text) if len(p.strip()) >= 18]
            )
            for candidate in candidates:
                key = candidate.lower()
                if key in seen:
                    continue
                seen.add(key)
                expanded.append(candidate)
        return expanded

    def classify_evidence_type(self, evidence: str, claim: str = "") -> str:
        evidence_l = evidence.lower()
        claim_l = claim.lower()
        if any(tok in evidence_l for tok in ["http://", "https://", "www.", ".gov", ".org", ".com"]):
            return "external_source"
        if re.search(r"\b(report|study|filing|benchmark|dataset|appendix|source)\b", evidence_l):
            return "documented_reference"
        if re.search(r"\b\d+(?:\.\d+)?%|\$\d+(?:\.\d+)?|\b\d+(?:\.\d+)?\s*(million|billion|crore|months?|years?)\b", evidence_l):
            return "numeric_support"
        if claim_l and any(tok in evidence_l for tok in claim_l.split()[:4]):
            return "partial_context"
        return "adjacent_context"
