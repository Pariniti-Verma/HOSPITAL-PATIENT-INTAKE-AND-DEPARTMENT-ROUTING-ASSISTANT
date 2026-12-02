"""
Patient Case Data Model & API Schemas
Course: Agentic AI - Hospital Patient Intake & Department Routing Assistant
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class PatientCase(BaseModel):
    session_id: str
    name: Optional[str] = None
    age: Optional[int] = None
    sex: Optional[str] = None
    phone: Optional[str] = None
    duration: Optional[str] = None
    concern: Optional[str] = None
    
    intake_complete: bool = False
    missing_fields: List[str] = Field(default_factory=lambda: ["name", "age", "sex", "phone", "duration", "concern"])
    
    safety_status: str = "safe"  # safe | urgent
    safety_flag_reason: Optional[str] = None
    urgent_advisory: Optional[str] = None
    
    is_returning_patient: bool = False
    previous_department: Optional[str] = None
    previous_visit_date: Optional[str] = None
    returning_choice: Optional[str] = None  # None | "pending" | "reuse" | "fresh"
    
    routed_department: Optional[str] = None
    triage_rationale: Optional[str] = None
    
    intake_instructions: List[str] = Field(default_factory=list)
    what_to_bring: List[str] = Field(default_factory=list)
    sources: List[str] = Field(default_factory=list)
    
    offered_slot: Optional[Dict[str, Any]] = None
    booked_slot: Optional[Dict[str, Any]] = None
    
    status: str = "intake"  # intake | returning_check | routed | booked | urgent
    disclaimer: str = "Routing aid only, not a diagnosis. Consult a medical professional."
    
    conversation_turns: List[Dict[str, str]] = Field(default_factory=list)
    audit_logs: List[Dict[str, Any]] = Field(default_factory=list)


class ChatRequest(BaseModel):
    session_id: str
    message: str


class ChatResponse(BaseModel):
    session_id: str
    status: str  # "intake" | "returning_check" | "routed" | "urgent" | "booked"
    message: str
    patient_case: PatientCase
    offered_slot: Optional[Dict[str, Any]] = None
    booked_slot: Optional[Dict[str, Any]] = None
    intake_instructions: Optional[List[str]] = None
    what_to_bring: Optional[List[str]] = None
    sources: Optional[List[str]] = None
    department: Optional[str] = None
    disclaimer: str = "Routing aid only, not a diagnosis. Consult a medical professional."
    urgent_advisory: Optional[str] = None
    is_returning_patient: bool = False
    previous_department: Optional[str] = None


class BookSlotRequest(BaseModel):
    session_id: str
    slot_id: str


class ReturningPatientChoiceRequest(BaseModel):
    session_id: str
    choice: str  # "reuse" or "fresh"


class HealthResponse(BaseModel):
    status: str
    active_sessions: int
    gemini_configured: bool
    gemini_model: str
    embedding_model: str
    vector_store_chunks: int
    system_version: str = "1.0.0 (Agentic AI)"
