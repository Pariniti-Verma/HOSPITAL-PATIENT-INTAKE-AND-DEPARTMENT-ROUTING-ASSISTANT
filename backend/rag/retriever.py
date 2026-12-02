"""
RAG Retriever
Loads the vector index, applies metadata filtering on routed department + general docs,
and performs cosine similarity retrieval (top-k=4).
"""

import os
import json
import logging
from typing import List, Dict, Any
from ..gemini_client import gemini_client
from .ingest import INDEX_PATH, build_rag_index

logger = logging.getLogger("hospital.retriever")


def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    norm1 = sum(a * a for a in v1) ** 0.5
    norm2 = sum(b * b for b in v2) ** 0.5
    if norm1 == 0.0 or norm2 == 0.0:
        return 0.0
    return dot / (norm1 * norm2)


class RAGRetriever:
    def __init__(self, index_path: str = INDEX_PATH):
        self.index_path = index_path
        self.chunks: List[Dict[str, Any]] = []
        self._load_index()

    def _load_index(self):
        if os.path.exists(self.index_path):
            try:
                with open(self.index_path, "r", encoding="utf-8") as f:
                    self.chunks = json.load(f)
                logger.info(f"Loaded {len(self.chunks)} RAG chunks from index.")
            except Exception as e:
                logger.error(f"Failed to load RAG index: {e}")
                self.chunks = []
        else:
            logger.info("RAG index not found. Will trigger initial ingestion on first query.")

    async def ensure_index(self):
        if not self.chunks or not os.path.exists(self.index_path):
            await build_rag_index()
            self._load_index()

    async def retrieve(self, query: str, department: str, top_k: int = 4) -> List[Dict[str, Any]]:
        """
        Retrieve top-k chunks with metadata filter:
        department IN [routed_department, 'General']
        """
        await self.ensure_index()
        if not self.chunks:
            return []

        # Filter by department
        allowed_depts = {department.lower(), "general", "general medicine"}
        filtered = [
            c for c in self.chunks 
            if c.get("department", "").lower() in allowed_depts
        ]
        
        # If no department-filtered chunks found, fall back to all chunks
        if not filtered:
            filtered = self.chunks

        query_embedding = await gemini_client.embed_text(query)

        scored = []
        for chunk in filtered:
            emb = chunk.get("embedding", [])
            score = cosine_similarity(query_embedding, emb)
            
            # Boost section titles that explicitly match keywords
            q_lower = query.lower()
            if "intake" in q_lower and "intake" in chunk.get("section", "").lower():
                score += 0.15
            if "bring" in q_lower and "bring" in chunk.get("section", "").lower():
                score += 0.15
            if department.lower() in chunk.get("department", "").lower():
                score += 0.1

            scored.append((score, chunk))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item[1] for item in scored[:top_k]]


rag_retriever = RAGRetriever()
