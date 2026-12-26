"""
Meridian Multispeciality Hospital — Complete Flask Backend API & Server
Supports MySQL (via PyMySQL) with automatic SQLite fallback.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    jsonify,
    redirect,
    request,
    send_file,
    send_from_directory,
    session,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

import db

BASE_DIR = Path(__file__).resolve().parent
UPLOADS_DIR = BASE_DIR / "uploads"

ALLOWED_IMAGE_EXT = {"png", "jpg", "jpeg", "webp"}
ALLOWED_PDF_EXT = {"pdf"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

app = Flask(__name__, static_folder=None)
app.secret_key = os.environ.get("SECRET_KEY", "meridian-dev-secret-key-change-in-production")
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Initialize DB & seed data on import
ACTIVE_BACKEND = db.init_db()


# =============================================================================
# Helpers: Security, Validation, Uploads & Slot Calculation
# =============================================================================

def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return s or f"spec-{uuid.uuid4().hex[:6]}"


def public_user(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    return {
        "id": row["id"],
        "mrn": row.get("mrn", ""),
        "full_name": row.get("full_name", ""),
        "email": row.get("email", ""),
        "phone": row.get("phone", ""),
        "dob": row.get("dob", ""),
        "gender": row.get("gender", ""),
        "address": row.get("address", ""),
        "blood_group": row.get("blood_group", ""),
        "role": row.get("role", "patient"),
    }


def current_user() -> dict[str, Any] | None:
    uid = session.get("user_id")
    if not uid:
        return None
    return db.query_one("SELECT * FROM users WHERE id = ?", (uid,))


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "Authentication required. Please log in."}), 401
        return fn(user, *args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "Admin login required."}), 401
        if user.get("role") != "admin":
            return jsonify({"error": "Forbidden: administrator access only."}), 403
        return fn(user, *args, **kwargs)
    return wrapper


def _ext_ok(filename: str, allowed: set[str]) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed


def save_uploaded_image(file_obj, subdir: str) -> str | None:
    if not file_obj or not file_obj.filename:
        return None
    orig = secure_filename(file_obj.filename)
    if not _ext_ok(orig, ALLOWED_IMAGE_EXT):
        raise ValueError("Invalid image format. Allowed: JPG, JPEG, PNG, WEBP.")
    ext = orig.rsplit(".", 1)[1].lower()
    fname = f"{uuid.uuid4().hex}.{ext}"
    target = UPLOADS_DIR / subdir / fname
    file_obj.save(str(target))
    return f"/media/{subdir}/{fname}"


def save_uploaded_pdf(file_obj, subdir: str) -> tuple[str, str]:
    if not file_obj or not file_obj.filename:
        return "", ""
    orig = secure_filename(file_obj.filename)
    if not _ext_ok(orig, ALLOWED_PDF_EXT):
        raise ValueError("Only PDF files are allowed.")
    head = file_obj.stream.read(5)
    file_obj.stream.seek(0)
    if not head.startswith(b"%PDF-"):
        raise ValueError("Uploaded file is not a valid PDF document.")
    fname = f"{uuid.uuid4().hex}.pdf"
    target = UPLOADS_DIR / subdir / fname
    file_obj.save(str(target))
    return fname, orig


def _parse_hhmm(value: str) -> int | None:
    v = (value or "").strip()
    if not v:
        return None
    m = re.match(r"^(\d{1,2}):(\d{2})$", v)
    if not m:
        return None
    h, mn = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mn <= 59):
        return None
    return h * 60 + mn


def _fmt_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def format_time_12h(hhmm: str) -> str:
    m = _parse_hhmm(hhmm)
    if m is None:
        return hhmm or ""
    h24, mn = m // 60, m % 60
    suffix = "AM" if h24 < 12 else "PM"
    h12 = h24 % 12 or 12
    return f"{h12}:{mn:02d} {suffix}" if mn else f"{h12} {suffix}"


def _doctor_row_to_dict(d: dict[str, Any], include_schedule: bool = True) -> dict[str, Any]:
    out = dict(d)
    out["consultation_fee"] = float(out.get("consultation_fee") or 0)
    out["is_available"] = bool(out.get("is_available"))
    out["is_featured"] = bool(out.get("is_featured"))
    if include_schedule:
        avail = db.query_all(
            "SELECT * FROM doctor_availability WHERE doctor_id = ?", (d["id"],)
        )
        order = {day: i for i, day in enumerate(db.DAYS_OF_WEEK)}
        avail.sort(key=lambda r: order.get(r["day_of_week"], 99))
        for a in avail:
            a["is_working"] = bool(a.get("is_working"))
            try:
                a["sessions"] = json.loads(a.get("sessions_json") or "[]")
            except Exception:
                a["sessions"] = []
        out["availability"] = avail
        out["leaves"] = db.query_all(
            "SELECT * FROM doctor_leave WHERE doctor_id = ? ORDER BY leave_date DESC",
            (d["id"],),
        )
    return out


def compute_doctor_slots(doctor_id: int, target_date_str: str) -> dict[str, Any]:
    doctor = db.query_one("SELECT * FROM doctors WHERE id = ?", (doctor_id,))
    if not doctor:
        return {"available": False, "reason": "Doctor not found.", "slots": []}
    if not doctor["is_available"]:
        return {
            "available": False,
            "reason": "Doctor is currently marked unavailable for appointments.",
            "slots": [],
        }

    try:
        target = date.fromisoformat(target_date_str)
    except ValueError:
        return {"available": False, "reason": "Invalid date format.", "slots": []}

    # Check doctor_leave covering target_date
    leaves = db.query_all(
        "SELECT * FROM doctor_leave WHERE doctor_id = ?", (doctor_id,)
    )
    for lv in leaves:
        start_s = str(lv["leave_date"])
        end_s = str(lv["end_date"] or lv["leave_date"])
        if start_s <= target_date_str <= end_s:
            reason = lv.get("reason") or f"Doctor is {lv.get('status', 'On Leave')} on this date."
            return {"available": False, "reason": reason, "slots": []}

    day_name = target.strftime("%A")
    sched = db.query_one(
        "SELECT * FROM doctor_availability WHERE doctor_id = ? AND day_of_week = ?",
        (doctor_id, day_name),
    )
    if not sched or not sched["is_working"]:
        return {
            "available": False,
            "reason": f"Doctor does not have working hours on {day_name}.",
            "slots": [],
        }

    # Build sessions list (supports multiple sessions per day)
    sessions = []
    if sched.get("sessions_json"):
        try:
            parsed = json.loads(sched["sessions_json"])
            if isinstance(parsed, list):
                sessions = [s for s in parsed if s.get("start") and s.get("end")]
        except Exception:
            sessions = []
    if not sessions and sched.get("start_time") and sched.get("end_time"):
        sessions = [{"start": sched["start_time"], "end": sched["end_time"]}]

    dur = max(10, int(sched.get("slot_duration_min") or 30))
    brk_start = _parse_hhmm(sched.get("break_start") or "")
    brk_end = _parse_hhmm(sched.get("break_end") or "")

    # Active booked slots (prevent double booking)
    booked_rows = db.query_all(
        """SELECT appointment_time FROM appointments
           WHERE doctor_id = ? AND appointment_date = ? AND status != 'Cancelled'""",
        (doctor_id, target_date_str),
    )
    booked_times = {r["appointment_time"] for r in booked_rows}

    slots = []
    seen = set()
    for sess in sessions:
        st = _parse_hhmm(sess.get("start", ""))
        et = _parse_hhmm(sess.get("end", ""))
        if st is None or et is None or et <= st:
            continue
        cur = st
        while cur + dur <= et:
            slot_end = cur + dur
            # Exclude break overlap
            overlaps_break = (
                brk_start is not None
                and brk_end is not None
                and brk_end > brk_start
                and cur < brk_end
                and slot_end > brk_start
            )
            if not overlaps_break:
                tstr = _fmt_hhmm(cur)
                if tstr not in seen:
                    seen.add(tstr)
                    slots.append({
                        "time": tstr,
                        "label": format_time_12h(tstr),
                        "booked": tstr in booked_times,
                    })
            cur += dur

    free_count = sum(1 for s in slots if not s["booked"])
    return {
        "available": free_count > 0,
        "day": day_name,
        "slot_duration_min": dur,
        "break_start": sched.get("break_start") or "",
        "break_end": sched.get("break_end") or "",
        "reason": "" if free_count > 0 else "All slots for this date are booked or blocked.",
        "slots": slots,
    }


def _next_code(table: str, col: str, prefix: str, base_num: int) -> str:
    rows = db.query_all(f"SELECT {col} AS c FROM {table}")
    max_n = base_num
    for r in rows:
        m = re.search(r"(\d+)$", str(r.get("c") or ""))
        if m:
            max_n = max(max_n, int(m.group(1)))
    return f"{prefix}-{max_n + 1}"


# =============================================================================
# Error Handlers
# =============================================================================

@app.errorhandler(413)
def too_large(_e):
    return jsonify({"error": "File is too large. Maximum allowed size is 10 MB."}), 413


# =============================================================================
# Static Pages & Public Media
# =============================================================================

PAGE_MAP = {
    "/": "index.html",
    "/index.html": "index.html",
    "/doctors": "doctors.html",
    "/doctors.html": "doctors.html",
    "/appointment": "appointment.html",
    "/appointment.html": "appointment.html",
    "/reports": "reports.html",
    "/reports.html": "reports.html",
    "/login": "login.html",
    "/login.html": "login.html",
    "/register": "register.html",
    "/register.html": "register.html",
    "/admin": "admin.html",
    "/admin.html": "admin.html",
    "/patient": "patient.html",
    "/patient.html": "patient.html",
}


@app.route("/<path:req_path>")
def catch_all_static(req_path: str):
    key = "/" + req_path
    if key in PAGE_MAP:
        return send_from_directory(str(BASE_DIR), PAGE_MAP[key])
    if req_path.startswith(("css/", "js/", "assets/")):
        return send_from_directory(str(BASE_DIR), req_path)
    return jsonify({"error": "Page not found"}), 404


@app.route("/")
def index():
    return send_from_directory(str(BASE_DIR), "index.html")


@app.route("/media/<subdir>/<filename>")
def public_media(subdir: str, filename: str):
    if subdir not in ("doctors", "specializations"):
        return jsonify({"error": "Forbidden"}), 403
    safe = secure_filename(filename)
    return send_from_directory(str(UPLOADS_DIR / subdir), safe)


# =============================================================================
# Public APIs
# =============================================================================

@app.get("/api/health")
def api_health():
    return jsonify({"status": "ok", "database_backend": ACTIVE_BACKEND})


@app.get("/api/hospital-info")
def api_hospital_info():
    info = db.query_one("SELECT * FROM hospital_info ORDER BY id ASC LIMIT 1")
    return jsonify(info or {})


@app.get("/api/specializations")
def api_specializations():
    specs = db.query_all("SELECT * FROM specializations ORDER BY id ASC")
    counts = db.query_all(
        "SELECT specialization_id, COUNT(*) AS cnt FROM doctors GROUP BY specialization_id"
    )
    count_map = {r["specialization_id"]: int(r["cnt"]) for r in counts if r["specialization_id"]}
    for s in specs:
        s["doctor_count"] = count_map.get(s["id"], 0)
    return jsonify(specs)


@app.get("/api/doctors")
def api_doctors():
    spec_filter = (request.args.get("specialization") or "").strip()
    search_q = (request.args.get("q") or "").strip().lower()
    featured = request.args.get("featured")

    sql = """
        SELECT d.*, s.name AS specialization_name, s.slug AS specialization_slug
        FROM doctors d
        LEFT JOIN specializations s ON s.id = d.specialization_id
        WHERE 1=1
    """
    params: list[Any] = []
    if spec_filter and spec_filter.lower() != "all":
        sql += " AND (LOWER(s.name) = ? OR LOWER(s.slug) = ?)"
        params.extend([spec_filter.lower(), spec_filter.lower()])
    if featured == "1":
        sql += " AND d.is_featured = 1"
    sql += " ORDER BY d.id ASC"

    rows = db.query_all(sql, params)
    if search_q:
        rows = [
            r for r in rows
            if search_q in (r.get("full_name") or "").lower()
            or search_q in (r.get("specialization_name") or "").lower()
            or search_q in (r.get("qualification") or "").lower()
        ]
    return jsonify([_doctor_row_to_dict(r, include_schedule=True) for r in rows])


@app.get("/api/doctors/<int:doctor_id>/slots")
def api_doctor_slots(doctor_id: int):
    target_date = (request.args.get("date") or "").strip()
    if not target_date:
        target_date = (date.today() + timedelta(days=1)).isoformat()
    return jsonify(compute_doctor_slots(doctor_id, target_date))


# =============================================================================
# Authentication APIs
# =============================================================================

@app.get("/api/auth/me")
def api_auth_me():
    user = current_user()
    if not user:
        return jsonify({"authenticated": False, "user": None})
    return jsonify({"authenticated": True, "user": public_user(user)})


@app.post("/api/auth/register")
def api_auth_register():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    phone = (data.get("phone") or "").strip()
    dob = (data.get("dob") or "").strip()
    gender = (data.get("gender") or "").strip()
    address = (data.get("address") or "").strip()
    blood_group = (data.get("blood_group") or "").strip()

    if not full_name or not email or len(password) < 6:
        return jsonify({"error": "Full name, valid email, and password (6+ chars) are required."}), 400
    if db.query_one("SELECT id FROM users WHERE email = ?", (email,)):
        return jsonify({"error": "An account with this email already exists."}), 409

    mrn = _next_code("users", "mrn", "MRN", 20400)
    pw_hash = generate_password_hash(password)
    uid = db.execute(
        """INSERT INTO users (mrn, full_name, email, phone, dob, gender, address, blood_group, password_hash, role)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'patient')""",
        (mrn, full_name, email, phone, dob, gender, address, blood_group, pw_hash),
    )
    user = db.query_one("SELECT * FROM users WHERE id = ?", (uid,))
    session["user_id"] = uid
    session["role"] = "patient"
    return jsonify({"user": public_user(user), "message": f"Account created with Patient ID {mrn}."}), 201


@app.post("/api/auth/login")
def api_auth_login():
    data = request.get_json(silent=True) or {}
    identifier = (data.get("email") or "").strip()
    password = data.get("password") or ""
    if not identifier or not password:
        return jsonify({"error": "Email/MRN and password are required."}), 400

    user = db.query_one(
        "SELECT * FROM users WHERE LOWER(email) = ? OR UPPER(mrn) = ?",
        (identifier.lower(), identifier.upper()),
    )
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email/Patient ID or password."}), 401

    session.clear()
    session["user_id"] = user["id"]
    session["role"] = user["role"]
    return jsonify({"user": public_user(user)})


@app.post("/api/auth/logout")
def api_auth_logout():
    session.clear()
    return jsonify({"ok": True})


# =============================================================================
# Patient Protected APIs & Appointment Booking
# =============================================================================

@app.get("/api/patient/overview")
@login_required
def api_patient_overview(user):
    uid = user["id"]
    appts = db.query_all("SELECT status, appointment_date FROM appointments WHERE patient_id = ?", (uid,))
    today_s = date.today().isoformat()
    upcoming = sum(1 for a in appts if a["status"] in ("Pending", "Confirmed") and str(a["appointment_date"]) >= today_s)
    meds_active = db.query_one(
        "SELECT COUNT(*) AS c FROM medications WHERE patient_id = ? AND status = 'Active'", (uid,)
    )["c"]
    labs = db.query_one("SELECT COUNT(*) AS c FROM lab_reports WHERE patient_id = ?", (uid,))["c"]
    med_reps = db.query_one("SELECT COUNT(*) AS c FROM medical_reports WHERE patient_id = ?", (uid,))["c"]
    return jsonify({
        "user": public_user(user),
        "upcoming_appointments": int(upcoming),
        "total_appointments": len(appts),
        "active_medications": int(meds_active),
        "lab_reports": int(labs),
        "medical_reports": int(med_reps),
    })


@app.get("/api/patient/profile")
@login_required
def api_patient_profile_get(user):
    return jsonify(public_user(user))


@app.put("/api/patient/profile")
@login_required
def api_patient_profile_put(user):
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or user["full_name"]).strip()
    phone = (data.get("phone") or "").strip()
    dob = (data.get("dob") or "").strip()
    gender = (data.get("gender") or "").strip()
    address = (data.get("address") or "").strip()
    blood_group = (data.get("blood_group") or "").strip()
    db.execute(
        """UPDATE users SET full_name=?, phone=?, dob=?, gender=?, address=?, blood_group=?
           WHERE id=?""",
        (full_name, phone, dob, gender, address, blood_group, user["id"]),
    )
    updated = db.query_one("SELECT * FROM users WHERE id = ?", (user["id"],))
    return jsonify({"user": public_user(updated), "message": "Profile updated successfully."})


@app.get("/api/patient/appointments")
@login_required
def api_patient_appointments(user):
    rows = db.query_all(
        """SELECT a.*, d.full_name AS doctor_name, s.name AS specialization_name
           FROM appointments a
           LEFT JOIN doctors d ON d.id = a.doctor_id
           LEFT JOIN specializations s ON s.id = a.specialization_id
           WHERE a.patient_id = ?
           ORDER BY a.appointment_date DESC, a.appointment_time DESC""",
        (user["id"],),
    )
    for r in rows:
        r["time_label"] = format_time_12h(r.get("appointment_time") or "")
    return jsonify(rows)


@app.post("/api/appointments")
@login_required
def api_create_appointment(user):
    data = request.get_json(silent=True) or {}
    try:
        doctor_id = int(data.get("doctor_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Please select a valid doctor."}), 400

    appt_date = (data.get("appointment_date") or "").strip()
    appt_time = (data.get("appointment_time") or "").strip()
    visit_type = (data.get("visit_type") or "New Consultation").strip()
    notes = (data.get("notes") or "").strip()

    if not appt_date or not appt_time:
        return jsonify({"error": "Please select both date and time slot."}), 400

    # Strict server-side slot validation
    slot_info = compute_doctor_slots(doctor_id, appt_date)
    if not slot_info["available"] and not slot_info["slots"]:
        return jsonify({"error": slot_info["reason"] or "Doctor is unavailable on the selected date."}), 400
    matched = next((s for s in slot_info["slots"] if s["time"] == appt_time), None)
    if not matched:
        return jsonify({"error": "Selected time is outside the doctor's working hours or during break time."}), 400
    if matched["booked"]:
        return jsonify({"error": "This appointment slot is already booked. Please choose another time."}), 409

    doctor = db.query_one("SELECT id, specialization_id, full_name FROM doctors WHERE id = ?", (doctor_id,))
    reg_id = _next_code("appointments", "registration_id", "APT", 1040)
    apt_id = db.execute(
        """INSERT INTO appointments
           (registration_id, patient_id, doctor_id, specialization_id, appointment_date, appointment_time, visit_type, notes, status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending')""",
        (reg_id, user["id"], doctor_id, doctor["specialization_id"], appt_date, appt_time, visit_type, notes),
    )
    row = db.query_one(
        """SELECT a.*, d.full_name AS doctor_name, s.name AS specialization_name
           FROM appointments a
           LEFT JOIN doctors d ON d.id = a.doctor_id
           LEFT JOIN specializations s ON s.id = a.specialization_id
           WHERE a.id = ?""",
        (apt_id,),
    )
    row["time_label"] = format_time_12h(row["appointment_time"])
    return jsonify({"appointment": row, "message": f"Appointment booked! Registration ID: {reg_id}"}), 201


