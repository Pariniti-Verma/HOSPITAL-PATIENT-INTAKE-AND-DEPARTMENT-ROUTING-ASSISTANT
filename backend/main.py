"""
FastAPI Application Entry Point
Exposes API endpoints for chat triage, booking, health checks, and serves the frontend.
"""

import os
import json
import logging
from contextlib import asynccontextmanager
from typing import Dict, Any, List
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from .models import (
    ChatRequest,
    ChatResponse,
    BookSlotRequest,
    ReturningPatientChoiceRequest,
    HealthResponse,
    PatientCase
)
from .orchestrator import orchestrator
from .gemini_client import gemini_client
from .rag.retriever import rag_retriever
from .rag.ingest import build_rag_index, DOCS_DIR, INDEX_PATH
from .memory.records_store import records_store

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("hospital.main")

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing Hospital Assistant server...")
    if not os.path.exists(INDEX_PATH):
        logger.info("RAG index missing at startup. Building index from hospital documents...")
        await build_rag_index()
    else:
        await rag_retriever.ensure_index()
    logger.info("Hospital Assistant ready.")
    yield


app = FastAPI(
    title="Hospital Patient Intake and Department Routing Assistant",
    description="Multi-Agent Clinical Intake, Triage Routing, and Scheduling System",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")


@app.get("/api/health", response_model=HealthResponse)
async def health_check():
    chunks_count = len(rag_retriever.chunks)
    return HealthResponse(
        status="healthy",
        active_sessions=len(orchestrator.sessions),
        gemini_configured=gemini_client.is_configured(),
        gemini_model=gemini_client.model,
        embedding_model=gemini_client.embedding_model,
        vector_store_chunks=chunks_count,
        system_version="1.0.0 (Agentic AI)"
    )


@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    if not request.session_id or not request.message:
        raise HTTPException(status_code=400, detail="session_id and message are required.")
    response = await orchestrator.process_message(
        session_id=request.session_id,
        message=request.message.strip()
    )
    return response


@app.post("/api/book")
async def book_endpoint(request: BookSlotRequest):
    if not request.session_id or not request.slot_id:
        raise HTTPException(status_code=400, detail="session_id and slot_id are required.")
    try:
        return orchestrator.confirm_booking(
            session_id=request.session_id,
            slot_id=request.slot_id
        )
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/api/returning/choice", response_model=ChatResponse)
async def returning_choice_endpoint(request: ReturningPatientChoiceRequest):
    if request.choice not in ["reuse", "fresh"]:
        raise HTTPException(status_code=400, detail="Choice must be 'reuse' or 'fresh'.")
    response = await orchestrator.handle_returning_choice(
        session_id=request.session_id,
        choice=request.choice
    )
    return response


@app.get("/api/session/{session_id}", response_model=PatientCase)
async def get_session(session_id: str):
    case = orchestrator.get_or_create_case(session_id)
    return case


@app.post("/api/reset")
async def reset_session(payload: Dict[str, str]):
    session_id = payload.get("session_id", "default")
    case = orchestrator.reset_case(session_id)
    return {"status": "reset", "session_id": session_id, "case": case}


@app.get("/api/docs/list")
async def list_knowledge_docs():
    """List all available hospital documentation files for knowledge inspection."""
    if not os.path.exists(DOCS_DIR):
        return {"documents": []}
    files = [f for f in os.listdir(DOCS_DIR) if f.endswith(".md")]
    files.sort()
    docs = []
    for f in files:
        path = os.path.join(DOCS_DIR, f)
        with open(path, "r", encoding="utf-8") as file_obj:
            content = file_obj.read()
        docs.append({
            "filename": f,
            "title": content.split("\n")[0].replace("#", "").strip(),
            "preview": content[:250] + "...",
            "full_content": content
        })
    return {"documents": docs}


@app.post("/api/config/api_key")
async def set_api_key_runtime(payload: Dict[str, str]):
    """Allow updating API key at runtime through settings modal."""
    key = payload.get("api_key", "").strip()
    model = payload.get("model", "").strip()
    if key:
        gemini_client.set_api_key(key)
    if model:
        gemini_client.model = model
    return {
        "status": "updated",
        "gemini_configured": gemini_client.is_configured(),
        "model": gemini_client.model
    }


@app.get("/api/records")
async def list_patient_records():
    """Retrieve returning patient records and booked appointments from SQLite."""
    with records_store._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM patients ORDER BY updated_at DESC")
        patients = [dict(row) for row in cursor.fetchall()]
        cursor.execute("SELECT * FROM appointments ORDER BY booked_at DESC")
        appointments = [dict(row) for row in cursor.fetchall()]
    return {
        "patients": patients,
        "appointments": appointments
    }


# Mount frontend static files
if os.path.exists(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
async def serve_index():
    index_file = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return {"message": "Hospital Assistant API is running. Frontend index.html not found."}
