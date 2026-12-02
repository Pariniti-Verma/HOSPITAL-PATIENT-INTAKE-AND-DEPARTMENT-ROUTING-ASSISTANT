"""
Tests for Intake Agent
Verifies extraction of demographic/clinical fields and missing-field follow-up logic.
"""

import asyncio
from backend.models import PatientCase
from backend.agents.intake_agent import intake_agent


def test_full_single_turn_extraction():
    case = PatientCase(session_id="intake_test_1")
    msg = "Hello, my name is John Smith, age 42, Male, phone 9871234567. I have had sharp right knee joint pain for 3 weeks after running."
    
    asyncio.run(intake_agent.extract_fields(msg, case))
    
    assert case.name == "John Smith"
    assert case.age == 42
    assert case.sex == "Male"
    assert case.phone == "9871234567"
    assert "3 weeks" in case.duration
    assert case.concern is not None
    assert case.intake_complete is True
    assert len(case.missing_fields) == 0


def test_compact_age_sex_extraction():
    case = PatientCase(session_id="intake_test_2")
    msg = "Hi, I am Sarah Miller, 51F, phone +1-555-0192. Experiencing fluttering in my chest for 2 weeks."
    
    asyncio.run(intake_agent.extract_fields(msg, case))
    assert case.name == "Sarah Miller"
    assert case.age == 51
    assert case.sex == "Female"
    assert "5550192" in case.phone
    assert case.intake_complete is True


def test_partial_intake_followup():
    case = PatientCase(session_id="intake_test_3")
    msg = "I have a sore throat."
    asyncio.run(intake_agent.extract_fields(msg, case))
    
    assert case.intake_complete is False
    assert "name" in case.missing_fields
    assert "age" in case.missing_fields
    assert "phone" in case.missing_fields
    
    followup = asyncio.run(intake_agent.generate_followup_question(case))
    assert len(followup) > 10
    assert any(term in followup.lower() for term in ["name", "age", "phone", "details"])