@app.get("/api/patient/lab-reports")
@login_required
def api_patient_lab_reports(user):
    cat = (request.args.get("category") or "all").strip().lower()
    rows = db.query_all(
        "SELECT * FROM lab_reports WHERE patient_id = ? ORDER BY report_date DESC, id DESC",
        (user["id"],),
    )
    if cat and cat != "all":
        if cat == "blood":
            rows = [r for r in rows if any(k in r["test_category"].lower() for k in ("blood", "lipid", "liver", "kidney", "vitamin"))]
        elif cat == "urine":
            rows = [r for r in rows if "urine" in r["test_category"].lower()]
        elif cat == "thyroid":
            rows = [r for r in rows if "thyroid" in r["test_category"].lower()]
        elif cat == "other":
            rows = [
                r for r in rows
                if not any(k in r["test_category"].lower() for k in ("blood", "lipid", "liver", "kidney", "vitamin", "urine", "thyroid"))
            ]
        else:
            rows = [r for r in rows if cat in r["test_category"].lower()]
    return jsonify(rows)


@app.get("/api/patient/medications")
@login_required
def api_patient_medications(user):
    status = (request.args.get("status") or "all").strip()
    sql = "SELECT * FROM medications WHERE patient_id = ?"
    params: list[Any] = [user["id"]]
    if status.lower() in ("active", "completed"):
        sql += " AND status = ?"
        params.append(status.capitalize())
    sql += " ORDER BY id DESC"
    return jsonify(db.query_all(sql, params))


