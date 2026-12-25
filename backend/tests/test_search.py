"""Hybrid search returns a page label."""

from app.modules.retrieval.search import hybrid_search


def test_search_returns_page():
    chunks = [
        {"id": "c1", "source": "gates.md", "page": 2, "text": "voltage divider values must match the manual"},
        {"id": "c2", "source": "other.md", "page": 1, "text": "unrelated cooking notes about soup"},
    ]
    found = hybrid_search("voltage divider manual", chunks, top_k=2)
    assert found
    assert found[0].page_or_region == "p.2"
    assert found[0].kind == "knowledge"
