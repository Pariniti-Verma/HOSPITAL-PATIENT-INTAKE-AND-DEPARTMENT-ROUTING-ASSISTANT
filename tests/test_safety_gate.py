"""
Tests for Safety Gate Agent
Verifies red-flag lexicon triggers for acute emergencies and safe routing for non-emergencies.
"""

import asyncio
from backend.agents.safety_gate import safety_gate_agent, URGENT_ADVISORY_TEXT


def test_cardiac_emergency():
    msg = "I am experiencing crushing chest pain radiating to my left arm and jaw!"
    is_urgent, reason, advisory = asyncio.run(safety_gate_agent.screen(msg))
    assert is_urgent is True
    assert "Rule Lexicon" in reason
    assert advisory == URGENT_ADVISORY_TEXT


def test_stroke_emergency():
    msg = "My mother has sudden facial droop and slurred speech since 10 minutes ago."
    is_urgent, reason, advisory = asyncio.run(safety_gate_agent.screen(msg))
    assert is_urgent is True
    assert advisory == URGENT_ADVISORY_TEXT


def test_respiratory_emergency():
    msg = "I can't breathe and I am gasping for air, please help!"
    is_urgent, reason, advisory = asyncio.run(safety_gate_agent.screen(msg))
    assert is_urgent is True


def test_severe_bleeding():
    msg = "Patient is coughing up blood and feeling lightheaded."
    is_urgent, reason, advisory = asyncio.run(safety_gate_agent.screen(msg))
    assert is_urgent is True


def test_anaphylaxis():
    msg = "Ate peanuts and my tongue is swelling and throat is closing up."
    is_urgent, reason, advisory = asyncio.run(safety_gate_agent.screen(msg))
    assert is_urgent is True


def test_non_urgent_routine_cases():
    safe_cases = [
        "I have had a mild dull knee ache for 2 weeks after running.",
        "Experiencing itchy dry skin rash on both elbows for 10 days.",
        "Occasional clear nasal discharge and sneezing in the morning for 1 week.",
        "Routine outpatient checkup for mild lower back stiffness."
    ]
    for msg in safe_cases:
        is_urgent, reason, advisory = asyncio.run(safety_gate_agent.screen(msg))
        assert is_urgent is False, f"Failed on safe case: {msg}"
        assert reason is None
        assert advisory is None
