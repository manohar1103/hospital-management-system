"""
Meridian Multispeciality Hospital — Unified Database Layer
Supports MySQL (via PyMySQL) with automatic fallback to SQLite so the full
backend works immediately even if a local MySQL server is not running.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from werkzeug.security import generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = BASE_DIR / "uploads"
SQLITE_PATH = DATA_DIR / "meridian_hospital.db"

for sub in ("doctors", "specializations", "lab_reports", "prescriptions", "medical_reports"):
    (UPLOADS_DIR / sub).mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Optional .env loading if python-dotenv is installed
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
except Exception:
    pass

try:
    import pymysql
    import pymysql.cursors
    HAS_PYMYSQL = True
except Exception:
    pymysql = None  # type: ignore
    HAS_PYMYSQL = False

DB_BACKEND = "sqlite"
DAYS_OF_WEEK = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _mysql_config() -> dict[str, Any]:
    return {
        "host": os.environ.get("DB_HOST", "127.0.0.1"),
        "port": int(os.environ.get("DB_PORT", "3306")),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("DB_PASSWORD", ""),
        "database": os.environ.get("DB_NAME", "meridian_hospital"),
        "charset": "utf8mb4",
        "autocommit": False,
        "connect_timeout": 2,
    }


def _detect_backend() -> str:
    mode = os.environ.get("DB_MODE", "auto").lower().strip()
    if mode == "sqlite":
        return "sqlite"
    if HAS_PYMYSQL:
        try:
            cfg = _mysql_config()
            conn = pymysql.connect(
                host=cfg["host"],
                port=cfg["port"],
                user=cfg["user"],
                password=cfg["password"],
                charset="utf8mb4",
                connect_timeout=2,
            )
            with conn.cursor() as cur:
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{cfg['database']}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
            conn.commit()
            conn.close()
            return "mysql"
        except Exception:
            if mode == "mysql":
                raise
    elif mode == "mysql":
        raise RuntimeError("DB_MODE=mysql requires PyMySQL to be installed.")
    return "sqlite"


def get_conn():
    if DB_BACKEND == "mysql":
        cfg = _mysql_config()
        return pymysql.connect(
            host=cfg["host"],
            port=cfg["port"],
            user=cfg["user"],
            password=cfg["password"],
            database=cfg["database"],
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
    conn = sqlite3.connect(str(SQLITE_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _adapt_sql(sql: str) -> str:
    if DB_BACKEND == "mysql":
        return sql.replace("?", "%s")
    return sql


def query_all(sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_adapt_sql(sql), tuple(params))
        rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_one(sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_adapt_sql(sql), tuple(params))
        row = cur.fetchone()
        return dict(row) if row is not None else None
    finally:
        conn.close()


def execute(sql: str, params: tuple | list = ()) -> int:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_adapt_sql(sql), tuple(params))
        last_id = cur.lastrowid
        conn.commit()
        return int(last_id or 0)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _create_sample_pdf(filepath: Path, title: str, lines: list[str]) -> None:
    """Writes a minimal, valid PDF document containing readable text lines."""
    if filepath.exists():
        return

    def pdf_escape(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    y = 740
    stream_parts = ["BT", "/F1 16 Tf", f"50 {y} Td", f"({pdf_escape(title)}) Tj", "/F1 11 Tf"]
    y -= 28
    for line in lines:
        stream_parts.append(f"0 -20 Td ({pdf_escape(line)}) Tj")
    stream_parts.append("ET")
    stream_data = "\n".join(stream_parts).encode("latin-1", errors="replace")

    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /Resources << /Font << /F1 4 0 R >> >> /MediaBox [0 0 612 792] /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream_data)} >> stream\n".encode("ascii") + stream_data + b"\nendstream endobj\n",
    ]

    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    filepath.write_bytes(bytes(buf))


def _init_sqlite_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS hospital_info (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL,
          tagline TEXT DEFAULT 'NABH Accredited Multispeciality Care',
          address TEXT NOT NULL,
          phone TEXT NOT NULL,
          emergency_phone TEXT NOT NULL,
          email TEXT NOT NULL,
          opd_hours TEXT DEFAULT 'Mon - Sat: 8:00 AM - 8:00 PM',
          sunday_hours TEXT DEFAULT 'Sunday OPD: 9:00 AM - 1:00 PM',
          updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          mrn TEXT UNIQUE,
          full_name TEXT NOT NULL,
          email TEXT NOT NULL UNIQUE,
          phone TEXT DEFAULT '',
          dob TEXT DEFAULT '',
          gender TEXT DEFAULT '',
          address TEXT DEFAULT '',
          blood_group TEXT DEFAULT '',
          password_hash TEXT NOT NULL,
          role TEXT NOT NULL DEFAULT 'patient',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS specializations (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL UNIQUE,
          slug TEXT NOT NULL UNIQUE,
          description TEXT NOT NULL,
          image_url TEXT DEFAULT '',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS doctors (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          doctor_code TEXT NOT NULL UNIQUE,
          full_name TEXT NOT NULL,
          specialization_id INTEGER NULL,
          qualification TEXT NOT NULL,
          experience_years INTEGER NOT NULL DEFAULT 5,
          consultation_fee REAL NOT NULL DEFAULT 500.00,
          phone TEXT DEFAULT '',
          email TEXT DEFAULT '',
          description TEXT DEFAULT '',
          photo_url TEXT DEFAULT '',
          is_available INTEGER NOT NULL DEFAULT 1,
          hospital_presence TEXT NOT NULL DEFAULT 'Present',
          is_featured INTEGER NOT NULL DEFAULT 1,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY (specialization_id) REFERENCES specializations(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS doctor_availability (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          doctor_id INTEGER NOT NULL,
          day_of_week TEXT NOT NULL,
          is_working INTEGER NOT NULL DEFAULT 1,
          start_time TEXT DEFAULT '09:00',
          end_time TEXT DEFAULT '13:00',
          break_start TEXT DEFAULT '',
          break_end TEXT DEFAULT '',
          sessions_json TEXT DEFAULT '',
          slot_duration_min INTEGER NOT NULL DEFAULT 30,
          updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
          UNIQUE (doctor_id, day_of_week),
          FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS doctor_leave (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          doctor_id INTEGER NOT NULL,
          leave_date TEXT NOT NULL,
          end_date TEXT NULL,
          status TEXT NOT NULL DEFAULT 'On Leave',
          reason TEXT DEFAULT '',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS appointments (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          registration_id TEXT NOT NULL UNIQUE,
          patient_id INTEGER NOT NULL,
          doctor_id INTEGER NOT NULL,
          specialization_id INTEGER NULL,
          appointment_date TEXT NOT NULL,
          appointment_time TEXT NOT NULL,
          visit_type TEXT DEFAULT 'New Consultation',
          notes TEXT DEFAULT '',
          status TEXT NOT NULL DEFAULT 'Pending',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE,
          FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE CASCADE,
          FOREIGN KEY (specialization_id) REFERENCES specializations(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS lab_reports (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          report_id TEXT NOT NULL UNIQUE,
          patient_id INTEGER NOT NULL,
          doctor_id INTEGER NULL,
          doctor_name TEXT DEFAULT '',
          test_name TEXT NOT NULL,
          test_category TEXT NOT NULL,
          test_date TEXT NOT NULL,
          report_date TEXT NOT NULL,
          lab_name TEXT DEFAULT 'Meridian Central Diagnostic Lab',
          status TEXT NOT NULL DEFAULT 'Ready',
          result_description TEXT DEFAULT '',
          pdf_filename TEXT DEFAULT '',
          pdf_original_name TEXT DEFAULT '',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE,
          FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS medications (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          patient_id INTEGER NOT NULL,
          doctor_id INTEGER NULL,
          doctor_name TEXT DEFAULT '',
          medication_name TEXT NOT NULL,
          dosage TEXT NOT NULL,
          frequency TEXT NOT NULL,
          num_days INTEGER NOT NULL DEFAULT 7,
          start_date TEXT NOT NULL,
          end_date TEXT NOT NULL,
          instructions TEXT DEFAULT '',
          status TEXT NOT NULL DEFAULT 'Active',
          prescription_filename TEXT DEFAULT '',
          prescription_original_name TEXT DEFAULT '',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE,
          FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS medication_history (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          medication_id INTEGER NULL,
          patient_id INTEGER NOT NULL,
          action TEXT NOT NULL,
          details TEXT DEFAULT '',
          changed_by TEXT DEFAULT 'Admin',
          changed_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY (medication_id) REFERENCES medications(id) ON DELETE SET NULL,
          FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS medical_reports (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          report_id TEXT NOT NULL UNIQUE,
          patient_id INTEGER NOT NULL,
          doctor_name TEXT DEFAULT '',
          title TEXT NOT NULL,
          report_date TEXT NOT NULL,
          description TEXT DEFAULT '',
          pdf_filename TEXT DEFAULT '',
          pdf_original_name TEXT DEFAULT '',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """
    )


