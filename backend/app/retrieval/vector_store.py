from pathlib import Path
import chromadb
from typing import List, Dict, Any, Optional

DEFAULT_CHROMA_DIR = str(Path(__file__).resolve().parents[2] / "chroma_db")


class VectorStore:
    def __init__(self, persist_directory: Optional[str] = None):
        """
        Initializes ChromaDB in persistent mode using canonical backend/chroma_db path.
        """
        self.persist_directory = persist_directory or DEFAULT_CHROMA_DIR
        self.client = chromadb.PersistentClient(
            path=self.persist_directory,
            settings=chromadb.config.Settings(anonymized_telemetry=False),
        )
        self.collections = {}

    def get_or_create_collection(self, collection_name: str):
        if collection_name not in self.collections:
            try:
                self.collections[collection_name] = self.client.get_collection(name=collection_name)
            except Exception:
                self.collections[collection_name] = self.client.get_or_create_collection(name=collection_name)
        return self.collections[collection_name]

    def add_documents(
        self,
        collection_name: str,
        documents: List[str],
        metadatas: List[Dict[str, Any]],
        ids: List[str],
        embeddings: Optional[List[List[float]]] = None,
    ):
        """Add or upsert documents into a collection idempotently."""
        collection = self.get_or_create_collection(collection_name)
        if embeddings:
            collection.upsert(documents=documents, metadatas=metadatas, ids=ids, embeddings=embeddings)
        else:
            collection.upsert(documents=documents, metadatas=metadatas, ids=ids)

    def count(self, collection_name: str = "general_docs") -> int:
        try:
            col = self.get_or_create_collection(collection_name)
            return int(col.count())
        except Exception:
            return 0

    def search(
        self,
        collection_name: str,
        query_embeddings: Optional[List[List[float]]] = None,
        query_texts: Optional[List[str]] = None,
        n_results: int = 8,
        where: Optional[Dict[str, Any]] = None,
    ) -> dict:
        """Perform a vector search returning ids, distances, metadatas, documents."""
        collection = self.get_or_create_collection(collection_name)
        total = collection.count()
        if total == 0:
            return {"ids": [[]], "distances": [[]], "metadatas": [[]], "documents": [[]]}

        query_kwargs: Dict[str, Any] = {"n_results": min(n_results, total)}
        if query_embeddings:
            query_kwargs["query_embeddings"] = query_embeddings
        elif query_texts:
            query_kwargs["query_texts"] = query_texts
        else:
            raise ValueError("Must provide either query_embeddings or query_texts")

        if where:
            query_kwargs["where"] = where

        return collection.query(**query_kwargs)


# Global instance to be used across the app
vector_store = VectorStore()
