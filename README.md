# Meridian Multispeciality Hospital — Management Portal

A full-stack hospital management web application built with **HTML/CSS/JavaScript**, **Python (Flask)**, and **MySQL** (with automatic local **SQLite** fallback when MySQL is not running).

## Features

- **Compact Header & Single-Line Horizontal Navigation Bar**: `HOME | DOCTORS | APPOINTMENT | MY REPORTS | LOGIN | REGISTER | ADMIN` (responsive hamburger menu on mobile).
- **Homepage — Our Medical Specializations**: Dynamic specialization cards (including Cardiology & Physiotherapy) linking directly to `/doctors?specialization=...` with automatic filtering.
- **Doctor Directory (`/doctors`)**: Searchable & specialization-filterable directory displaying photos, qualifications, experience, consultation fees, availability, hospital presence, and Mon–Sun schedules.
- **Real-Time Appointment Booking (`/appointment`)**: Slot picker powered by `doctor_availability`, `doctor_leave`, break timings, and active bookings — prevents double booking and bookings outside working hours.
- **Admin Dashboard (`/admin`)**: Sidebar-organized 10-section panel for Dashboard Overview (stats & charts), Manage Doctors, Doctor Availability & Timings (with leave dates and separate presence vs availability), Manage Patients, Manage Appointments, Manage Lab Reports (PDF uploads), Manage Medications (with history audit), Manage Specializations, and Manage Hospital Info.
- **Patient Dashboard (`/patient`)**: Sidebar-organized 8-section portal with My Appointments, My Medications (with prescription PDF download), My Lab Checkups (categorized PDF reports), My Medical Reports, and Profile.
- **Security**: Werkzeug password hashing, role-based session authentication, parameterized SQL queries, validated PDF/image uploads, and strict per-patient authorization checks (`403` on cross-patient access).

## Quick Start (VS Code)

```bash
python -m venv .venv
.venv\Scripts\activate      # Windows (or source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000**

### MySQL Setup (Optional)

1. Import [schema.mysql.sql](schema.mysql.sql) into MySQL 8.0+.
2. Copy `.env.example` to `.env` and fill in `DB_HOST`, `DB_USER`, `DB_PASSWORD`, and `DB_NAME`.
3. Restart `python app.py` — the app connects directly to MySQL (otherwise it automatically uses local SQLite at `data/meridian_hospital.db`).

### Seeded Demo Accounts

| Role | Email | Password |
| --- | --- | --- |
| Admin | `admin@meridianhospital.org` | `Admin@123` |
| Patient | `ananya@example.com` | `Patient@123` |
| Patient | `vikram@example.com` | `Patient@123` |
