import asyncio
import logging
from typing import List
from .vector_store import vector_store
from .graph import retrieve_graph_context

logger = logging.getLogger(__name__)


async def _vector_search(query: str, collection_name: str) -> List[str]:
    """Run ChromaDB vector search in a thread pool executor (sync client)."""
    loop = asyncio.get_running_loop()
    try:
        def _do_search():
            res = vector_store.search(collection_name=collection_name, query_texts=[query], n_results=5)
            if (not res or not res.get("documents") or not res["documents"][0]) and collection_name != "general_docs":
                res = vector_store.search(collection_name="general_docs", query_texts=[query], n_results=5)
            return res

        vector_results = await loop.run_in_executor(None, _do_search)
        if vector_results and "documents" in vector_results and vector_results["documents"][0]:
            docs = vector_results["documents"][0]
            metas = (vector_results.get("metadatas") or [[]])[0]
            blocks = ["--- SEMANTIC CONTEXT (Vector DB) ---"]
            for idx, doc in enumerate(docs):
                meta = metas[idx] if idx < len(metas) and isinstance(metas[idx], dict) else {}
                title = meta.get("title") or meta.get("doc_id") or "AEGIS Dossier"
                tier = meta.get("tier", 1)
                blocks.append(f"- [Source: {title} | Tier {tier}] {doc}")
            return blocks
    except Exception as e:
        logger.error(f"Vector search failed: {e}")
    return []


async def _graph_search(query: str, hops: int = 2) -> List[str]:
    """Run Knowledge Graph search (Neo4j / SQLite Graph Store) in a thread pool executor."""
    loop = asyncio.get_running_loop()
    try:
        graph_results = await loop.run_in_executor(
            None,
            lambda: retrieve_graph_context(query, hops=hops),
        )
        if graph_results:
            blocks = ["\n--- RELATIONAL CONTEXT (Knowledge Graph) ---"]
            blocks.extend(f"- {res}" for res in graph_results)
            return blocks
    except Exception as e:
        logger.error(f"Graph search failed: {e}")
    return []


async def get_fused_context(query: str, collection_name: str = "general_docs", hops: int = 2) -> str:
    """
    Hybrid Retrieval: runs ChromaDB and Knowledge Graph searches concurrently via asyncio.gather.
    """
    vector_blocks, graph_blocks = await asyncio.gather(
        _vector_search(query, collection_name),
        _graph_search(query, hops=hops),
    )

    fused_blocks = vector_blocks + graph_blocks

    if not fused_blocks:
        return "No matching records in internal vector/graph corpus."

    return "\n".join(fused_blocks)
