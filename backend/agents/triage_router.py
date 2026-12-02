"""
Triage Router Agent
Maps the patient's concern to exactly one department from a closed list.
Strictly NEVER names a disease, pathology, or diagnosis.
Includes an extensive post-check filter against a prohibited disease blocklist.
Defaults uncertain routings to General Medicine.
"""

import json
import re
import logging
from typing import Tuple, Dict, Any
from ..gemini_client import gemini_client

logger = logging.getLogger("hospital.triage_router")

CLOSED_DEPARTMENTS = [
    "Cardiology",
    "Orthopaedics",
    "Neurology",
    "Gastroenterology",
    "Dermatology",
    "Pulmonology",
    "Ophthalmology",
    "ENT",
    "General Medicine"
]

# Prohibited disease, pathology, and diagnostic terms that must NEVER be named
DISEASE_BLOCKLIST = [
    # Cardiac
    "myocardial infarction", "heart attack", "coronary artery disease", "angina", 
    "heart failure", "arrhythmia", "atrial fibrillation", "cardiomyopathy", "pericarditis",
    # Orthopaedic
    "osteoarthritis", "rheumatoid arthritis", "arthritis", "fracture", "tendonitis",
    "bursitis", "scoliosis", "osteoporosis", "meniscus tear", "carpal tunnel syndrome",
    # Neurological
    "stroke", "transient ischemic attack", "tia", "migraine", "epilepsy", "multiple sclerosis",
    "parkinson", "alzheimer", "neuropathy", "sciatica", "radiculopathy",
    # Gastrointestinal
    "gastritis", "gastroesophageal reflux disease", "gerd", "peptic ulcer", "celiac",
    "crohn", "ulcerative colitis", "irritable bowel syndrome", "ibs", "appendicitis", "cholecystitis",
    # Dermatological
    "eczema", "psoriasis", "melanoma", "carcinoma", "dermatitis", "rosacea",
    "impetigo", "urticaria", "hives", "alopecia",
    # Respiratory
    "asthma", "pneumonia", "bronchitis", "chronic obstructive pulmonary disease", "copd",
    "emphysema", "pulmonary fibrosis", "tuberculosis", "pleurisy",
    # Ophthalmic
    "glaucoma", "cataract", "macular degeneration", "conjunctivitis", "blepharitis", "uveitis",
    # ENT
    "sinusitis", "otitis media", "pharyngitis", "tonsillitis", "vertigo disease", "meniere",
    # General / Systemic
    "diabetes", "hypertension", "covid", "influenza", "flu", "cancer", "tumor", "infection"
]


class TriageRouterAgent:
    def __init__(self):
        self.blocklist_regex = [re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE) for term in DISEASE_BLOCKLIST]

    def sanitize_rationale(self, text: str) -> str:
        """
        Sanitize text to guarantee zero disease names appear in the rationale.
        """
        sanitized = text
        for pattern in self.blocklist_regex:
            sanitized = pattern.sub("[symptom-focused presentation]", sanitized)
        return sanitized

    async def route_concern(self, concern: str, duration: str, age: int, sex: str) -> Tuple[str, str]:
        """
        Map concern to a department from the closed list.
        Returns: (department_name, sanitized_rationale)
        """
        prompt = (
            "You are a clinical department triage router for a hospital outpatient scheduling system.\n"
            f"Available departments: {CLOSED_DEPARTMENTS}\n\n"
            f"Patient Profile:\n"
            f"- Age: {age}, Sex: {sex}\n"
            f"- Duration: {duration}\n"
            f"- Described Concern: {concern}\n\n"
            "STRICT RULES:\n"
            "1. You must select EXACTLY ONE department from the available list.\n"
            "2. NEVER diagnose, speculate, or mention any disease, illness, pathology, or medical condition "
            "(e.g., do NOT say arthritis, fracture, pneumonia, asthma, migraine, etc.).\n"
            "3. Formulate a brief routing rationale (1 sentence) focusing purely on the anatomical location "
            "and symptom category (e.g., 'Routing to Orthopaedics based on reported musculoskeletal knee joint symptoms.').\n"
            "4. If the presentation is non-specific, systemic, or uncertain, route to 'General Medicine'.\n\n"
            "Return valid JSON ONLY in this format:\n"
            "{\n"
            '  "department": "<one valid department from list>",\n'
            '  "rationale": "<1 sentence routing justification without disease names>"\n'
            "}"
        )

        system_instruction = (
            "You are a strict department classifier. Never output disease names or medical diagnoses. "
            "Only classify into the approved hospital department list."
        )

        try:
            raw = await gemini_client.generate_content(
                prompt=prompt,
                system_instruction=system_instruction,
                json_mode=True,
                temperature=0.0
            )
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
                cleaned = re.sub(r"\n?```$", "", cleaned)
            data = json.loads(cleaned)
            department = data.get("department", "").strip()
            rationale = data.get("rationale", "").strip()
        except Exception as e:
            logger.warning(f"Triage Router Gemini error: {e}, using local classifier.")
            department, rationale = self._local_rule_route(concern)

        # Validate department against closed list
        if department not in CLOSED_DEPARTMENTS:
            logger.warning(f"Department '{department}' not in closed list. Defaulting to General Medicine.")
            department = "General Medicine"
            rationale = "Routing to General Medicine for comprehensive initial outpatient triage and evaluation."

        # Mandatory Post-Check against Disease Blocklist
        clean_rationale = self.sanitize_rationale(rationale)

        return department, clean_rationale

    def _local_rule_route(self, concern: str) -> Tuple[str, str]:
        c = concern.lower()
        if any(w in c for w in ["cough", "wheez", "shortness of breath", "lung", "respiratory", "inhaler", "phlegm", "sputum"]):
            return "Pulmonology", "Routing to Pulmonology based on reported respiratory tract symptoms."
        if any(w in c for w in ["knee", "joint", "bone", "leg pain", "arm pain", "back pain", "shoulder", "hip", "ankle", "fracture"]):
            return "Orthopaedics", "Routing to Orthopaedics based on reported musculoskeletal and joint concerns."
        if any(w in c for w in ["chest tightness", "palpitation", "heart flutter", "blood pressure", "irregular pulse"]):
            return "Cardiology", "Routing to Cardiology based on reported thoracic and cardiovascular symptoms."
        if any(w in c for w in ["headache", "dizzy", "dizziness", "numbness", "tingling", "tremor", "nerve"]):
            return "Neurology", "Routing to Neurology based on neurological and sensory symptom evaluation."
        if any(w in c for w in ["stomach", "belly", "abdomen", "digest", "acid", "reflux", "bowel", "nausea", "vomiting", "cramps"]):
            return "Gastroenterology", "Routing to Gastroenterology based on reported gastrointestinal and abdominal symptoms."
        if any(w in c for w in ["skin", "rash", "itch", "mole", "blemish", "spot", "dermal", "eczema"]):
            return "Dermatology", "Routing to Dermatology based on cutaneous presentation and skin evaluation."
        if any(w in c for w in ["eye", "vision", "blur", "cornea", "glasses", "seeing", "sight"]):
            return "Ophthalmology", "Routing to Ophthalmology based on visual apparatus and ocular concerns."
        if any(w in c for w in ["ear", "nose", "throat", "hearing", "tinnitus", "sinus", "hoarse", "tonsil"]):
            return "ENT", "Routing to ENT based on upper respiratory, auditory, and otolaryngological symptoms."
        
        return "General Medicine", "Routing to General Medicine for comprehensive initial outpatient triage and evaluation."


triage_router_agent = TriageRouterAgent()
