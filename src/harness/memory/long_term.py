"""Long-term semantic memory using ChromaDB for knowledge retrieval (RAG-style)."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Optional

import chromadb
from chromadb.config import Settings

from harness.core.config import HarnessConfig

logger = logging.getLogger(__name__)


class LongTermMemory:
    """Semantic memory backed by ChromaDB for persistent knowledge storage and retrieval.

    Stores agent experiences, facts, and domain knowledge as vector embeddings
    for efficient similarity search / RAG.
    """

    def __init__(
        self,
        config: HarnessConfig,
        collection_name: str = "harness_memory",
    ) -> None:
        self.config = config
        self.collection_name = collection_name
        self._client: chromadb.ClientAPI | None = None
        self._collection: chromadb.Collection | None = None

    def initialize(self) -> None:
        """Initialize ChromaDB client and collection."""
        persist_dir = str(self.config.chroma_persist_dir)
        self.config.chroma_persist_dir.mkdir(parents=True, exist_ok=True)

        self._client = chromadb.PersistentClient(
            path=persist_dir,
            settings=Settings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "Long-term memory initialized. Collection '%s' has %d documents.",
            self.collection_name,
            self._collection.count(),
        )

    @property
    def collection(self) -> chromadb.Collection:
        if self._collection is None:
            raise RuntimeError("LongTermMemory not initialized. Call initialize() first.")
        return self._collection

    def store(
        self,
        text: str,
        metadata: Optional[dict[str, Any]] = None,
        doc_id: Optional[str] = None,
    ) -> str:
        """Store a text document with optional metadata. Returns the document ID."""
        doc_id = doc_id or str(uuid.uuid4())
        meta = metadata if metadata else {"_source": "harness"}
        self.collection.upsert(
            documents=[text],
            metadatas=[meta],
            ids=[doc_id],
        )
        logger.debug("Stored document '%s' (%d chars)", doc_id, len(text))
        return doc_id

    def query(
        self,
        query_text: str,
        n_results: int = 5,
        where: Optional[dict[str, Any]] = None,
    ) -> list[dict[str, Any]]:
        """Search for semantically similar documents.

        Returns a list of dicts with keys: id, document, metadata, distance.
        """
        kwargs: dict[str, Any] = {
            "query_texts": [query_text],
            "n_results": min(n_results, self.collection.count() or 1),
        }
        if where:
            kwargs["where"] = where

        results = self.collection.query(**kwargs)

        documents = []
        for i in range(len(results["ids"][0])):
            documents.append(
                {
                    "id": results["ids"][0][i],
                    "document": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": results["distances"][0][i] if results["distances"] else None,
                }
            )
        return documents

    def delete(self, doc_id: str) -> None:
        """Delete a document by ID."""
        self.collection.delete(ids=[doc_id])
        logger.debug("Deleted document '%s'", doc_id)

    def count(self) -> int:
        """Return the number of documents in the collection."""
        return self.collection.count()

    def clear(self) -> None:
        """Clear all documents from the collection."""
        if self._client and self._collection:
            self._client.delete_collection(self.collection_name)
            self._collection = self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            logger.info("Cleared all documents from '%s'", self.collection_name)