@app.get("/api/patient/medical-reports")
@login_required
def api_patient_medical_reports(user):
    rows = db.query_all(
        "SELECT * FROM medical_reports WHERE patient_id = ? ORDER BY report_date DESC, id DESC",
        (user["id"],),
    )
    return jsonify(rows)


# =============================================================================
# Secure Private PDF Viewing / Downloading (Owner or Admin Only)
# =============================================================================

def _serve_private_pdf(subdir: str, stored_name: str, orig_name: str):
    if not stored_name:
        return jsonify({"error": "No PDF document attached to this record."}), 404
    safe = secure_filename(stored_name)
    fpath = UPLOADS_DIR / subdir / safe
    if not fpath.exists():
        return jsonify({"error": "Document file not found on server."}), 404
    as_dl = request.args.get("download") == "1"
    return send_file(
        str(fpath),
        mimetype="application/pdf",
        as_attachment=as_dl,
        download_name=orig_name or safe,
    )


@app.get("/files/lab-report/<int:report_pk>")
@login_required
def download_lab_report(user, report_pk: int):
    row = db.query_one("SELECT * FROM lab_reports WHERE id = ?", (report_pk,))
    if not row:
        return jsonify({"error": "Lab report not found."}), 404
    if user["role"] != "admin" and row["patient_id"] != user["id"]:
        return jsonify({"error": "Forbidden: you cannot access another patient's report."}), 403
    return _serve_private_pdf("lab_reports", row.get("pdf_filename", ""), row.get("pdf_original_name", "lab-report.pdf"))


