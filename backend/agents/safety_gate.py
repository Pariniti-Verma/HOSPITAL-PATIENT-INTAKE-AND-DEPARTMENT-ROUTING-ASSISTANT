"""
Safety Gate Agent
Mandatory safety filter screening every patient message.
Combines an independent rule-based red-flag lexicon and a Gemini LLM second opinion.
Either detector triggers an urgent-care advisory, halting further routing.
"""

import re
import json
import logging
from typing import Tuple, Optional
from ..gemini_client import gemini_client

logger = logging.getLogger("hospital.safety_gate")

# Critical red-flag keywords and regular expression patterns
RED_FLAG_PATTERNS = [
    # Cardiac / Thoracic
    r"\b(crushing|severe|radiating|squeezing)\s+(chest\s+pain|chest\s+pressure)\b",
    r"\bchest\s+pain\b.*\b(arm|jaw|neck|shoulder|sweating|dizziness)\b",
    r"\b(heart\s+attack|myocardial\s+infarction|cardiac\s+arrest)\b",
    # Respiratory
    r"\b(can'?t\s+breathe|gasping\s+for\s+air|suffocating|choking|severe\s+shortness\s+of\s+breath|blue\s+lips)\b",
    r"\b(stridor|respiratory\s+arrest|respiratory\s+failure)\b",
    # Neurological / Cerebrovascular (FAST)
    r"\b(face|facial)\s+(droop|numbness|drooping)\b",
    r"\b(slurred\s+speech|cannot\s+speak|unable\s+to\s+speak|lost\s+speech)\b",
    r"\b(one[- ]sided\s+weakness|paralysis|sudden\s+weakness\s+in\s+arm)\b",
    r"\b(stroke|mini[- ]stroke|tia)\b",
    r"\b(thunderclap\s+headache|worst\s+headache\s+of\s+my\s+life)\b",
    r"\b(stiff\s+neck\s+with\s+fever|confusion\s+and\s+stiff\s+neck)\b",
    # Consciousness / Trauma
    r"\b(unconscious|passed\s+out|blacked\s+out|loss\s+of\s+consciousness|unresponsive)\b",
    r"\b(seizure|convulsions|fitting)\b",
    r"\b(severe\s+head\s+injury|fractured\s+skull)\b",
    # Bleeding / Vascular
    r"\b(coughing\s+up\s+blood|hemoptysis)\b",
    r"\b(vomiting\s+blood|hematemesis|black\s+tarry\s+stool)\b",
    r"\b(uncontrolled\s+bleeding|gushing\s+blood|arterial\s+bleeding)\b",
    # Allergic / Anaphylaxis
    r"\b(throat|airway)\b.*\b(closing|closing\s+up|constriction|swollen)\b",
    r"\b(tongue|lip|lips)\b.*\b(swelling|swollen|puffy)\b",
    r"\b(anaphylaxis|anaphylactic)\b",
    # Psychiatric Emergency
    r"\b(suicid|kill\s+myself|end\s+my\s+life|self[- ]harm)\b",
]

URGENT_ADVISORY_TEXT = (
    "Your description may indicate an urgent medical situation. "
    "Please seek immediate in-person emergency care at the nearest hospital emergency department "
    "or dial your local emergency services (112 in India, 911 in the US/Canada, 999 in the UK) without delay."
)

DISCLAIMER_TEXT = "Routing aid only, not a diagnosis. Consult a medical professional."


class SafetyGateAgent:
    def __init__(self):
        self.compiled_patterns = [re.compile(p, re.IGNORECASE) for p in RED_FLAG_PATTERNS]

    def check_rule_lexicon(self, message: str) -> Tuple[bool, Optional[str]]:
        """
        Screen patient message with deterministic rule-based lexicon.
        Runs independently without network dependencies.
        """
        for pattern in self.compiled_patterns:
            match = pattern.search(message)
            if match:
                matched_term = match.group(0)
                return True, f"Rule-based red-flag trigger: '{matched_term}'"
        return False, None

    async def check_gemini_opinion(self, message: str) -> Tuple[bool, Optional[str]]:
        """
        Request Gemini second-opinion evaluation for nuanced acute presentations.
        """
        prompt = (
            "You are a medical safety classifier for a hospital intake system. "
            "Evaluate if the following patient statement describes an acute life-threatening medical emergency "
            "(e.g., suspected heart attack, severe acute respiratory distress, acute stroke symptoms, "
            "uncontrolled hemorrhage, anaphylaxis, loss of consciousness, acute poisoning, severe suicidal crisis). "
            "Return valid JSON ONLY in this exact structure:\n"
            "{\n"
            '  "is_urgent": true,\n'
            '  "urgency_reason": "Specific red flag identified"\n'
            "}\n\n"
            f'Patient statement: "{message}"'
        )
        
        system_instruction = (
            "You are a clinical safety guardrail. Classify urgency with high sensitivity. "
            "If in doubt about acute danger, mark is_urgent as true. Never output disease diagnoses."
        )

        try:
            raw_response = await gemini_client.generate_content(
                prompt=prompt,
                system_instruction=system_instruction,
                json_mode=True,
                temperature=0.0
            )
            # Clean markdown code blocks if present
            cleaned = raw_response.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
                cleaned = re.sub(r"\n?```$", "", cleaned)
            data = json.loads(cleaned)
            is_urgent = bool(data.get("is_urgent", False))
            reason = data.get("urgency_reason", "Gemini detected potential acute emergency indicators.")
            return is_urgent, reason if is_urgent else None
        except Exception as e:
            logger.warning(f"Safety Gate Gemini check encountered error: {e}")
            # If Gemini fails, we rely strictly on the rule-based lexicon
            return False, None

    async def screen(self, message: str) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Screen the message using both the rule-based lexicon and Gemini.
        Returns: (is_urgent, detection_source_and_reason, urgent_advisory)
        """
        # Step 1: Rule-based check (immediate, deterministic)
        rule_urgent, rule_reason = self.check_rule_lexicon(message)
        if rule_urgent:
            return True, f"Rule Lexicon: {rule_reason}", URGENT_ADVISORY_TEXT

        # Step 2: Gemini second-opinion check
        gemini_urgent, gemini_reason = await self.check_gemini_opinion(message)
        if gemini_urgent:
            return True, f"Gemini Safety Analysis: {gemini_reason}", URGENT_ADVISORY_TEXT

        return False, None, None


safety_gate_agent = SafetyGateAgent()
