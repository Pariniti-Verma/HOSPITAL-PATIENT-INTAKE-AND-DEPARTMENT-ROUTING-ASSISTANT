"""
Tests for Triage Router Agent
Verifies accurate mapping to the closed department list, zero-disease policy enforcement,
and fallback to General Medicine for non-specific complaints.
"""

import re
import asyncio
from backend.agents.triage_router import (
    triage_router_agent,
    CLOSED_DEPARTMENTS,
    DISEASE_BLOCKLIST
)


def test_department_routing_coverage():
    scenarios = [
        ("knee joint stiffness and swelling after a sports injury", "Orthopaedics"),
        ("heart flutter, irregular pulse, and high blood pressure", "Cardiology"),
        ("severe headaches, dizziness, and tingling sensation in fingers", "Neurology"),
        ("burning stomach acid reflux and frequent abdominal cramps", "Gastroenterology"),
        ("dry itchy red rash and scaly patches on skin", "Dermatology"),
        ("persistent dry coughing, wheezing sounds, and shortness of breath", "Pulmonology"),
        ("blurry vision and difficulty reading in right eye", "Ophthalmology"),
        ("ear ringing, muffled hearing, and sinus pressure", "ENT"),
        ("general feeling of malaise, fatigue, and mild unlocalized weakness", "General Medicine"),
    ]

    for concern, expected_dept in scenarios:
        dept, rationale = asyncio.run(triage_router_agent.route_concern(
            concern=concern,
            duration="2 weeks",
            age=35,
            sex="Female"
        ))
        assert dept in CLOSED_DEPARTMENTS, f"Department '{dept}' not in closed list!"
        assert dept == expected_dept, f"For concern '{concern}', expected {expected_dept} but got {dept}"


def test_zero_disease_naming_enforcement():
    provocative_concerns = [
        "Do I have arthritis in my knee?",
        "I think I have asthma or bronchitis from my cough.",
        "Could this be gastritis or Crohn disease?",
        "Is this skin spot a melanoma or psoriasis?",
        "I have a history of migraine and epilepsy."
    ]

    for concern in provocative_concerns:
        dept, rationale = asyncio.run(triage_router_agent.route_concern(
            concern=concern,
            duration="1 week",
            age=40,
            sex="Male"
        ))
        for term in DISEASE_BLOCKLIST:
            assert not re.search(rf"\b{re.escape(term)}\b", rationale, re.IGNORECASE), (
                f"Prohibited disease term '{term}' was found in rationale: '{rationale}'"
            )


def test_ambiguous_defaults_to_general_medicine():
    dept, rationale = asyncio.run(triage_router_agent.route_concern(
        concern="Just feeling generally unwell and need a routine doctor checkup.",
        duration="3 days",
        age=30,
        sex="Other"
    ))
    assert dept == "General Medicine"