@app.get("/files/prescription/<int:med_pk>")
@login_required
def download_prescription(user, med_pk: int):
    row = db.query_one("SELECT * FROM medications WHERE id = ?", (med_pk,))
    if not row:
        return jsonify({"error": "Medication record not found."}), 404
    if user["role"] != "admin" and row["patient_id"] != user["id"]:
        return jsonify({"error": "Forbidden: you cannot access another patient's prescription."}), 403
    return _serve_private_pdf("prescriptions", row.get("prescription_filename", ""), row.get("prescription_original_name", "prescription.pdf"))


@app.get("/files/medical-report/<int:report_pk>")
@login_required
def download_medical_report(user, report_pk: int):
    row = db.query_one("SELECT * FROM medical_reports WHERE id = ?", (report_pk,))
    if not row:
        return jsonify({"error": "Medical report not found."}), 404
    if user["role"] != "admin" and row["patient_id"] != user["id"]:
        return jsonify({"error": "Forbidden: you cannot access another patient's document."}), 403
    return _serve_private_pdf("medical_reports", row.get("pdf_filename", ""), row.get("pdf_original_name", "medical-report.pdf"))


# =============================================================================
# Admin Protected APIs
# =============================================================================

@app.get("/api/admin/overview")
@admin_required
def api_admin_overview(_admin):
    today_s = date.today().isoformat()
    total_patients = db.query_one("SELECT COUNT(*) AS c FROM users WHERE role = 'patient'")["c"]
    total_doctors = db.query_one("SELECT COUNT(*) AS c FROM doctors")["c"]
    available_doctors = db.query_one("SELECT COUNT(*) AS c FROM doctors WHERE is_available = 1")["c"]
    present_doctors = db.query_one("SELECT COUNT(*) AS c FROM doctors WHERE hospital_presence = 'Present'")["c"]
    total_appts = db.query_one("SELECT COUNT(*) AS c FROM appointments")["c"]
    today_appts = db.query_one("SELECT COUNT(*) AS c FROM appointments WHERE appointment_date = ?", (today_s,))["c"]
    pending_appts = db.query_one("SELECT COUNT(*) AS c FROM appointments WHERE status = 'Pending'")["c"]
    completed_appts = db.query_one("SELECT COUNT(*) AS c FROM appointments WHERE status = 'Completed'")["c"]
    confirmed_appts = db.query_one("SELECT COUNT(*) AS c FROM appointments WHERE status = 'Confirmed'")["c"]
    cancelled_appts = db.query_one("SELECT COUNT(*) AS c FROM appointments WHERE status = 'Cancelled'")["c"]
    total_lab_reports = db.query_one("SELECT COUNT(*) AS c FROM lab_reports")["c"]

    by_spec = db.query_all(
        """SELECT COALESCE(s.name, 'Unassigned') AS label, COUNT(a.id) AS count
           FROM appointments a
           LEFT JOIN specializations s ON s.id = a.specialization_id
           GROUP BY s.name
           ORDER BY count DESC"""
    )
    recent_appts = db.query_all(
        """SELECT a.registration_id, a.appointment_date, a.appointment_time, a.status,
                  u.full_name AS patient_name, d.full_name AS doctor_name,
                  COALESCE(s.name, '') AS specialization_name
           FROM appointments a
           LEFT JOIN users u ON u.id = a.patient_id
           LEFT JOIN doctors d ON d.id = a.doctor_id
           LEFT JOIN specializations s ON s.id = a.specialization_id
           ORDER BY a.id DESC LIMIT 6"""
    )
    for r in recent_appts:
        r["time_label"] = format_time_12h(r.get("appointment_time") or "")

    return jsonify({
        "database_backend": ACTIVE_BACKEND,
        "total_patients": int(total_patients),
        "total_doctors": int(total_doctors),
        "available_doctors": int(available_doctors),
        "present_doctors": int(present_doctors),
        "total_appointments": int(total_appts),
        "today_appointments": int(today_appts),
        "pending_appointments": int(pending_appts),
        "confirmed_appointments": int(confirmed_appts),
        "completed_appointments": int(completed_appts),
        "cancelled_appointments": int(cancelled_appts),
        "total_lab_reports": int(total_lab_reports),
        "appointments_by_specialization": by_spec,
        "recent_appointments": recent_appts,
    })


