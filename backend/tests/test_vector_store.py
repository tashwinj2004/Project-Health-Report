"""
Tests for backend/utils/vector_store.py
Ingest 3 docs, save, reload, query — assert doc #2 is in top-1.
"""

import asyncio
import os
import tempfile

import pytest

from backend.config import Settings
from backend.utils.vector_store import Document, VectorStoreManager


@pytest.fixture(scope="module")
def tmp_index(tmp_path_factory):
    """Temporary FAISS index path."""
    tmp = tmp_path_factory.mktemp("faiss")
    return str(tmp / "test_index")


@pytest.fixture(scope="module")
def cfg(tmp_index):
    """Settings with overridden faiss_index_path."""
    s = Settings()
    s.faiss_index_path = tmp_index
    return s


DOCS = [
    Document(
        page_content="The project timeline is on schedule with no blockers.",
        metadata={"project_id": "p1", "chunk_type": "snapshot"},
    ),
    Document(
        page_content="Critical blocker: database migration delayed by vendor dependency.",
        metadata={"project_id": "p1", "chunk_type": "blocker"},
    ),
    Document(
        page_content="Weekly status: team velocity improved by 15 percent.",
        metadata={"project_id": "p1", "chunk_type": "comment"},
    ),
]


class TestVectorStoreManager:
    def test_upsert_three_docs(self, cfg):
        vsm = VectorStoreManager(config=cfg)
        asyncio.get_event_loop().run_until_complete(vsm.upsert_chunks(DOCS))
        assert vsm._index is not None
        assert vsm._index.ntotal == 3

    def test_similarity_search_returns_results(self, cfg):
        vsm = VectorStoreManager(config=cfg)
        asyncio.get_event_loop().run_until_complete(vsm.upsert_chunks(DOCS))
        results = vsm.similarity_search("database blocker vendor", k=1)
        assert len(results) == 1

    def test_top1_is_blocker_doc(self, cfg):
        vsm = VectorStoreManager(config=cfg)
        asyncio.get_event_loop().run_until_complete(vsm.upsert_chunks(DOCS))
        results = vsm.similarity_search("database blocker vendor", k=1)
        assert "blocker" in results[0].page_content.lower()

    def test_save_creates_files(self, cfg, tmp_index):
        vsm = VectorStoreManager(config=cfg)
        asyncio.get_event_loop().run_until_complete(vsm.upsert_chunks(DOCS))
        vsm.save()
        assert os.path.exists(tmp_index + ".faiss")
        assert os.path.exists(tmp_index + ".pkl")

    def test_load_restores_index(self, cfg, tmp_index):
        # Save first
        vsm1 = VectorStoreManager(config=cfg)
        asyncio.get_event_loop().run_until_complete(vsm1.upsert_chunks(DOCS))
        vsm1.save()

        # Load into fresh instance
        vsm2 = VectorStoreManager(config=cfg)
        vsm2.load()
        assert vsm2._index is not None
        assert vsm2._index.ntotal == 3

    def test_query_after_reload(self, cfg, tmp_index):
        vsm1 = VectorStoreManager(config=cfg)
        asyncio.get_event_loop().run_until_complete(vsm1.upsert_chunks(DOCS))
        vsm1.save()

        vsm2 = VectorStoreManager(config=cfg)
        vsm2.load()
        results = vsm2.similarity_search("database blocker vendor", k=1)
        assert len(results) >= 1
        assert "blocker" in results[0].page_content.lower()

    def test_load_missing_index_does_not_raise(self, tmp_path):
        cfg2 = Settings()
        cfg2.faiss_index_path = str(tmp_path / "nonexistent_index")
        vsm = VectorStoreManager(config=cfg2)
        vsm.load()  # must not raise
        assert vsm._index is None

    def test_empty_upsert_is_safe(self, cfg):
        vsm = VectorStoreManager(config=cfg)
        asyncio.get_event_loop().run_until_complete(vsm.upsert_chunks([]))
        # No crash, index may still be None
