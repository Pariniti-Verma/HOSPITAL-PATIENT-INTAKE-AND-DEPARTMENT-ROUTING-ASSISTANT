"""
Intake Agent
Collects the patient's concern and basic demographic/clinical details
(name, age, sex, phone, duration, concern) over a conversational chat.
Extracts structured fields using Gemini (with robust NLP regex parser) and asks ONLY for what is missing.
"""

import json
import re
import logging
from typing import Dict, Any, List
from ..gemini_client import gemini_client
from ..models import PatientCase

logger = logging.getLogger("hospital.intake")

REQUIRED_FIELDS = ["name", "age", "sex", "phone", "duration", "concern"]


class IntakeAgent:
    def __init__(self):
        pass

    def extract_regex_fields(self, text: str) -> Dict[str, Any]:
        """
        High precision rule-based and regex parser for extracting
        clinical intake fields directly from user message text.
        """
        extracted = {}

        # 1. Phone number (7 to 15 digits, handles optional +, dashes, dots, spaces, e.g. +1-555-0192 or 9876543210)
        phone_match = re.search(r"(?:phone(?:\s*(?:is|number|:))?\s*)?(\+?\d{1,3}[-.\s]?)?(\d{3}[-.\s]\d{3,4}[-.\s]\d{4}|\d{3}[-.\s]\d{4}|\b\d{7,15}\b)", text, re.IGNORECASE)
        if phone_match:
            raw_phone = phone_match.group(0)
            clean_digits = "".join(c for c in raw_phone if c.isdigit() or c == "+")
            if len(clean_digits) >= 7:
                extracted["phone"] = clean_digits

        # 2. Age (e.g., "age 42", "42 yo", "42 years old", "42M", "42F", "34-year-old")
        age_patterns = [
            r"\bage[d:]?\s*(\d{1,2})\b",
            r"\b(\d{1,2})\s*(?:years?(\s*old)?|yo|y/o|yrs?)\b",
            r"\b(\d{1,2})[- ]year[- ]old\b",
            r"\b(\d{1,2})[MFmf]\b"
        ]
        for pat in age_patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                try:
                    val = int(m.group(1))
                    if 0 < val <= 115:
                        extracted["age"] = val
                        break
                except (ValueError, TypeError):
                    pass

        # 3. Biological Sex
        m_compact = re.search(r"\b\d{1,2}([MFmf])\b", text)
        if m_compact:
            extracted["sex"] = "Male" if m_compact.group(1).upper() == "M" else "Female"
        elif re.search(r"\b(female|woman|lady|girl|\bf\b)\b", text, re.IGNORECASE):
            extracted["sex"] = "Female"
        elif re.search(r"\b(male|man|gentleman|boy|\bm\b)\b", text, re.IGNORECASE):
            extracted["sex"] = "Male"
        elif re.search(r"\b(other|non-binary|prefer not to say)\b", text, re.IGNORECASE):
            extracted["sex"] = "Other"

        # 4. Name extraction
        name_patterns = [
            r"(?:my name is|i am|i'm|name\s*is|patient\s*name\s*is)\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,2})",
            r"(?:this is)\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,2})",
            r"^([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,2})$"
        ]
        for i, pat in enumerate(name_patterns):
            # Lead-in phrases are case-insensitive; a bare name must be Capitalised
            m = re.search(pat, text.strip(), re.IGNORECASE if i < 2 else 0)
            if m:
                cand = m.group(1).strip()
                # filter out false positives
                if cand.lower() not in ["male", "female", "other", "hi", "hello", "hey", "yes", "no", "ok", "okay", "thanks", "experiencing", "having", "suffering", "a"]:
                    extracted["name"] = cand.title()
                    break

        # 5. Duration of symptoms (e.g., "for 3 weeks", "2 days", "since yesterday", "past 4 months")
        dur_patterns = [
            r"(?:for|since|past|over|last)\s+(\d+\s*(?:day|week|month|year|hour|hr)s?)",
            r"(\d+\s*(?:day|week|month|year|hour|hr)s?)",
            r"(?:since\s+(?:yesterday|last\s+night|this\s+morning))"
        ]
        for pat in dur_patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                extracted["duration"] = m.group(0).strip()
                break

        # 6. Concern description
        # If user is describing clinical issues, extract concern
        concern_keywords = [
            "pain", "ache", "hurts", "swelling", "rash", "itch", "cough", "fever",
            "dizzy", "headache", "stomach", "knee", "chest", "vision", "ear", "throat",
            "back", "shoulder", "palpitation", "nausea", "breathing", "tightness"
        ]
        has_clinical_keywords = any(k in text.lower() for k in concern_keywords)
        if has_clinical_keywords:
            # Clean greeting and name if present
            concern_text = text.strip()
            # Extract sentence with concern
            sentences = re.split(r"[.!?\n]", concern_text)
            clinical_sents = [s.strip() for s in sentences if any(k in s.lower() for k in concern_keywords)]
            if clinical_sents:
                extracted["concern"] = ". ".join(clinical_sents)
            else:
                extracted["concern"] = concern_text

        return extracted

    async def extract_fields(self, user_message: str, current_case: PatientCase) -> Dict[str, Any]:
        """
        Extract missing intake attributes from the patient's incoming message.
        Combines deterministic regex parser and Gemini structured extraction.
        """
        # Step A: Deterministic baseline parsing
        merged_extracted = self.extract_regex_fields(user_message)

        # Step B: Gemini extraction if configured or to capture subtle expressions
        if gemini_client.is_configured():
            missing = [f for f in REQUIRED_FIELDS if getattr(current_case, f) is None and f not in merged_extracted]
            if missing:
                prompt = (
                    f"You are a clinical intake assistant extracting structured data.\n"
                    f"Message: \"{user_message}\"\n"
                    f"Fields to extract if present: {missing}\n\n"
                    "Return valid JSON ONLY:\n"
                    "{\n"
                    '  "name": string or null,\n'
                    '  "age": integer or null,\n'
                    '  "sex": string ("Male", "Female", or "Other") or null,\n'
                    '  "phone": string or null,\n'
                    '  "duration": string or null,\n'
                    '  "concern": string or null\n'
                    "}"
                )
                try:
                    raw = await gemini_client.generate_content(
                        prompt=prompt,
                        json_mode=True,
                        temperature=0.0
                    )
                    cleaned = raw.strip()
                    if cleaned.startswith("```"):
                        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
                        cleaned = re.sub(r"\n?```$", "", cleaned)
                    data = json.loads(cleaned)
                    for k, v in data.items():
                        if v is not None and k not in merged_extracted:
                            merged_extracted[k] = v
                except Exception as e:
                    logger.warning(f"Gemini intake extraction exception: {e}")

        # Update case with merged fields
        for field in REQUIRED_FIELDS:
            val = merged_extracted.get(field)
            if val is not None and getattr(current_case, field) is None:
                if field == "age":
                    try:
                        setattr(current_case, "age", int(val))
                    except (ValueError, TypeError):
                        pass
                elif field == "sex":
                    s = str(val).capitalize()
                    if s in ["Male", "Female", "Other", "M", "F"]:
                        setattr(current_case, "sex", "Male" if s == "M" else ("Female" if s == "F" else s))
                elif field == "phone":
                    clean_phone = "".join(c for c in str(val) if c.isdigit() or c == "+")
                    if len(clean_phone) >= 7:
                        setattr(current_case, "phone", clean_phone)
                else:
                    if str(val).strip():
                        setattr(current_case, field, str(val).strip())

        # If user answered a single pending field (e.g. user just typed "3 weeks" or "45" or "Male")
        msg_clean = user_message.strip()
        if len(current_case.missing_fields) > 0:
            # If duration is missing and message looks like duration
            if "duration" in current_case.missing_fields and re.match(r"^(\d+\s*(?:days?|weeks?|months?|years?|hours?)|since\s+\w+)$", msg_clean, re.I):
                current_case.duration = msg_clean
            # If age is missing and message is pure number
            elif "age" in current_case.missing_fields and msg_clean.isdigit() and int(msg_clean) < 120:
                current_case.age = int(msg_clean)
            # If sex is missing and message is sex
            elif "sex" in current_case.missing_fields and msg_clean.lower() in ["male", "female", "m", "f", "other"]:
                current_case.sex = "Male" if msg_clean.lower() in ["male", "m"] else ("Female" if msg_clean.lower() in ["female", "f"] else "Other")
            # If phone is missing and message is digits
            elif "phone" in current_case.missing_fields and re.match(r"^\+?\d{7,15}$", msg_clean):
                current_case.phone = msg_clean
            # If concern is missing and message is a sentence
            elif "concern" in current_case.missing_fields and len(msg_clean.split()) >= 2:
                current_case.concern = msg_clean

        # Re-compute missing fields
        current_case.missing_fields = [f for f in REQUIRED_FIELDS if getattr(current_case, f) is None]
        current_case.intake_complete = len(current_case.missing_fields) == 0

        return merged_extracted

    async def generate_followup_question(self, current_case: PatientCase) -> str:
        """
        Generate a courteous next question asking only for the missing fields.
        """
        missing = current_case.missing_fields
        if not missing:
            return "Thank you! I have gathered all necessary intake details."

        field_labels = {
            "name": "your full name",
            "age": "your age",
            "sex": "your biological sex (Male / Female / Other)",
            "phone": "your contact phone number",
            "duration": "how long you have had this symptom or concern (e.g., 3 days, 2 weeks)",
            "concern": "a description of your main symptom or health concern"
        }

        missing_labels = [field_labels[f] for f in missing if f in field_labels]

        if len(missing_labels) == 1:
            req_str = missing_labels[0]
        elif len(missing_labels) == 2:
            req_str = f"{missing_labels[0]} and {missing_labels[1]}"
        else:
            req_str = ", ".join(missing_labels[:-1]) + f", and {missing_labels[-1]}"

        # Prompt Gemini to phrase a natural question if configured
        if gemini_client.is_configured():
            prompt = (
                f"You are an empathetic outpatient intake assistant at Apex Care Hospital.\n"
                f"Known details:\n"
                f"- Name: {current_case.name or 'Not provided'}\n"
                f"- Concern: {current_case.concern or 'Not described'}\n\n"
                f"We specifically need: {req_str}.\n\n"
                "Formulate a warm, polite question asking ONLY for these missing items in 1 sentence. "
                "Do not diagnose or name illnesses."
            )
            try:
                msg = await gemini_client.generate_content(prompt=prompt, temperature=0.1)
                return msg.strip()
            except Exception:
                pass

        greeting = f"Hello {current_case.name}, " if current_case.name else "Hello! "
        return f"{greeting}To proceed with your department routing, could you please provide {req_str}?"


intake_agent = IntakeAgent()
