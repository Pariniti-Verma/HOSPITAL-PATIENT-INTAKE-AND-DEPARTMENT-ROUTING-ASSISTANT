"""
Tests for Records Memory Store
Verifies SQLite storage, returning patient matching, and appointment recording.
"""

import os
import sqlite3
import pytest
from backend.memory.records_store import RecordsStore


@pytest.fixture
def temp_store(tmp_path):
    db_file = os.path.join(tmp_path, "test_records.db")
    store = RecordsStore(db_path=db_file)
    return store


def test_seed_records(temp_store):
    # Amit Sharma should be seeded
    patient = temp_store.find_patient_by_phone("9876543210")
    assert patient is not None
    assert patient["name"] == "Amit Sharma"
    assert patient["last_department"] == "Cardiology"


def test_find_by_name(temp_store):
    patient = temp_store.find_patient_by_name("Jane Doe")
    assert patient is not None
    assert patient["last_department"] == "Orthopaedics"


def test_save_and_update_patient(temp_store):
    phone = "9112233445"
    temp_store.save_or_update_patient(
        phone=phone,
        name="Test Patient",
        age=38,
        sex="Male",
        department="Dermatology",
        concern_summary="Itchy rash on forearm"
    )

    p1 = temp_store.find_patient_by_phone(phone)
    assert p1 is not None
    assert p1["name"] == "Test Patient"
    assert p1["last_department"] == "Dermatology"
    assert p1["visit_count"] == 1

    # Update on second visit
    temp_store.save_or_update_patient(
        phone=phone,
        department="ENT",
        concern_summary="Ear infection follow-up"
    )
    p2 = temp_store.find_patient_by_phone(phone)
    assert p2["last_department"] == "ENT"
    assert p2["visit_count"] == 2


def test_record_appointment(temp_store):
    temp_store.record_appointment(
        booking_id="BK-TEST01",
        phone="9876543210",
        name="Amit Sharma",
        department="Cardiology",
        slot_id="CARD-01",
        doctor="Dr. Sarah Jenkins",
        slot_time="Tomorrow at 09:30 AM",
        room="Building A, Suite 204"
    )

    with temp_store._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM appointments WHERE booking_id = 'BK-TEST01'")
        row = cursor.fetchone()
        assert row is not None
        assert row["doctor"] == "Dr. Sarah Jenkins"
        assert row["department"] == "Cardiology"
