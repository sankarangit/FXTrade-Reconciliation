from src.rag import RagService


def test_rag_returns_stable_real_chunk_ids():
    service = RagService()
    assert service.build() >= 10
    chunks = service.retrieve("approved SSI mismatch settlement hold", "SSI_MISMATCH", top_k=3)
    assert chunks
    assert all(chunk.chunk_id.startswith("RAG-") for chunk in chunks)
    assert any("SSI" in chunk.text.upper() for chunk in chunks)