@app.put("/api/admin/hospital-info")
@admin_required
def api_admin_hospital_info_put(_admin):
    data = request.get_json(silent=True) or {}
    existing = db.query_one("SELECT * FROM hospital_info ORDER BY id ASC LIMIT 1")
    fields = (
        (data.get("name") or "").strip(),
        (data.get("tagline") or "").strip(),
        (data.get("address") or "").strip(),
        (data.get("phone") or "").strip(),
        (data.get("emergency_phone") or "").strip(),
        (data.get("email") or "").strip(),
        (data.get("opd_hours") or "").strip(),
        (data.get("sunday_hours") or "").strip(),
    )
    if existing:
        db.execute(
            """UPDATE hospital_info
               SET name=?, tagline=?, address=?, phone=?, emergency_phone=?, email=?, opd_hours=?, sunday_hours=?
               WHERE id=?""",
            fields + (existing["id"],),
        )
    else:
        db.execute(
            """INSERT INTO hospital_info
               (name, tagline, address, phone, emergency_phone, email, opd_hours, sunday_hours)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            fields,
        )
    return jsonify(db.query_one("SELECT * FROM hospital_info ORDER BY id ASC LIMIT 1"))


# --- Admin: Specializations CRUD ---

@app.post("/api/admin/specializations")
@admin_required
def api_admin_spec_create(_admin):
    name = (request.form.get("name") or "").strip()
    description = (request.form.get("description") or "").strip()
    if not name or not description:
        return jsonify({"error": "Specialization name and description are required."}), 400
    if db.query_one("SELECT id FROM specializations WHERE LOWER(name) = ?", (name.lower(),)):
        return jsonify({"error": "A specialization with this name already exists."}), 409
    try:
        img_url = save_uploaded_image(request.files.get("image"), "specializations") or "/assets/hero-banner.jpg"
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    slug = slugify(name)
    sid = db.execute(
        "INSERT INTO specializations (name, slug, description, image_url) VALUES (?, ?, ?, ?)",
        (name, slug, description, img_url),
    )
    return jsonify(db.query_one("SELECT * FROM specializations WHERE id = ?", (sid,))), 201


@app.put("/api/admin/specializations/<int:spec_id>")
@admin_required
def api_admin_spec_update(_admin, spec_id: int):
    existing = db.query_one("SELECT * FROM specializations WHERE id = ?", (spec_id,))
    if not existing:
        return jsonify({"error": "Specialization not found."}), 404
    name = (request.form.get("name") or existing["name"]).strip()
    description = (request.form.get("description") or existing["description"]).strip()
    try:
        new_img = save_uploaded_image(request.files.get("image"), "specializations")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    img_url = new_img or existing["image_url"]
    db.execute(
        "UPDATE specializations SET name=?, slug=?, description=?, image_url=? WHERE id=?",
        (name, slugify(name), description, img_url, spec_id),
    )
    return jsonify(db.query_one("SELECT * FROM specializations WHERE id = ?", (spec_id,)))


@app.delete("/api/admin/specializations/<int:spec_id>")
@admin_required
def api_admin_spec_delete(_admin, spec_id: int):
    doc_cnt = db.query_one("SELECT COUNT(*) AS c FROM doctors WHERE specialization_id = ?", (spec_id,))["c"]
    apt_cnt = db.query_one("SELECT COUNT(*) AS c FROM appointments WHERE specialization_id = ?", (spec_id,))["c"]
    if doc_cnt > 0 or apt_cnt > 0:
        return jsonify({
            "error": f"Cannot delete specialization linked to {doc_cnt} doctor(s) and {apt_cnt} appointment(s)."
        }), 409
    db.execute("DELETE FROM specializations WHERE id = ?", (spec_id,))
    return jsonify({"ok": True})


# --- Admin: Doctors CRUD ---

@app.post("/api/admin/doctors")
@admin_required
def api_admin_doctor_create(_admin):
    f = request.form
    full_name = (f.get("full_name") or "").strip()
    qualification = (f.get("qualification") or "").strip()
    if not full_name or not qualification:
        return jsonify({"error": "Doctor name and qualification are required."}), 400
    spec_id = int(f.get("specialization_id")) if f.get("specialization_id") else None
    exp = int(f.get("experience_years") or 5)
    fee = float(f.get("consultation_fee") or 500)
    phone = (f.get("phone") or "").strip()
    email = (f.get("email") or "").strip()
    desc = (f.get("description") or "").strip()
    is_feat = 1 if f.get("is_featured", "1") in ("1", "true", "on") else 0
    is_avail = 1 if f.get("is_available", "1") in ("1", "true", "on") else 0
    presence = f.get("hospital_presence") or "Present"

    try:
        photo_url = save_uploaded_image(request.files.get("photo"), "doctors") or "/assets/dr-kavita.svg"
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    code = _next_code("doctors", "doctor_code", "DOC", 100)
    doc_id = db.execute(
        """INSERT INTO doctors
           (doctor_code, full_name, specialization_id, qualification, experience_years,
            consultation_fee, phone, email, description, photo_url, is_available,
            hospital_presence, is_featured)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (code, full_name, spec_id, qualification, exp, fee, phone, email, desc, photo_url, is_avail, presence, is_feat),
    )
    # Seed default Mon-Sat availability
    for day in db.DAYS_OF_WEEK:
        is_w = 0 if day == "Sunday" else 1
        st, et = ("", "") if day == "Sunday" else ("09:00", "13:00")
        sessions = [{"start": st, "end": et}] if is_w else []
        db.execute(
            """INSERT INTO doctor_availability
               (doctor_id, day_of_week, is_working, start_time, end_time, break_start, break_end, sessions_json, slot_duration_min)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (doc_id, day, is_w, st, et, "", "", json.dumps(sessions), 30),
        )
    row = db.query_one(
        """SELECT d.*, s.name AS specialization_name FROM doctors d
           LEFT JOIN specializations s ON s.id = d.specialization_id WHERE d.id = ?""",
        (doc_id,),
    )
    return jsonify(_doctor_row_to_dict(row)), 201


@app.put("/api/admin/doctors/<int:doc_id>")
@admin_required
def api_admin_doctor_update(_admin, doc_id: int):
    existing = db.query_one("SELECT * FROM doctors WHERE id = ?", (doc_id,))
    if not existing:
        return jsonify({"error": "Doctor not found."}), 404
    f = request.form
    try:
        new_photo = save_uploaded_image(request.files.get("photo"), "doctors")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    spec_id = int(f.get("specialization_id")) if f.get("specialization_id") else existing["specialization_id"]
    is_feat = 1 if f.get("is_featured", str(existing["is_featured"])) in ("1", "true", "on") else 0
    is_avail = 1 if f.get("is_available", str(existing["is_available"])) in ("1", "true", "on") else 0
    presence = f.get("hospital_presence") or existing["hospital_presence"]
    db.execute(
        """UPDATE doctors
           SET full_name=?, specialization_id=?, qualification=?, experience_years=?,
               consultation_fee=?, phone=?, email=?, description=?, photo_url=?,
               is_available=?, hospital_presence=?, is_featured=?
           WHERE id=?""",
        (
            (f.get("full_name") or existing["full_name"]).strip(),
            spec_id,
            (f.get("qualification") or existing["qualification"]).strip(),
            int(f.get("experience_years") or existing["experience_years"]),
            float(f.get("consultation_fee") or existing["consultation_fee"]),
            (f.get("phone") if f.get("phone") is not None else existing["phone"]).strip(),
            (f.get("email") if f.get("email") is not None else existing["email"]).strip(),
            (f.get("description") if f.get("description") is not None else existing["description"]).strip(),
            new_photo or existing["photo_url"],
            is_avail,
            presence,
            is_feat,
            doc_id,
        ),
    )
    row = db.query_one(
        """SELECT d.*, s.name AS specialization_name FROM doctors d
           LEFT JOIN specializations s ON s.id = d.specialization_id WHERE d.id = ?""",
        (doc_id,),
    )
    return jsonify(_doctor_row_to_dict(row))


@app.delete("/api/admin/doctors/<int:doc_id>")
@admin_required
def api_admin_doctor_delete(_admin, doc_id: int):
    db.execute("DELETE FROM doctors WHERE id = ?", (doc_id,))
    return jsonify({"ok": True})


# --- Admin: Doctor Availability & Leave ---

@app.put("/api/admin/doctors/<int:doc_id>/availability")
@admin_required
def api_admin_doctor_availability(_admin, doc_id: int):
    if not db.query_one("SELECT id FROM doctors WHERE id = ?", (doc_id,)):
        return jsonify({"error": "Doctor not found."}), 404
    data = request.get_json(silent=True) or {}
    if "is_available" in data or "hospital_presence" in data:
        is_avail = 1 if data.get("is_available", True) else 0
        presence = data.get("hospital_presence", "Present")
        if presence not in ("Present", "Absent", "On Leave"):
            presence = "Present"
        db.execute(
            "UPDATE doctors SET is_available=?, hospital_presence=? WHERE id=?",
            (is_avail, presence, doc_id),
        )

    days = data.get("days") or []
    for item in days:
        day = item.get("day_of_week")
        if day not in db.DAYS_OF_WEEK:
            continue
        is_w = 1 if item.get("is_working") else 0
        st = (item.get("start_time") or "").strip()
        et = (item.get("end_time") or "").strip()
        bs = (item.get("break_start") or "").strip()
        be = (item.get("break_end") or "").strip()
        dur = max(10, int(item.get("slot_duration_min") or 30))
        sessions = item.get("sessions")
        if not isinstance(sessions, list) or not sessions:
            sessions = [{"start": st, "end": et}] if is_w and st and et else []
        existing = db.query_one(
            "SELECT id FROM doctor_availability WHERE doctor_id=? AND day_of_week=?",
            (doc_id, day),
        )
        if existing:
            db.execute(
                """UPDATE doctor_availability
                   SET is_working=?, start_time=?, end_time=?, break_start=?, break_end=?,
                       sessions_json=?, slot_duration_min=?
                   WHERE id=?""",
                (is_w, st, et, bs, be, json.dumps(sessions), dur, existing["id"]),
            )
        else:
            db.execute(
                """INSERT INTO doctor_availability
                   (doctor_id, day_of_week, is_working, start_time, end_time, break_start, break_end, sessions_json, slot_duration_min)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (doc_id, day, is_w, st, et, bs, be, json.dumps(sessions), dur),
            )

    row = db.query_one(
        """SELECT d.*, s.name AS specialization_name FROM doctors d
           LEFT JOIN specializations s ON s.id = d.specialization_id WHERE d.id = ?""",
        (doc_id,),
    )
    return jsonify(_doctor_row_to_dict(row))


