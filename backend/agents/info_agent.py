"""
Information Agent (RAG)
Retrieves grounded intake instructions and a what-to-bring checklist
from hospital documentation for the routed department, complete with source citations.
"""

import json
import re
import logging
from typing import Dict, Any, List, Tuple
from ..rag.retriever import rag_retriever
from ..gemini_client import gemini_client

logger = logging.getLogger("hospital.info_agent")


class InformationAgent:
    def __init__(self):
        pass

    async def get_department_info(self, department: str, concern: str) -> Dict[str, Any]:
        """
        Query the RAG index and formulate grounded instructions and what-to-bring lists.
        """
        query = f"Intake instructions and what to bring checklist for {department} outpatient consultation regarding {concern}"
        chunks = await rag_retriever.retrieve(query=query, department=department, top_k=4)

        if not chunks:
            return {
                "intake_instructions": [
                    "Please arrive 20 minutes before your scheduled appointment time.",
                    "Report directly to the Main Atrium Central Registration Desk for assistance."
                ],
                "what_to_bring": [
                    "Government-issued photo identification",
                    "Health insurance card or payment method",
                    "List of current medications"
                ],
                "sources": ["general_registration.md#overview"]
            }

        # Format context from retrieved chunks
        context_parts = []
        sources = []
        for c in chunks:
            src = c.get("source", "hospital_docs")
            if src not in sources:
                sources.append(src)
            context_parts.append(
                f"[Source: {src}] ({c.get('department')} - {c.get('section')}):\n{c.get('content')}"
            )

        context_str = "\n\n".join(context_parts)

        prompt = (
            f"You are the Information Agent at Apex Care Hospital. "
            f"The patient has been routed to the '{department}' department.\n\n"
            f"Use ONLY the retrieved hospital documentation below to extract:\n"
            f"1. A list of specific 'intake_instructions' for arriving, check-in, preparation, fasting, or clothing.\n"
            f"2. A bulleted 'what_to_bring' checklist (e.g., ID, insurance, past imaging, medication list).\n\n"
            f"RETRIEVED HOSPITAL KNOWLEDGE:\n"
            f"{context_str}\n\n"
            "STRICT RULES:\n"
            "- Ground every point strictly in the provided text.\n"
            "- DO NOT hallucinate policies not mentioned.\n"
            "- NEVER diagnose or mention any disease names.\n\n"
            "Return valid JSON ONLY in this exact format:\n"
            "{\n"
            '  "intake_instructions": ["Instruction 1", "Instruction 2", ...],\n'
            '  "what_to_bring": ["Item 1", "Item 2", ...]\n'
            "}"
        )

        try:
            raw = await gemini_client.generate_content(
                prompt=prompt,
                json_mode=True,
                temperature=0.0
            )
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
                cleaned = re.sub(r"\n?```$", "", cleaned)
            data = json.loads(cleaned)
            instructions = data.get("intake_instructions", [])
            what_to_bring = data.get("what_to_bring", [])
        except Exception as e:
            logger.warning(f"Info Agent Gemini formatting failed ({e}); parsing directly from chunks.")
            instructions, what_to_bring = self._heuristic_extract_from_chunks(chunks)

        if not instructions:
            instructions = [f"Check in at the {department} clinic desk 15 minutes before your visit."]
        if not what_to_bring:
            what_to_bring = ["Photo ID", "Insurance card", "List of current medications"]

        return {
            "intake_instructions": instructions,
            "what_to_bring": what_to_bring,
            "sources": sources
        }

    def _heuristic_extract_from_chunks(self, chunks: List[Dict[str, Any]]) -> Tuple[List[str], List[str]]:
        instructions = []
        what_to_bring = []

        for chunk in chunks:
            content = chunk.get("content", "")
            lines = content.split("\n")
            for line in lines:
                line_str = line.strip()
                if line_str.startswith("-") or line_str.startswith("*"):
                    item = line_str.lstrip("-* ").strip()
                    if item and item not in what_to_bring:
                        what_to_bring.append(item)
                elif len(line_str) > 20 and not line_str.startswith("#"):
                    if any(w in line_str.lower() for w in ["check in", "report to", "arrive", "wear", "fasting", "do not"]):
                        if line_str not in instructions:
                            instructions.append(line_str)

        return instructions[:5], what_to_bring[:6]


info_agent = InformationAgent()
