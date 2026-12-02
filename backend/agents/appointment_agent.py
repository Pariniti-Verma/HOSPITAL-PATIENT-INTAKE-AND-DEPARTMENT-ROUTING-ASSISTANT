"""
Appointment Agent
Deterministic scheduler that reads available slots from slots.json,
offers upcoming appointments for the routed department, and handles bookings.
"""

import json
import os
import uuid
from typing import Dict, Any, List, Optional
from ..memory.records_store import records_store

SLOTS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "slots.json")


class AppointmentAgent:
    def __init__(self, slots_path: str = SLOTS_PATH):
        self.slots_path = slots_path

    def _load_slots(self) -> Dict[str, List[Dict[str, Any]]]:
        if not os.path.exists(self.slots_path):
            return {}
        try:
            with open(self.slots_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def get_available_slots(self, department: str) -> List[Dict[str, Any]]:
        slots_data = self._load_slots()
        dept_slots = slots_data.get(department, [])
        if not dept_slots:
            dept_slots = slots_data.get("General Medicine", [])
        return [s for s in dept_slots if s.get("status") == "available"]

    def get_next_slot(self, department: str) -> Optional[Dict[str, Any]]:
        available = self.get_available_slots(department)
        return available[0] if available else None

    def book_slot(
        self,
        slot_id: str,
        patient_name: str,
        phone: str,
        department: str
    ) -> Dict[str, Any]:
        """
        Confirm and reserve an appointment slot.
        """
        slots_data = self._load_slots()
        target_slot = None
        target_dept = department

        # Locate slot across departments
        for dept, slots in slots_data.items():
            for s in slots:
                if s.get("slot_id") == slot_id:
                    target_slot = s
                    target_dept = dept
                    break
            if target_slot:
                break

        if not target_slot:
            # Fallback mock slot
            target_slot = {
                "slot_id": slot_id,
                "doctor": "Dr. Assigned Specialist, MD",
                "date": "Tomorrow",
                "time": "10:30 AM",
                "room": "Outpatient Pavilion Desk 3"
            }

        if target_slot.get("status") == "booked":
            raise ValueError("This slot has already been booked.")

        booking_ref = f"BK-{uuid.uuid4().hex[:6].upper()}"
        target_slot["status"] = "booked"
        target_slot["booking_reference"] = booking_ref
        target_slot["patient_name"] = patient_name
        target_slot["phone"] = phone
        target_slot["department"] = target_dept

        # Persist the booking so the slot is no longer offered
        if slots_data and any(target_slot in v for v in slots_data.values()):
            with open(self.slots_path, "w", encoding="utf-8") as f:
                json.dump(slots_data, f, indent=2)

        # Save to SQLite Records Store
        records_store.record_appointment(
            booking_id=booking_ref,
            phone=phone,
            name=patient_name,
            department=target_dept,
            slot_id=slot_id,
            doctor=target_slot.get("doctor", "Staff Physician"),
            slot_time=f"{target_slot.get('date')} at {target_slot.get('time')}",
            room=target_slot.get("room", "Main Outpatient Clinic")
        )

        return target_slot


appointment_agent = AppointmentAgent()
