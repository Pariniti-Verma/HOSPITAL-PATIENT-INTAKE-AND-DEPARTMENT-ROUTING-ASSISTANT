"""
Multi-Agent Orchestrator
Coordinates specialized agents in a fixed, auditable order:
1 Intake -> 2 Safety Gate -> 3 Records Memory -> 4 Triage Router -> 5 Information (RAG) -> 6 Appointment -> Output
Halts immediately if urgent signs are detected at any turn.
"""

import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from .models import PatientCase, ChatResponse
from .agents.intake_agent import intake_agent
from .agents.safety_gate import safety_gate_agent, DISCLAIMER_TEXT
from .agents.triage_router import triage_router_agent
from .agents.info_agent import info_agent
from .agents.appointment_agent import appointment_agent
from .memory.records_store import records_store

logger = logging.getLogger("hospital.orchestrator")


class HospitalOrchestrator:
    def __init__(self):
        # In-memory session cache: session_id -> PatientCase
        self.sessions: Dict[str, PatientCase] = {}

    def get_or_create_case(self, session_id: str) -> PatientCase:
        if session_id not in self.sessions:
            self.sessions[session_id] = PatientCase(session_id=session_id)
        return self.sessions[session_id]

    def reset_case(self, session_id: str) -> PatientCase:
        self.sessions[session_id] = PatientCase(session_id=session_id)
        return self.sessions[session_id]

    def _log_audit(self, case: PatientCase, step: str, agent: str, details: Dict[str, Any]):
        entry = {
            "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S.%f")[:-3],
            "step": step,
            "agent": agent,
            "details": details
        }
        case.audit_logs.append(entry)

    async def process_message(self, session_id: str, message: str) -> ChatResponse:
        case = self.get_or_create_case(session_id)
        case.conversation_turns.append({"sender": "patient", "text": message})

        # ==========================================
        # STEP 1: INTAKE AGENT (Extraction)
        # ==========================================
        extracted = await intake_agent.extract_fields(message, case)
        self._log_audit(
            case,
            step="1_intake",
            agent="Intake Agent",
            details={
                "extracted": extracted,
                "missing_fields": case.missing_fields,
                "intake_complete": case.intake_complete
            }
        )

        # ==========================================
        # STEP 2: SAFETY GATE (Mandatory Screening)
        # ==========================================
        is_urgent, reason, advisory = await safety_gate_agent.screen(message)
        if is_urgent:
            case.safety_status = "urgent"
            case.safety_flag_reason = reason
            case.urgent_advisory = advisory
            case.status = "urgent"
            self._log_audit(
                case,
                step="2_safety_gate",
                agent="Safety Gate Agent",
                details={
                    "verdict": "URGENT",
                    "reason": reason,
                    "pipeline_halted": True
                }
            )
            case.conversation_turns.append({"sender": "assistant", "text": advisory})
            return ChatResponse(
                session_id=session_id,
                status="urgent",
                message=advisory,
                urgent_advisory=advisory,
                patient_case=case,
                disclaimer=DISCLAIMER_TEXT
            )

        self._log_audit(
            case,
            step="2_safety_gate",
            agent="Safety Gate Agent",
            details={"verdict": "SAFE", "screened_text": message[:80]}
        )

        # ==========================================
        # STEP 3: RECORDS MEMORY (Returning Patient Check)
        # ==========================================
        if not case.is_returning_patient and case.returning_choice is None:
            existing = None
            if case.phone:
                existing = records_store.find_patient_by_phone(case.phone)
            elif case.name:
                existing = records_store.find_patient_by_name(case.name)

            if existing and existing.get("last_department"):
                case.is_returning_patient = True
                case.previous_department = existing.get("last_department")
                case.previous_visit_date = existing.get("last_visit_date")
                case.returning_choice = "pending"
                case.status = "returning_check"

                # Autofill demographic details if missing
                if not case.name and existing.get("name"):
                    case.name = existing.get("name")
                if not case.age and existing.get("age"):
                    case.age = existing.get("age")
                if not case.sex and existing.get("sex"):
                    case.sex = existing.get("sex")

                self._log_audit(
                    case,
                    step="3_records_memory",
                    agent="Records Memory",
                    details={
                        "patient_matched": True,
                        "name": case.name,
                        "previous_department": case.previous_department,
                        "last_visit": case.previous_visit_date
                    }
                )

                prompt_msg = (
                    f"Welcome back, {case.name or 'Patient'}! Our records show your last consultation "
                    f"was in the {case.previous_department} department on {case.previous_visit_date or 'a previous visit'}.\n\n"
                    f"Would you like to reuse your previous routing to **{case.previous_department}**, "
                    f"or proceed with fresh triage routing for your current concern?"
                )
                case.conversation_turns.append({"sender": "assistant", "text": prompt_msg})
                return ChatResponse(
                    session_id=session_id,
                    status="returning_check",
                    message=prompt_msg,
                    is_returning_patient=True,
                    previous_department=case.previous_department,
                    patient_case=case,
                    disclaimer=DISCLAIMER_TEXT
                )

        self._log_audit(
            case,
            step="3_records_memory",
            agent="Records Memory",
            details={"returning_patient": case.is_returning_patient, "status": "Checked"}
        )

        # If intake fields are still missing, ask for missing details
        if not case.intake_complete:
            followup = await intake_agent.generate_followup_question(case)
            case.status = "intake"
            case.conversation_turns.append({"sender": "assistant", "text": followup})
            return ChatResponse(
                session_id=session_id,
                status="intake",
                message=followup,
                patient_case=case,
                disclaimer=DISCLAIMER_TEXT
            )

        # ==========================================
        # STEP 4: TRIAGE ROUTER AGENT
        # ==========================================
        if case.returning_choice == "reuse" and case.previous_department:
            department = case.previous_department
            rationale = f"Reused previous department routing ({department}) as requested by returning patient."
        else:
            department, rationale = await triage_router_agent.route_concern(
                concern=case.concern or message,
                duration=case.duration or "unspecified",
                age=case.age or 30,
                sex=case.sex or "Unknown"
            )

        case.routed_department = department
        case.triage_rationale = rationale

        self._log_audit(
            case,
            step="4_triage_router",
            agent="Triage Router Agent",
            details={
                "routed_department": department,
                "rationale": rationale,
                "diseases_named": False
            }
        )

        # Update SQLite patient records
        if case.phone:
            records_store.save_or_update_patient(
                phone=case.phone,
                name=case.name,
                age=case.age,
                sex=case.sex,
                department=department,
                concern_summary=case.concern or message
            )

        # ==========================================
        # STEP 5: INFORMATION AGENT (RAG)
        # ==========================================
        rag_info = await info_agent.get_department_info(
            department=department,
            concern=case.concern or message
        )
        case.intake_instructions = rag_info.get("intake_instructions", [])
        case.what_to_bring = rag_info.get("what_to_bring", [])
        case.sources = rag_info.get("sources", [])

        self._log_audit(
            case,
            step="5_information_rag",
            agent="Information Agent (RAG)",
            details={
                "department": department,
                "sources": case.sources,
                "instructions_count": len(case.intake_instructions),
                "items_count": len(case.what_to_bring)
            }
        )

        # ==========================================
        # STEP 6: APPOINTMENT AGENT
        # ==========================================
        offered_slot = appointment_agent.get_next_slot(department) or {}
        case.offered_slot = offered_slot or None
        case.status = "routed"

        self._log_audit(
            case,
            step="6_appointment_agent",
            agent="Appointment Agent",
            details={
                "department": department,
                "offered_slot": offered_slot
            }
        )

        response_text = (
            f"Based on your described symptoms, you have been routed to the **{department}** department.\n\n"
            f"**Department Information & Preparation:**\n"
            f"- Next available appointment: {offered_slot.get('date', 'Upcoming')} at {offered_slot.get('time', '')} with {offered_slot.get('doctor', 'Specialist')}.\n"
            f"- Clinic location: {offered_slot.get('room', 'Hospital Outpatient Clinic')}.\n\n"
            f"Please review the required preparation instructions and checklist below. "
            f"You may confirm your appointment booking at your convenience."
        )

        case.conversation_turns.append({"sender": "assistant", "text": response_text})

        return ChatResponse(
            session_id=session_id,
            status="routed",
            message=response_text,
            department=department,
            offered_slot=offered_slot,
            intake_instructions=case.intake_instructions,
            what_to_bring=case.what_to_bring,
            sources=case.sources,
            patient_case=case,
            disclaimer=DISCLAIMER_TEXT
        )

    async def handle_returning_choice(self, session_id: str, choice: str) -> ChatResponse:
        case = self.get_or_create_case(session_id)
        case.returning_choice = choice

        if choice == "reuse":
            case.conversation_turns.append({
                "sender": "patient",
                "text": f"I would like to reuse my previous routing to {case.previous_department}."
            })
            # For returning patient reusing existing clinic, populate follow-up defaults if missing
            if not case.duration:
                case.duration = "Follow-up consultation"
            if not case.concern:
                case.concern = f"Follow-up visit for ongoing care in {case.previous_department}"
            case.intake_complete = True
            case.missing_fields = []
        else:
            case.conversation_turns.append({
                "sender": "patient",
                "text": "I would like fresh triage routing for my current symptoms."
            })

        self._log_audit(
            case,
            step="3_records_memory",
            agent="Records Memory",
            details={"returning_choice_selected": choice}
        )

        # If fresh triage selected and intake is still missing fields, ask for them
        if not case.intake_complete:
            followup = await intake_agent.generate_followup_question(case)
            case.status = "intake"
            case.conversation_turns.append({"sender": "assistant", "text": followup})
            return ChatResponse(
                session_id=session_id,
                status="intake",
                message=followup,
                patient_case=case,
                disclaimer=DISCLAIMER_TEXT
            )

        # If choice is reuse, department is previous; else route
        department = case.previous_department if choice == "reuse" else None
        if not department:
            department, rationale = await triage_router_agent.route_concern(
                concern=case.concern or "Outpatient checkup",
                duration=case.duration or "unspecified",
                age=case.age or 30,
                sex=case.sex or "Unknown"
            )
        else:
            rationale = f"Reused previous department routing ({department}) per patient preference."

        case.routed_department = department
        case.triage_rationale = rationale

        rag_info = await info_agent.get_department_info(department=department, concern=case.concern or "")
        case.intake_instructions = rag_info.get("intake_instructions", [])
        case.what_to_bring = rag_info.get("what_to_bring", [])
        case.sources = rag_info.get("sources", [])

        offered_slot = appointment_agent.get_next_slot(department) or {}
        case.offered_slot = offered_slot or None
        case.status = "routed"

        response_text = (
            f"You are routed to the **{department}** department.\n\n"
            f"**Next Available Slot:** {offered_slot.get('date', 'Tomorrow')} at {offered_slot.get('time')} "
            f"with {offered_slot.get('doctor')} ({offered_slot.get('room')})."
        )
        case.conversation_turns.append({"sender": "assistant", "text": response_text})

        return ChatResponse(
            session_id=session_id,
            status="routed",
            message=response_text,
            department=department,
            offered_slot=offered_slot,
            intake_instructions=case.intake_instructions,
            what_to_bring=case.what_to_bring,
            sources=case.sources,
            patient_case=case,
            disclaimer=DISCLAIMER_TEXT
        )

    def confirm_booking(self, session_id: str, slot_id: str) -> Dict[str, Any]:
        case = self.get_or_create_case(session_id)
        booked = appointment_agent.book_slot(
            slot_id=slot_id,
            patient_name=case.name or "Patient",
            phone=case.phone or "Unknown",
            department=case.routed_department or "General Medicine"
        )
        case.booked_slot = booked
        case.status = "booked"

        self._log_audit(
            case,
            step="6_appointment_agent",
            agent="Appointment Agent",
            details={"booking_confirmed": booked}
        )

        confirm_msg = (
            f"Appointment confirmed! Reference ID: **{booked.get('booking_reference')}**.\n"
            f"Doctor: {booked.get('doctor')}\n"
            f"Time: {booked.get('date')} at {booked.get('time')}\n"
            f"Location: {booked.get('room')}"
        )
        case.conversation_turns.append({"sender": "assistant", "text": confirm_msg})

        return {
            "status": "booked",
            "booked_slot": booked,
            "patient_case": case,
            "message": confirm_msg,
            "disclaimer": DISCLAIMER_TEXT
        }


orchestrator = HospitalOrchestrator()