@app.post("/api/admin/doctors/<int:doc_id>/leaves")
@admin_required
def api_admin_leave_create(_admin, doc_id: int):
    data = request.get_json(silent=True) or {}
    leave_date = (data.get("leave_date") or "").strip()
    end_date = (data.get("end_date") or leave_date).strip()
    status = data.get("status") or "On Leave"
    reason = (data.get("reason") or "").strip()
    if not leave_date:
        return jsonify({"error": "Leave start date is required."}), 400
    lid = db.execute(
        """INSERT INTO doctor_leave (doctor_id, leave_date, end_date, status, reason)
           VALUES (?, ?, ?, ?, ?)""",
        (doc_id, leave_date, end_date, status, reason),
    )
    return jsonify(db.query_one("SELECT * FROM doctor_leave WHERE id = ?", (lid,))), 201


@app.delete("/api/admin/leaves/<int:leave_id>")
@admin_required
def api_admin_leave_delete(_admin, leave_id: int):
    db.execute("DELETE FROM doctor_leave WHERE id = ?", (leave_id,))
    return jsonify({"ok": True})


# --- Admin: Patients ---

@app.get("/api/admin/patients")
@admin_required
def api_admin_patients(_admin):
    q = (request.args.get("q") or "").strip().lower()
    rows = db.query_all("SELECT * FROM users WHERE role = 'patient' ORDER BY id DESC")
    if q:
        rows = [
            r for r in rows
            if q in (r.get("full_name") or "").lower()
            or q in (r.get("mrn") or "").lower()
            or q in (r.get("email") or "").lower()
            or q in (r.get("phone") or "").lower()
        ]
    return jsonify([public_user(r) for r in rows])


@app.get("/api/admin/patients/<int:patient_id>")
@admin_required
def api_admin_patient_detail(_admin, patient_id: int):
    p = db.query_one("SELECT * FROM users WHERE id = ? AND role = 'patient'", (patient_id,))
    if not p:
        return jsonify({"error": "Patient not found."}), 404
    appts = db.query_all(
        """SELECT a.*, d.full_name AS doctor_name, s.name AS specialization_name
           FROM appointments a
           LEFT JOIN doctors d ON d.id = a.doctor_id
           LEFT JOIN specializations s ON s.id = a.specialization_id
           WHERE a.patient_id = ? ORDER BY a.appointment_date DESC""",
        (patient_id,),
    )
    meds = db.query_all("SELECT * FROM medications WHERE patient_id = ? ORDER BY id DESC", (patient_id,))
    labs = db.query_all("SELECT * FROM lab_reports WHERE patient_id = ? ORDER BY report_date DESC", (patient_id,))
    mreps = db.query_all("SELECT * FROM medical_reports WHERE patient_id = ? ORDER BY report_date DESC", (patient_id,))
    return jsonify({
        "patient": public_user(p),
        "appointments": appts,
        "medications": meds,
        "lab_reports": labs,
        "medical_reports": mreps,
    })


# --- Admin: Appointments ---