def _init_mysql_schema(conn) -> None:
    schema_path = BASE_DIR / "schema.mysql.sql"
    raw = schema_path.read_text(encoding="utf-8")
    # Remove CREATE DATABASE / USE lines since connection already targets DB
    statements = []
    for chunk in raw.split(";"):
        lines = [ln for ln in chunk.splitlines() if not ln.strip().startswith("--")]
        stmt = "\n".join(lines).strip()
        if not stmt:
            continue
        upper = stmt.upper()
        if upper.startswith("CREATE DATABASE") or upper.startswith("USE "):
            continue
        statements.append(stmt)
    with conn.cursor() as cur:
        for stmt in statements:
            cur.execute(stmt)
    conn.commit()


def _seed_if_empty() -> None:
    # 1. Hospital info
    if not query_one("SELECT id FROM hospital_info LIMIT 1"):
        execute(
            """INSERT INTO hospital_info
               (name, tagline, address, phone, emergency_phone, email, opd_hours, sunday_hours)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "Meridian Multispeciality Hospital",
                "NABH Accredited Multispeciality Care",
                "420 Oakridge Medical Avenue, Indiranagar, Bengaluru 560038",
                "+91 (080) 4120-8800",
                "+91 (080) 4120-9111",
                "care@meridianhospital.org",
                "Mon - Sat: 8:00 AM - 8:00 PM",
                "Sunday OPD: 9:00 AM - 1:00 PM",
            ),
        )

    # 2. Users (Admin + 2 Patients)
    if not query_one("SELECT id FROM users LIMIT 1"):
        execute(
            """INSERT INTO users (mrn, full_name, email, phone, dob, gender, address, blood_group, password_hash, role)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "ADM-0001",
                "Hospital Administrator",
                "admin@meridianhospital.org",
                "+91 (080) 4120-8801",
                "1985-04-12",
                "Other",
                "420 Oakridge Medical Avenue, Bengaluru",
                "O+",
                generate_password_hash("Admin@123"),
                "admin",
            ),
        )
        execute(
            """INSERT INTO users (mrn, full_name, email, phone, dob, gender, address, blood_group, password_hash, role)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "MRN-20401",
                "Ananya Deshmukh",
                "ananya@example.com",
                "+91 98450 21409",
                "1994-08-19",
                "Female",
                "12th Main, HAL 2nd Stage, Indiranagar, Bengaluru",
                "B+",
                generate_password_hash("Patient@123"),
                "patient",
            ),
        )
        execute(
            """INSERT INTO users (mrn, full_name, email, phone, dob, gender, address, blood_group, password_hash, role)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "MRN-20402",
                "Vikram Rao",
                "vikram@example.com",
                "+91 99001 44512",
                "1988-02-05",
                "Male",
                "48 Koramangala 4th Block, Bengaluru",
                "A+",
                generate_password_hash("Patient@123"),
                "patient",
            ),
        )

    # 3. Specializations (Cardiology & Physiotherapy first, then additional departments)
    if not query_one("SELECT id FROM specializations LIMIT 1"):
        specs = [
            (
                "Cardiology",
                "cardiology",
                "Specialized care for heart-related conditions and cardiovascular health.",
                "/assets/cardiology.svg",
            ),
            (
                "Physiotherapy",
                "physiotherapy",
                "Rehabilitation, physical therapy and treatment for movement-related problems.",
                "/assets/physiotherapy.svg",
            ),
            (
                "Neurology",
                "neurology",
                "Comprehensive diagnosis and care for brain, nerve, and spine disorders.",
                "/assets/hero-banner.jpg",
            ),
            (
                "Pediatrics",
                "pediatrics",
                "Compassionate preventive and acute healthcare for infants, children, and teens.",
                "/assets/hero-banner.jpg",
            ),
            (
                "Orthopedics",
                "orthopedics",
                "Joint replacement, sports injury management, and minimally invasive bone care.",
                "/assets/hero-banner.jpg",
            ),
        ]
        for name, slug, desc, img in specs:
            execute(
                "INSERT INTO specializations (name, slug, description, image_url) VALUES (?, ?, ?, ?)",
                (name, slug, desc, img),
            )

    spec_map = {r["name"]: r["id"] for r in query_all("SELECT id, name FROM specializations")}

    # 4. Doctors
    if not query_one("SELECT id FROM doctors LIMIT 1"):
        doctors = [
            (
                "DOC-101",
                "Dr. Rajesh Sharma",
                spec_map.get("Cardiology"),
                "MD, DM (Cardiology)",
                18,
                800.0,
                "+91 98450 11201",
                "r.sharma@meridianhospital.org",
                "Senior interventional cardiologist specializing in preventive heart care, echocardiography, and coronary angiography.",
                "/assets/dr-sharma.jpg",
                1,
                "Present",
                1,
            ),
            (
                "DOC-102",
                "Dr. Kavita Rao",
                spec_map.get("Physiotherapy"),
                "MPT (Orthopedics & Rehab)",
                12,
                600.0,
                "+91 98450 11202",
                "k.rao@meridianhospital.org",
                "Lead physiotherapist focused on post-surgical mobility, sports injury rehabilitation, and chronic spine pain therapy.",
                "/assets/dr-kavita.svg",
                1,
                "Present",
                1,
            ),
            (
                "DOC-103",
                "Dr. Elena Vance",
                spec_map.get("Neurology"),
                "MD, DM (Neurology)",
                14,
                900.0,
                "+91 98450 11203",
                "e.vance@meridianhospital.org",
                "Chief neurologist overseeing acute stroke management, epilepsy care, and comprehensive migraine clinics.",
                "/assets/dr-vance.jpg",
                1,
                "Present",
                1,
            ),
            (
                "DOC-104",
                "Dr. Priya Nair",
                spec_map.get("Pediatrics"),
                "MBBS, MD (Pediatrics)",
                11,
                550.0,
                "+91 98450 11204",
                "p.nair@meridianhospital.org",
                "Consultant pediatrician offering newborn care, childhood immunizations, and developmental health evaluations.",
                "/assets/dr-nair.jpg",
                1,
                "Absent",
                1,
            ),
            (
                "DOC-105",
                "Dr. Marcus Chen",
                spec_map.get("Orthopedics"),
                "MS (Ortho), Fellowship",
                15,
                850.0,
                "+91 98450 11205",
                "m.chen@meridianhospital.org",
                "Orthopedic surgeon specializing in knee and hip arthroplasty, ligament reconstruction, and trauma care.",
                "/assets/dr-chen.jpg",
                1,
                "Present",
                0,
            ),
        ]
        for row in doctors:
            execute(
                """INSERT INTO doctors
                   (doctor_code, full_name, specialization_id, qualification, experience_years,
                    consultation_fee, phone, email, description, photo_url, is_available,
                    hospital_presence, is_featured)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                row,
            )

    # 5. Doctor Availability (Mon - Sun)
    if not query_one("SELECT id FROM doctor_availability LIMIT 1"):
        all_docs = query_all("SELECT id, full_name FROM doctors")
        for doc in all_docs:
            if "Rajesh" in doc["full_name"]:
                schedule = {
                    "Monday": (1, "09:00", "13:00", "11:00", "11:15", 30),
                    "Tuesday": (1, "10:00", "14:00", "12:00", "12:15", 30),
                    "Wednesday": (1, "09:00", "13:00", "11:00", "11:15", 30),
                    "Thursday": (1, "10:00", "14:00", "12:00", "12:15", 30),
                    "Friday": (1, "09:00", "13:00", "11:00", "11:15", 30),
                    "Saturday": (1, "09:00", "12:00", "", "", 30),
                    "Sunday": (0, "", "", "", "", 30),
                }
            elif "Kavita" in doc["full_name"]:
                schedule = {
                    "Monday": (1, "09:00", "13:00", "", "", 30),
                    "Tuesday": (1, "09:00", "13:00", "", "", 30),
                    "Wednesday": (1, "14:00", "18:00", "", "", 30),
                    "Thursday": (1, "09:00", "13:00", "", "", 30),
                    "Friday": (1, "14:00", "18:00", "", "", 30),
                    "Saturday": (1, "09:00", "12:30", "", "", 30),
                    "Sunday": (0, "", "", "", "", 30),
                }
            else:
                schedule = {
                    d: (1, "09:30", "13:30", "11:30", "11:45", 30)
                    if d != "Sunday"
                    else (0, "", "", "", "", 30)
                    for d in DAYS_OF_WEEK
                }
            for day in DAYS_OF_WEEK:
                is_w, st, et, bs, be, dur = schedule[day]
                sessions = [{"start": st, "end": et}] if is_w and st and et else []
                execute(
                    """INSERT INTO doctor_availability
                       (doctor_id, day_of_week, is_working, start_time, end_time,
                        break_start, break_end, sessions_json, slot_duration_min)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (doc["id"], day, is_w, st, et, bs, be, json.dumps(sessions), dur),
                )

    # 6. Sample appointments, lab reports, medications, medical reports
    ananya = query_one("SELECT id FROM users WHERE email = ?", ("ananya@example.com",))
    vikram = query_one("SELECT id FROM users WHERE email = ?", ("vikram@example.com",))
    sharma = query_one("SELECT id, specialization_id FROM doctors WHERE doctor_code = 'DOC-101'")
    kavita = query_one("SELECT id, specialization_id FROM doctors WHERE doctor_code = 'DOC-102'")
    vance = query_one("SELECT id, specialization_id FROM doctors WHERE doctor_code = 'DOC-103'")

    today = date.today()
    tomorrow = today + timedelta(days=1)
    last_week = today - timedelta(days=7)

    if ananya and sharma and not query_one("SELECT id FROM appointments LIMIT 1"):
        execute(
            """INSERT INTO appointments
               (registration_id, patient_id, doctor_id, specialization_id, appointment_date, appointment_time, visit_type, notes, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("APT-1041", ananya["id"], sharma["id"], sharma["specialization_id"], today.isoformat(), "10:00", "Follow-up Visit", "Routine ECG review", "Confirmed"),
        )
        if vikram and vance:
            execute(
                """INSERT INTO appointments
                   (registration_id, patient_id, doctor_id, specialization_id, appointment_date, appointment_time, visit_type, notes, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                ("APT-1042", vikram["id"], vance["id"], vance["specialization_id"], tomorrow.isoformat(), "10:30", "New Consultation", "Persistent migraine assessment", "Pending"),
            )
        if kavita:
            execute(
                """INSERT INTO appointments
                   (registration_id, patient_id, doctor_id, specialization_id, appointment_date, appointment_time, visit_type, notes, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                ("APT-1043", ananya["id"], kavita["id"], kavita["specialization_id"], last_week.isoformat(), "09:30", "Follow-up Visit", "Shoulder mobility therapy", "Completed"),
            )

    if ananya and not query_one("SELECT id FROM lab_reports LIMIT 1"):
        pdf1 = f"sample_cbc_{uuid.uuid4().hex[:6]}.pdf"
        _create_sample_pdf(
            UPLOADS_DIR / "lab_reports" / pdf1,
            "Meridian Multispeciality Hospital - Lab Report",
            [
                "Report ID: RPT-8801",
                "Patient: Ananya Deshmukh (MRN-20401)",
                "Test: Complete Blood Count (CBC)",
                "Category: Complete Blood Count",
                f"Test Date: {last_week.isoformat()}",
                "Doctor: Dr. Rajesh Sharma",
                "Result Summary: Hemoglobin 13.4 g/dL, WBC 6,800 /uL, Platelets 245,000 /uL.",
                "Impression: All hematology parameters are within normal reference ranges.",
            ],
        )
        execute(
            """INSERT INTO lab_reports
               (report_id, patient_id, doctor_id, doctor_name, test_name, test_category,
                test_date, report_date, lab_name, status, result_description, pdf_filename, pdf_original_name)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "RPT-8801",
                ananya["id"],
                sharma["id"] if sharma else None,
                "Dr. Rajesh Sharma",
                "Complete Blood Count (CBC)",
                "Complete Blood Count",
                last_week.isoformat(),
                today.isoformat(),
                "Meridian Central Diagnostic Lab",
                "Ready",
                "Hemoglobin 13.4 g/dL, WBC 6,800 /uL, Platelets 245,000 /uL. Within normal range.",
                pdf1,
                "CBC_Report_RPT-8801.pdf",
            ),
        )
        pdf2 = f"sample_thyroid_{uuid.uuid4().hex[:6]}.pdf"
        _create_sample_pdf(
            UPLOADS_DIR / "lab_reports" / pdf2,
            "Meridian Multispeciality Hospital - Thyroid Profile",
            [
                "Report ID: RPT-8802",
                "Patient: Ananya Deshmukh (MRN-20401)",
                "Test: Thyroid Function Panel (TSH, T3, T4)",
                "Category: Thyroid Function Test",
                f"Test Date: {(today - timedelta(days=3)).isoformat()}",
                "Result: TSH 2.4 uIU/mL, Free T4 1.2 ng/dL, Free T3 3.1 pg/mL.",
                "Impression: Euthyroid status. Routine annual follow-up recommended.",
            ],
        )
        execute(
            """INSERT INTO lab_reports
               (report_id, patient_id, doctor_id, doctor_name, test_name, test_category,
                test_date, report_date, lab_name, status, result_description, pdf_filename, pdf_original_name)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "RPT-8802",
                ananya["id"],
                sharma["id"] if sharma else None,
                "Dr. Rajesh Sharma",
                "Thyroid Function Panel (TSH, T3, T4)",
                "Thyroid Function Test",
                (today - timedelta(days=3)).isoformat(),
                today.isoformat(),
                "Meridian Central Diagnostic Lab",
                "Ready",
                "TSH 2.4 uIU/mL, Free T4 1.2 ng/dL. Normal thyroid function.",
                pdf2,
                "Thyroid_Report_RPT-8802.pdf",
            ),
        )

    if ananya and not query_one("SELECT id FROM medications LIMIT 1"):
        rx_pdf = f"sample_rx_{uuid.uuid4().hex[:6]}.pdf"
        _create_sample_pdf(
            UPLOADS_DIR / "prescriptions" / rx_pdf,
            "Meridian Multispeciality Hospital - Prescription",
            [
                "Patient: Ananya Deshmukh (MRN-20401)",
                "Prescribing Doctor: Dr. Rajesh Sharma (Cardiology)",
                "Medication: Atorvastatin 10 mg",
                "Frequency: Once daily at bedtime",
                "Duration: 30 days",
                "Instructions: Take after dinner with water. Avoid grapefruit.",
            ],
        )
        med_id = execute(
            """INSERT INTO medications
               (patient_id, doctor_id, doctor_name, medication_name, dosage, frequency,
                num_days, start_date, end_date, instructions, status, prescription_filename, prescription_original_name)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                ananya["id"],
                sharma["id"] if sharma else None,
                "Dr. Rajesh Sharma",
                "Atorvastatin",
                "10 mg",
                "Once daily (night)",
                30,
                (today - timedelta(days=5)).isoformat(),
                (today + timedelta(days=25)).isoformat(),
                "Take after dinner with water. Follow up after lipid review.",
                "Active",
                rx_pdf,
                "Prescription_Atorvastatin.pdf",
            ),
        )
        execute(
            "INSERT INTO medication_history (medication_id, patient_id, action, details, changed_by) VALUES (?, ?, ?, ?, ?)",
            (med_id, ananya["id"], "Added", "Atorvastatin 10 mg prescribed for 30 days by Dr. Rajesh Sharma", "Admin"),
        )
        med2_id = execute(
            """INSERT INTO medications
               (patient_id, doctor_id, doctor_name, medication_name, dosage, frequency,
                num_days, start_date, end_date, instructions, status, prescription_filename, prescription_original_name)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                ananya["id"],
                kavita["id"] if kavita else None,
                "Dr. Kavita Rao",
                "Vitamin D3 Supplement",
                "60,000 IU",
                "Once weekly",
                28,
                (today - timedelta(days=40)).isoformat(),
                (today - timedelta(days=12)).isoformat(),
                "Take after a main meal for 4 weeks.",
                "Completed",
                "",
                "",
            ),
        )
        execute(
            "INSERT INTO medication_history (medication_id, patient_id, action, details, changed_by) VALUES (?, ?, ?, ?, ?)",
            (med2_id, ananya["id"], "Completed", "Course completed as scheduled.", "Admin"),
        )

    if ananya and not query_one("SELECT id FROM medical_reports LIMIT 1"):
        m_pdf = f"sample_echo_{uuid.uuid4().hex[:6]}.pdf"
        _create_sample_pdf(
            UPLOADS_DIR / "medical_reports" / m_pdf,
            "Meridian Multispeciality Hospital - Medical Summary",
            [
                "Document ID: MED-5001",
                "Patient: Ananya Deshmukh (MRN-20401)",
                "Title: Cardiology Consultation & 2D Echo Summary",
                "Doctor: Dr. Rajesh Sharma",
                f"Date: {last_week.isoformat()}",
                "Summary: Normal left ventricular systolic function (LVEF 62%).",
                "Plan: Continue lifestyle modifications and annual cardiac checkup.",
            ],
        )
        execute(
            """INSERT INTO medical_reports
               (report_id, patient_id, doctor_name, title, report_date, description, pdf_filename, pdf_original_name)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "MED-5001",
                ananya["id"],
                "Dr. Rajesh Sharma",
                "Cardiology Consultation & 2D Echo Summary",
                last_week.isoformat(),
                "Normal left ventricular systolic function (LVEF 62%). Continue routine annual checkup.",
                m_pdf,
                "Cardiology_Summary_MED-5001.pdf",
            ),
        )


def init_db() -> str:
    global DB_BACKEND
    DB_BACKEND = _detect_backend()
    conn = get_conn()
    try:
        if DB_BACKEND == "mysql":
            _init_mysql_schema(conn)
        else:
            _init_sqlite_schema(conn)
            conn.commit()
    finally:
        conn.close()
    _seed_if_empty()
    return DB_BACKEND
