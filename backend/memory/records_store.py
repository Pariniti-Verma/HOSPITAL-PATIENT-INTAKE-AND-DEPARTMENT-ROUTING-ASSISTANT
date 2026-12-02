"""
Records Memory Store
Stores and recalls patient records and appointment history using a local SQLite database.
Allows returning patients to reuse previous department routing or be routed afresh.
"""

import sqlite3
import os
import json
from datetime import datetime, timezone
from typing import Optional, Dict, Any


DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "records.db")


class RecordsStore:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()
        self._seed_sample_records()

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS patients (
                    phone TEXT PRIMARY KEY,
                    name TEXT,
                    age INTEGER,
                    sex TEXT,
                    last_department TEXT,
                    last_visit_date TEXT,
                    concern_summary TEXT,
                    visit_count INTEGER DEFAULT 1,
                    created_at TEXT,
                    updated_at TEXT
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS appointments (
                    booking_id TEXT PRIMARY KEY,
                    phone TEXT,
                    name TEXT,
                    department TEXT,
                    slot_id TEXT,
                    doctor TEXT,
                    slot_time TEXT,
                    room TEXT,
                    booked_at TEXT,
                    FOREIGN KEY (phone) REFERENCES patients (phone)
                )
            """)
            conn.commit()

    def _seed_sample_records(self):
        """Seed sample returning patient data for instant testing."""
        sample_patients = [
            (
                "9876543210",
                "Amit Sharma",
                45,
                "Male",
                "Cardiology",
                "2026-10-14",
                "Periodic cardiovascular checkup and mild palpitations",
                2,
                "2026-08-10",
                "2026-10-14"
            ),
            (
                "5550192",
                "Jane Doe",
                32,
                "Female",
                "Orthopaedics",
                "2026-09-20",
                "Right knee joint stiffness after marathon training",
                1,
                "2026-09-20",
                "2026-09-20"
            ),
            (
                "9123456789",
                "Priya Patel",
                28,
                "Female",
                "Dermatology",
                "2026-10-01",
                "Skin rash on forearms",
                1,
                "2026-10-01",
                "2026-10-01"
            )
        ]
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany("""
                INSERT OR IGNORE INTO patients 
                (phone, name, age, sex, last_department, last_visit_date, concern_summary, visit_count, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, sample_patients)
            conn.commit()

    def clean_phone(self, phone: str) -> str:
        """Strip non-digit characters for matching."""
        if not phone:
            return ""
        return "".join(c for c in phone if c.isdigit())

    def find_patient_by_phone(self, phone: str) -> Optional[Dict[str, Any]]:
        clean = self.clean_phone(phone)
        if not clean or len(clean) < 4:
            return None
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM patients WHERE phone = ? OR phone LIKE ?", (clean, f"%{clean[-7:]}"))
            row = cursor.fetchone()
            if row:
                return dict(row)
        return None

    def find_patient_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        if not name or len(name.strip()) < 3:
            return None
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM patients WHERE LOWER(name) LIKE ? ORDER BY updated_at DESC LIMIT 1", (f"%{name.strip().lower()}%",))
            row = cursor.fetchone()
            if row:
                return dict(row)
        return None

    def save_or_update_patient(
        self,
        phone: str,
        name: Optional[str] = None,
        age: Optional[int] = None,
        sex: Optional[str] = None,
        department: Optional[str] = None,
        concern_summary: Optional[str] = None
    ):
        clean = self.clean_phone(phone)
        if not clean:
            return
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT visit_count FROM patients WHERE phone = ?", (clean,))
            row = cursor.fetchone()
            if row:
                count = row["visit_count"] + 1
                cursor.execute("""
                    UPDATE patients 
                    SET name = COALESCE(?, name),
                        age = COALESCE(?, age),
                        sex = COALESCE(?, sex),
                        last_department = COALESCE(?, last_department),
                        last_visit_date = ?,
                        concern_summary = COALESCE(?, concern_summary),
                        visit_count = ?,
                        updated_at = ?
                    WHERE phone = ?
                """, (name, age, sex, department, now_str[:10], concern_summary, count, now_str, clean))
            else:
                cursor.execute("""
                    INSERT INTO patients 
                    (phone, name, age, sex, last_department, last_visit_date, concern_summary, visit_count, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """, (clean, name, age, sex, department, now_str[:10], concern_summary, now_str, now_str))
            conn.commit()

    def record_appointment(
        self,
        booking_id: str,
        phone: str,
        name: str,
        department: str,
        slot_id: str,
        doctor: str,
        slot_time: str,
        room: str
    ):
        clean = self.clean_phone(phone)
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO appointments
                (booking_id, phone, name, department, slot_id, doctor, slot_time, room, booked_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (booking_id, clean, name, department, slot_id, doctor, slot_time, room, now_str))
            conn.commit()


records_store = RecordsStore()
