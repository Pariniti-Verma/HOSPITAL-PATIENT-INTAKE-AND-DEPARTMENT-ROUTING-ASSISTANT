"""
RAG Ingestion Script
Splits hospital markdown documents by headings into chunks, attaches
metadata {department, section, source, title}, embeds chunks and persists the index.
Can be run via: python -m backend.rag.ingest
"""

import os
import re
import json
import asyncio
from typing import List, Dict, Any
from ..gemini_client import gemini_client

DOCS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "hospital_docs")
INDEX_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "rag_index.json")

# Map filenames to Department keys
FILENAME_TO_DEPT = {
    "general_registration.md": "General",
    "general_medicine.md": "General Medicine",
    "cardiology.md": "Cardiology",
    "orthopaedics.md": "Orthopaedics",
    "neurology.md": "Neurology",
    "gastroenterology.md": "Gastroenterology",
    "dermatology.md": "Dermatology",
    "pulmonology.md": "Pulmonology",
    "ophthalmology.md": "Ophthalmology",
    "ent.md": "ENT"
}


def slugify(text: str) -> str:
    s = re.sub(r"[^\w\s-]", "", text).strip().lower()
    return re.sub(r"[-\s]+", "-", s)


def parse_markdown_file(file_path: str) -> List[Dict[str, Any]]:
    """Split markdown file by heading sections and assign metadata."""
    filename = os.path.basename(file_path)
    department = FILENAME_TO_DEPT.get(filename, "General")
    
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Split by level 1 or 2 headings: # or ##
    sections = re.split(r"\n(?=#{1,3}\s+)", content)
    chunks = []
    doc_title = filename

    for sec in sections:
        sec = sec.strip()
        if not sec:
            continue
        lines = sec.split("\n")
        header_line = lines[0]
        body = "\n".join(lines[1:]).strip() if len(lines) > 1 else ""

        m = re.match(r"^(#{1,3})\s+(.*)$", header_line)
        if m:
            level = len(m.group(1))
            heading_text = m.group(2).strip()
            if level == 1:
                doc_title = heading_text
                # Still include introductory body if present
                if body:
                    section_slug = slugify(heading_text)
                    source_ref = f"{filename}#{section_slug}"
                    chunks.append({
                        "department": department,
                        "section": heading_text,
                        "source": source_ref,
                        "filename": filename,
                        "title": doc_title,
                        "content": body
                    })
            else:
                section_slug = slugify(heading_text)
                source_ref = f"{filename}#{section_slug}"
                full_text = f"{heading_text}\n{body}" if body else heading_text
                chunks.append({
                    "department": department,
                    "section": heading_text,
                    "source": source_ref,
                    "filename": filename,
                    "title": doc_title,
                    "content": full_text
                })
        else:
            chunks.append({
                "department": department,
                "section": "General",
                "source": f"{filename}#overview",
                "filename": filename,
                "title": doc_title,
                "content": sec
            })

    return chunks


async def build_rag_index():
    print(f"[*] Ingesting hospital knowledge base from: {DOCS_DIR}")
    if not os.path.exists(DOCS_DIR):
        print(f"[!] Directory not found: {DOCS_DIR}")
        return

    all_chunks = []
    files = [f for f in os.listdir(DOCS_DIR) if f.endswith(".md")]
    files.sort()

    for fname in files:
        fpath = os.path.join(DOCS_DIR, fname)
        file_chunks = parse_markdown_file(fpath)
        all_chunks.extend(file_chunks)

    print(f"[*] Parsed {len(all_chunks)} chunks across {len(files)} files.")
    print(f"[*] Generating embeddings for all chunks...")

    indexed_chunks = []
    for idx, chunk in enumerate(all_chunks):
        text_to_embed = f"{chunk['department']} - {chunk['section']}: {chunk['content']}"
        embedding = await gemini_client.embed_text(text_to_embed)
        chunk["chunk_id"] = f"chunk_{idx:03d}"
        chunk["embedding"] = embedding
        indexed_chunks.append(chunk)

    os.makedirs(os.path.dirname(INDEX_PATH), exist_ok=True)
    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(indexed_chunks, f, indent=2)

    print(f"[+] Successfully built and saved RAG index with {len(indexed_chunks)} chunks to {INDEX_PATH}")


if __name__ == "__main__":
    asyncio.run(build_rag_index())
