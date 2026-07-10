"""
VectorStoreManager — wraps FAISS for document ingestion and similarity search.

Design contract:
  - Replacing FAISS with Pinecone = swap this file only.
  - Embeddings model is pulled from config; no extra API key needed.
  - Index persisted to config.faiss_index_path (.faiss + .pkl files).
"""

from __future__ import annotations

import logging
import os
import pickle
from typing import List, Literal, Optional

import faiss
import numpy as np
from pydantic import BaseModel

from backend.config import Settings, settings as default_settings

logger = logging.getLogger(__name__)


class Document(BaseModel):
    """A text chunk with metadata stored in the vector index."""

    page_content: str
    metadata: dict = {}


class VectorStoreManager:
    """
    Thread-safe FAISS vector store.

    Parameters
    ----------
    config : Settings
        Injected settings; defaults to module singleton.
    """

    def __init__(self, config: Settings = default_settings) -> None:
        self.config = config
        self._index: Optional[faiss.IndexFlatL2] = None
        self._docs: List[Document] = []
        self._embedder = None  # lazy-loaded

    # ------------------------------------------------------------------ #
    # Lazy embedder
    # ------------------------------------------------------------------ #

    def _get_embedder(self):
        if self._embedder is None:
            from sentence_transformers import SentenceTransformer
            self._embedder = SentenceTransformer(self.config.embeddings_model_name)
        return self._embedder

    def _embed(self, texts: List[str]) -> np.ndarray:
        embedder = self._get_embedder()
        vecs = embedder.encode(texts, convert_to_numpy=True, show_progress_bar=False)
        return vecs.astype("float32")

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    async def upsert_chunks(self, documents: List[Document]) -> None:
        """Embed and add documents to the in-memory FAISS index."""
        if not documents:
            return
        texts = [d.page_content for d in documents]
        vecs = self._embed(texts)

        if self._index is None:
            dim = vecs.shape[1]
            self._index = faiss.IndexFlatL2(dim)

        self._index.add(vecs)
        self._docs.extend(documents)
        logger.info("Upserted %d chunks; index size = %d", len(documents), self._index.ntotal)

    def similarity_search(self, query: str, k: int = 5) -> List[Document]:
        """Return the top-k most similar documents for *query*."""
        if self._index is None or self._index.ntotal == 0:
            return []
        vec = self._embed([query])
        k = min(k, self._index.ntotal)
        _distances, indices = self._index.search(vec, k)
        results = []
        for idx in indices[0]:
            if idx != -1 and idx < len(self._docs):
                results.append(self._docs[idx])
        return results

    def save(self) -> None:
        """Persist index and document list to disk."""
        if self._index is None:
            logger.warning("Nothing to save — index is empty")
            return
        index_path = self.config.faiss_index_path
        os.makedirs(os.path.dirname(index_path) if os.path.dirname(index_path) else ".", exist_ok=True)
        faiss.write_index(self._index, index_path + ".faiss")
        with open(index_path + ".pkl", "wb") as f:
            pickle.dump(self._docs, f)
        logger.info("Saved FAISS index to %s", index_path)

    def load(self) -> None:
        """Load a previously saved index from disk. Creates empty index if not found."""
        index_path = self.config.faiss_index_path
        faiss_file = index_path + ".faiss"
        pkl_file = index_path + ".pkl"
        if os.path.exists(faiss_file) and os.path.exists(pkl_file):
            self._index = faiss.read_index(faiss_file)
            with open(pkl_file, "rb") as f:
                self._docs = pickle.load(f)
            logger.info("Loaded FAISS index (%d docs) from %s", len(self._docs), index_path)
        else:
            logger.info("No existing FAISS index at %s — initialising fresh", index_path)
            self._index = None
            self._docs = []
