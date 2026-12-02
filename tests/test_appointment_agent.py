"""
Tests for Appointment Agent
Verifies slot retrieval and reservation logic.
"""

import pytest
from backend.agents.appointment_agent import appointment_agent


def test_get_available_slots():
    slots = appointment_agent.get_available_slots("Orthopaedics")
    assert len(slots) > 0
    first_slot = slots[0]
    assert "slot_id" in first_slot
    assert "doctor" in first_slot
    assert "date" in first_slot
    assert "time" in first_slot
    assert "room" in first_slot


def test_book_slot():
    booked = appointment_agent.book_slot(
        slot_id="ORT-01",
        patient_name="Alex Mercer",
        phone="9988776655",
        department="Orthopaedics"
    )
    assert booked is not None
    assert booked["status"] == "booked"
    assert "booking_reference" in booked
    assert booked["booking_reference"].startswith("BK-")
    assert booked["patient_name"] == "Alex Mercer"
