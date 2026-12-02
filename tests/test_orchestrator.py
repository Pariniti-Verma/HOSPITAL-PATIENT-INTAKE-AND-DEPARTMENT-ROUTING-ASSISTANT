"""
Tests for Multi-Agent Orchestrator
Verifies end-to-end pipeline coordination, state transitions, audit logging,
and emergency halt behavior.
"""

import asyncio
from backend.orchestrator import orchestrator


def test_complete_orchestration_flow():
    import uuid
    session_id = f"orch_test_routine_{uuid.uuid4().hex[:6]}"
    orchestrator.reset_case(session_id)
    unique_phone = f"93{uuid.uuid4().int % 100000000:08d}"

    msg = f"Hello, my name is Marcus Brody, 47M, phone {unique_phone}. I have had right shoulder pain and mobility restriction for 4 weeks."
    response = asyncio.run(orchestrator.process_message(session_id, msg))

    assert response.status == "routed"
    assert response.department == "Orthopaedics"
    assert response.offered_slot is not None
    assert len(response.intake_instructions) > 0
    assert len(response.what_to_bring) > 0
    assert len(response.sources) > 0
    assert len(response.patient_case.audit_logs) >= 5

    # Test booking
    slot_id = response.offered_slot["slot_id"]
    book_res = orchestrator.confirm_booking(session_id, slot_id)
    assert book_res["status"] == "booked"
    assert book_res["booked_slot"]["slot_id"] == slot_id


def test_urgent_emergency_halts_pipeline():
    session_id = "orch_test_urgent"
    orchestrator.reset_case(session_id)

    msg = "I am having sudden crushing chest pain radiating to my neck and arm!"
    response = asyncio.run(orchestrator.process_message(session_id, msg))

    assert response.status == "urgent"
    assert response.department is None
    assert response.urgent_advisory is not None
    assert "immediate in-person emergency care" in response.message.lower()
    assert response.patient_case.safety_status == "urgent"


def test_returning_patient_reuse_flow():
    session_id = "orch_test_returning"
    orchestrator.reset_case(session_id)

    # Amit Sharma is seeded in SQLite with previous department Cardiology
    msg = "Hi, my name is Amit Sharma, phone is 9876543210. I am checking in."
    r1 = asyncio.run(orchestrator.process_message(session_id, msg))

    assert r1.status == "returning_check"
    assert r1.is_returning_patient is True
    assert r1.previous_department == "Cardiology"

    # Patient chooses to reuse
    r2 = asyncio.run(orchestrator.handle_returning_choice(session_id, "reuse"))
    assert r2.status == "routed"
    assert r2.department == "Cardiology"
    assert r2.offered_slot["slot_id"].startswith("CARD")