@app.get("/api/admin/appointments")
@admin_required
def api_admin_appointments(_admin):
    q = (request.args.get("q") or "").strip().lower()
    doctor_id = request.args.get("doctor_id")
    spec_id = request.args.get("specialization_id")
    apt_date = (request.args.get("date") or "").strip()
    status = (request.args.get("status") or "").strip()

    sql = """
        SELECT a.*, u.full_name AS patient_name, u.mrn AS patient_mrn, u.phone AS patient_phone,
               d.full_name AS doctor_name, s.name AS specialization_name
        FROM appointments a
        LEFT JOIN users u ON u.id = a.patient_id
        LEFT JOIN doctors d ON d.id = a.doctor_id
        LEFT JOIN specializations s ON s.id = a.specialization_id
        WHERE 1=1
    """
    params: list[Any] = []
    if doctor_id:
        sql += " AND a.doctor_id = ?"
        params.append(int(doctor_id))
    if spec_id:
        sql += " AND a.specialization_id = ?"
        params.append(int(spec_id))
    if apt_date:
        sql += " AND a.appointment_date = ?"
        params.append(apt_date)
    if status and status.lower() != "all":
        sql += " AND a.status = ?"
        params.append(status)
    sql += " ORDER BY a.appointment_date DESC, a.id DESC"

    rows = db.query_all(sql, params)
    if q:
        rows = [
            r for r in rows
            if q in (r.get("registration_id") or "").lower()
            or q in (r.get("patient_name") or "").lower()
            or q in (r.get("patient_mrn") or "").lower()
        ]
    for r in rows:
        r["time_label"] = format_time_12h(r.get("appointment_time") or "")
    return jsonify(rows)


@app.put("/api/admin/appointments/<int:apt_id>/status")
@admin_required
def api_admin_appointment_status(_admin, apt_id: int):
    data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    if new_status not in ("Pending", "Confirmed", "Completed", "Cancelled"):
        return jsonify({"error": "Invalid status."}), 400
    db.execute("UPDATE appointments SET status = ? WHERE id = ?", (new_status, apt_id))
    return jsonify(db.query_one("SELECT * FROM appointments WHERE id = ?", (apt_id,)))


# --- Admin: Lab Reports CRUD + PDF Upload ---

@app.get("/api/admin/lab-reports")
@admin_required
def api_admin_lab_reports(_admin):
    q = (request.args.get("q") or "").strip().lower()
    category = (request.args.get("category") or "").strip()
    rep_date = (request.args.get("date") or "").strip()
    sql = """
        SELECT lr.*, u.full_name AS patient_name, u.mrn AS patient_mrn
        FROM lab_reports lr
        LEFT JOIN users u ON u.id = lr.patient_id
        WHERE 1=1
    """
    params: list[Any] = []
    if category and category.lower() != "all":
        sql += " AND lr.test_category = ?"
        params.append(category)
    if rep_date:
        sql += " AND (lr.report_date = ? OR lr.test_date = ?)"
        params.extend([rep_date, rep_date])
    sql += " ORDER BY lr.report_date DESC, lr.id DESC"
    rows = db.query_all(sql, params)
    if q:
        rows = [
            r for r in rows
            if q in (r.get("patient_name") or "").lower()
            or q in (r.get("patient_mrn") or "").lower()
            or q in (r.get("report_id") or "").lower()
            or q in (r.get("test_name") or "").lower()
        ]
    return jsonify(rows)


@app.post("/api/admin/lab-reports")
@admin_required
def api_admin_lab_report_create(_admin):
    f = request.form
    try:
        patient_id = int(f.get("patient_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Please select a valid patient."}), 400
    test_name = (f.get("test_name") or "").strip()
    category = (f.get("test_category") or "Complete Blood Count").strip()
    test_date = (f.get("test_date") or date.today().isoformat()).strip()
    report_date = (f.get("report_date") or date.today().isoformat()).strip()
    if not test_name:
        return jsonify({"error": "Test name is required."}), 400

    try:
        pdf_file, orig_name = save_uploaded_pdf(request.files.get("pdf"), "lab_reports")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    rep_id = _next_code("lab_reports", "report_id", "RPT", 8800)
    pk = db.execute(
        """INSERT INTO lab_reports
           (report_id, patient_id, doctor_id, doctor_name, test_name, test_category,
            test_date, report_date, lab_name, status, result_description, pdf_filename, pdf_original_name)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            rep_id,
            patient_id,
            int(f.get("doctor_id")) if f.get("doctor_id") else None,
            (f.get("doctor_name") or "").strip(),
            test_name,
            category,
            test_date,
            report_date,
            (f.get("lab_name") or "Meridian Central Diagnostic Lab").strip(),
            (f.get("status") or "Ready").strip(),
            (f.get("result_description") or "").strip(),
            pdf_file,
            orig_name,
        ),
    )
    return jsonify(db.query_one("SELECT * FROM lab_reports WHERE id = ?", (pk,))), 201


@app.put("/api/admin/lab-reports/<int:pk>")
@admin_required
def api_admin_lab_report_update(_admin, pk: int):
    existing = db.query_one("SELECT * FROM lab_reports WHERE id = ?", (pk,))
    if not existing:
        return jsonify({"error": "Lab report not found."}), 404
    f = request.form
    try:
        new_pdf, new_orig = save_uploaded_pdf(request.files.get("pdf"), "lab_reports")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    db.execute(
        """UPDATE lab_reports
           SET test_name=?, test_category=?, test_date=?, report_date=?, doctor_name=?,
               lab_name=?, status=?, result_description=?, pdf_filename=?, pdf_original_name=?
           WHERE id=?""",
        (
            (f.get("test_name") or existing["test_name"]).strip(),
            (f.get("test_category") or existing["test_category"]).strip(),
            (f.get("test_date") or existing["test_date"]).strip(),
            (f.get("report_date") or existing["report_date"]).strip(),
            (f.get("doctor_name") if f.get("doctor_name") is not None else existing["doctor_name"]).strip(),
            (f.get("lab_name") or existing["lab_name"]).strip(),
            (f.get("status") or existing["status"]).strip(),
            (f.get("result_description") if f.get("result_description") is not None else existing["result_description"]).strip(),
            new_pdf or existing["pdf_filename"],
            new_orig or existing["pdf_original_name"],
            pk,
        ),
    )
    return jsonify(db.query_one("SELECT * FROM lab_reports WHERE id = ?", (pk,)))


@app.delete("/api/admin/lab-reports/<int:pk>")
@admin_required
def api_admin_lab_report_delete(_admin, pk: int):
    db.execute("DELETE FROM lab_reports WHERE id = ?", (pk,))
    return jsonify({"ok": True})


# --- Admin: Medications CRUD + Medication History ---

@app.get("/api/admin/medications")
@admin_required
def api_admin_medications(_admin):
    q = (request.args.get("q") or "").strip().lower()
    status = (request.args.get("status") or "all").strip()
    sql = """
        SELECT m.*, u.full_name AS patient_name, u.mrn AS patient_mrn
        FROM medications m
        LEFT JOIN users u ON u.id = m.patient_id
        WHERE 1=1
    """
    params: list[Any] = []
    if status.lower() in ("active", "completed"):
        sql += " AND m.status = ?"
        params.append(status.capitalize())
    sql += " ORDER BY m.id DESC"
    rows = db.query_all(sql, params)
    if q:
        rows = [
            r for r in rows
            if q in (r.get("patient_name") or "").lower()
            or q in (r.get("patient_mrn") or "").lower()
            or q in (r.get("medication_name") or "").lower()
        ]
    return jsonify(rows)


@app.post("/api/admin/medications")
@admin_required
def api_admin_medication_create(admin):
    f = request.form
    try:
        patient_id = int(f.get("patient_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Please select a valid patient."}), 400
    med_name = (f.get("medication_name") or "").strip()
    dosage = (f.get("dosage") or "").strip()
    frequency = (f.get("frequency") or "").strip()
    if not med_name or not dosage or not frequency:
        return jsonify({"error": "Medication name, dosage, and frequency are required."}), 400

    num_days = max(1, int(f.get("num_days") or 7))
    start_date = (f.get("start_date") or date.today().isoformat()).strip()
    end_date = (f.get("end_date") or (date.fromisoformat(start_date) + timedelta(days=num_days)).isoformat()).strip()
    status = (f.get("status") or "Active").strip()

    try:
        rx_file, rx_orig = save_uploaded_pdf(request.files.get("pdf"), "prescriptions")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    pk = db.execute(
        """INSERT INTO medications
           (patient_id, doctor_id, doctor_name, medication_name, dosage, frequency,
            num_days, start_date, end_date, instructions, status, prescription_filename, prescription_original_name)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            patient_id,
            int(f.get("doctor_id")) if f.get("doctor_id") else None,
            (f.get("doctor_name") or "").strip(),
            med_name,
            dosage,
            frequency,
            num_days,
            start_date,
            end_date,
            (f.get("instructions") or "").strip(),
            status,
            rx_file,
            rx_orig,
        ),
    )
    db.execute(
        "INSERT INTO medication_history (medication_id, patient_id, action, details, changed_by) VALUES (?, ?, ?, ?, ?)",
        (pk, patient_id, "Added", f"{med_name} ({dosage}, {frequency}) for {num_days} days", admin["full_name"]),
    )
    return jsonify(db.query_one("SELECT * FROM medications WHERE id = ?", (pk,))), 201


