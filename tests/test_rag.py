"""
Tests for RAG Ingestion and Information Retrieval
Verifies document chunking, metadata attachment, vector retrieval, and grounded instructions.
"""

import asyncio
from backend.rag.ingest import parse_markdown_file, DOCS_DIR
from backend.rag.retriever import rag_retriever
from backend.agents.info_agent import info_agent


def test_markdown_chunking():
    ortho_file = f"{DOCS_DIR}/orthopaedics.md"
    chunks = parse_markdown_file(ortho_file)
    assert len(chunks) >= 2
    for chunk in chunks:
        assert chunk["department"] == "Orthopaedics"
        assert "source" in chunk
        assert "content" in chunk
        assert len(chunk["content"]) > 0


def test_retriever_department_filtering():
    chunks = asyncio.run(rag_retriever.retrieve(
        query="Knee joint evaluation and imaging films",
        department="Orthopaedics",
        top_k=4
    ))
    assert len(chunks) > 0
    for chunk in chunks:
        assert chunk["department"].lower() in ["orthopaedics", "general", "general medicine"]


def test_info_agent_grounded_output():
    info = asyncio.run(info_agent.get_department_info(
        department="Cardiology",
        concern="Heart palpitations and blood pressure check"
    ))
    assert "intake_instructions" in info
    assert "what_to_bring" in info
    assert "sources" in info
    assert len(info["intake_instructions"]) > 0
    assert len(info["what_to_bring"]) > 0
    assert len(info["sources"]) > 0
