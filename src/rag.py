"""Local FAISS RAG service with deterministic no-key embeddings."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np

from config import get_settings
from src.models import EvidenceChunk

try:
    import faiss
except ImportError:  # pragma: no cover - exercised only in minimal environments
    faiss = None


class RagService:
    def __init__(self, docs_path: Path | None = None, dimension: int = 384):
        settings = get_settings()
        self.docs_path = docs_path or settings.rag_docs_path
        self.dimension = dimension
        self.chunks: list[EvidenceChunk] = []
        self.vectors: np.ndarray | None = None
        self.index = None

    def build(self) -> int:
        self.chunks = self._load_chunks()
        self.vectors = (
            np.vstack([self._embed(chunk.text) for chunk in self.chunks]).astype("float32")
            if self.chunks
            else np.empty((0, self.dimension), dtype="float32")
        )
        if faiss is not None and len(self.vectors):
            self.index = faiss.IndexFlatIP(self.dimension)
            self.index.add(self.vectors)
        self._persist_metadata()
        return len(self.chunks)

    def retrieve(self, query: str, exception_type: str | None = None, top_k: int | None = None) -> list[EvidenceChunk]:
        if not self.chunks:
            self.build()
        top_k = min(top_k or get_settings().rag_top_k, len(self.chunks))
        enriched_query = f"{exception_type or ''} {query}".strip()
        query_vector = self._embed(enriched_query).reshape(1, -1).astype("float32")
        if self.index is not None:
            scores, indices = self.index.search(query_vector, top_k * 2)
            candidates = [(int(i), float(s)) for i, s in zip(indices[0], scores[0], strict=False) if i >= 0]
        else:
            scores = (self.vectors @ query_vector.T).ravel()
            candidates = [(int(i), float(scores[i])) for i in np.argsort(scores)[::-1][: top_k * 2]]
        if exception_type:
            candidates.sort(key=lambda item: (exception_type in self.chunks[item[0]].exception_tags, item[1]), reverse=True)
        return [self.chunks[index].model_copy(update={"score": round(score, 4)}) for index, score in candidates[:top_k]]

    def _load_chunks(self) -> list[EvidenceChunk]:
        chunks: list[EvidenceChunk] = []
        for path in sorted(self.docs_path.glob("*.md")):
            document_type = "historical_case" if "historical" in path.name else "policy"
            section = "Introduction"
            buffer: list[str] = []
            sequence = 0
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("## "):
                    if buffer:
                        sequence += 1
                        chunks.append(self._chunk(path, document_type, section, sequence, "\n".join(buffer)))
                    section, buffer = line[3:].strip(), []
                elif line.startswith("# ") or not line.strip():
                    continue
                else:
                    buffer.append(line.strip())
            if buffer:
                sequence += 1
                chunks.append(self._chunk(path, document_type, section, sequence, "\n".join(buffer)))
        return chunks

    @staticmethod
    def _chunk(path: Path, document_type: str, section: str, sequence: int, text: str) -> EvidenceChunk:
        tags = sorted(
            set(re.findall(r"(?:RATE|NOTIONAL|VALUE_DATE|SSI|MISSING|DUPLICATE)_MISMATCH|MISSING_TRADE|DUPLICATE_TRADE", text.upper()))
        )
        prefix = path.stem.upper().replace("_", "-")[:16]
        return EvidenceChunk(
            chunk_id=f"RAG-{prefix}-{sequence:02d}",
            document_name=path.name,
            section=section,
            document_type=document_type,
            exception_tags=tags,
            text=text,
        )

    def _embed(self, text: str) -> np.ndarray:
        # Feature hashing provides an offline, repeatable local embedding.
        vector = np.zeros(self.dimension, dtype="float32")
        for token in re.findall(r"[a-z0-9_]+", text.lower()):
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1 if digest[4] % 2 else -1
            vector[index] += sign
        norm = np.linalg.norm(vector)
        return vector / norm if norm else vector

    def _persist_metadata(self) -> None:
        path = get_settings().faiss_path
        path.mkdir(parents=True, exist_ok=True)
        (path / "chunks.json").write_text(json.dumps([chunk.model_dump() for chunk in self.chunks], indent=2), encoding="utf-8")
        if self.index is not None:
            faiss.write_index(self.index, str(path / "index.faiss"))