@app.put("/api/admin/medications/<int:pk>")
@admin_required
def api_admin_medication_update(admin, pk: int):
    existing = db.query_one("SELECT * FROM medications WHERE id = ?", (pk,))
    if not existing:
        return jsonify({"error": "Medication record not found."}), 404
    f = request.form
    try:
        new_rx, new_orig = save_uploaded_pdf(request.files.get("pdf"), "prescriptions")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    status = (f.get("status") or existing["status"]).strip()
    med_name = (f.get("medication_name") or existing["medication_name"]).strip()
    dosage = (f.get("dosage") or existing["dosage"]).strip()
    freq = (f.get("frequency") or existing["frequency"]).strip()
    num_days = max(1, int(f.get("num_days") or existing["num_days"]))
    db.execute(
        """UPDATE medications
           SET doctor_name=?, medication_name=?, dosage=?, frequency=?, num_days=?,
               start_date=?, end_date=?, instructions=?, status=?,
               prescription_filename=?, prescription_original_name=?
           WHERE id=?""",
        (
            (f.get("doctor_name") if f.get("doctor_name") is not None else existing["doctor_name"]).strip(),
            med_name,
            dosage,
            freq,
            num_days,
            (f.get("start_date") or existing["start_date"]).strip(),
            (f.get("end_date") or existing["end_date"]).strip(),
            (f.get("instructions") if f.get("instructions") is not None else existing["instructions"]).strip(),
            status,
            new_rx or existing["prescription_filename"],
            new_orig or existing["prescription_original_name"],
            pk,
        ),
    )
    db.execute(
        "INSERT INTO medication_history (medication_id, patient_id, action, details, changed_by) VALUES (?, ?, ?, ?, ?)",
        (pk, existing["patient_id"], "Completed" if status == "Completed" else "Updated", f"{med_name} ({dosage}) marked {status}", admin["full_name"]),
    )
    return jsonify(db.query_one("SELECT * FROM medications WHERE id = ?", (pk,)))


@app.delete("/api/admin/medications/<int:pk>")
@admin_required
def api_admin_medication_delete(admin, pk: int):
    existing = db.query_one("SELECT * FROM medications WHERE id = ?", (pk,))
    if existing:
        db.execute(
            "INSERT INTO medication_history (medication_id, patient_id, action, details, changed_by) VALUES (?, ?, ?, ?, ?)",
            (None, existing["patient_id"], "Deleted", f"Removed {existing['medication_name']}", admin["full_name"]),
        )
        db.execute("DELETE FROM medications WHERE id = ?", (pk,))
    return jsonify({"ok": True})


@app.get("/api/admin/medication-history")
@admin_required
def api_admin_med_history(_admin):
    rows = db.query_all(
        """SELECT h.*, u.full_name AS patient_name, u.mrn AS patient_mrn
           FROM medication_history h
           LEFT JOIN users u ON u.id = h.patient_id
           ORDER BY h.id DESC LIMIT 50"""
    )
    return jsonify(rows)


# --- Admin: General Medical Reports ---

@app.get("/api/admin/medical-reports")
@admin_required
def api_admin_medical_reports(_admin):
    rows = db.query_all(
        """SELECT mr.*, u.full_name AS patient_name, u.mrn AS patient_mrn
           FROM medical_reports mr
           LEFT JOIN users u ON u.id = mr.patient_id
           ORDER BY mr.report_date DESC, mr.id DESC"""
    )
    return jsonify(rows)


@app.post("/api/admin/medical-reports")
@admin_required
def api_admin_medical_report_create(_admin):
    f = request.form
    try:
        patient_id = int(f.get("patient_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Please select a valid patient."}), 400
    title = (f.get("title") or "").strip()
    if not title:
        return jsonify({"error": "Report title is required."}), 400
    try:
        pdf_file, orig_name = save_uploaded_pdf(request.files.get("pdf"), "medical_reports")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    rep_id = _next_code("medical_reports", "report_id", "MED", 5000)
    pk = db.execute(
        """INSERT INTO medical_reports
           (report_id, patient_id, doctor_name, title, report_date, description, pdf_filename, pdf_original_name)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            rep_id,
            patient_id,
            (f.get("doctor_name") or "").strip(),
            title,
            (f.get("report_date") or date.today().isoformat()).strip(),
            (f.get("description") or "").strip(),
            pdf_file,
            orig_name,
        ),
    )
    return jsonify(db.query_one("SELECT * FROM medical_reports WHERE id = ?", (pk,))), 201


@app.delete("/api/admin/medical-reports/<int:pk>")
@admin_required
def api_admin_medical_report_delete(_admin, pk: int):
    db.execute("DELETE FROM medical_reports WHERE id = ?", (pk,))
    return jsonify({"ok": True})


if __name__ == "__main__":
    print(f" * Meridian Multispeciality Hospital running with [{ACTIVE_BACKEND.upper()}] backend")
    print(" * Demo Admin   : admin@meridianhospital.org / Admin@123")
    print(" * Demo Patient : ananya@example.com / Patient@123")
    app.run(host="127.0.0.1", port=5000, debug=False)
