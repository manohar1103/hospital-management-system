-- ============================================================================
-- Meridian Multispeciality Hospital — Complete MySQL 8.0+ Database Schema
-- Import via MySQL Workbench, phpMyAdmin, or CLI:
--   mysql -u root -p < schema.mysql.sql
-- The Flask app (app.py / db.py) also auto-creates these tables and seeds
-- default records (including hashed admin/patient accounts) on first startup.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS meridian_hospital
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE meridian_hospital;

-- 1. Hospital Information
CREATE TABLE IF NOT EXISTS hospital_info (
  id INT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(180) NOT NULL,
  tagline VARCHAR(255) DEFAULT 'NABH Accredited Multispeciality Care',
  address VARCHAR(255) NOT NULL,
  phone VARCHAR(60) NOT NULL,
  emergency_phone VARCHAR(60) NOT NULL,
  email VARCHAR(140) NOT NULL,
  opd_hours VARCHAR(120) DEFAULT 'Mon – Sat: 8:00 AM – 8:00 PM',
  sunday_hours VARCHAR(120) DEFAULT 'Sunday OPD: 9:00 AM – 1:00 PM',
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 2. Users (Role-based: admin & patient)
CREATE TABLE IF NOT EXISTS users (
  id INT PRIMARY KEY AUTO_INCREMENT,
  mrn VARCHAR(40) UNIQUE,
  full_name VARCHAR(140) NOT NULL,
  email VARCHAR(160) NOT NULL UNIQUE,
  phone VARCHAR(40) DEFAULT '',
  dob VARCHAR(20) DEFAULT '',
  gender VARCHAR(30) DEFAULT '',
  address VARCHAR(255) DEFAULT '',
  blood_group VARCHAR(10) DEFAULT '',
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('admin', 'patient') NOT NULL DEFAULT 'patient',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 3. Medical Specializations (Displayed on Homepage & Doctors Filter)
CREATE TABLE IF NOT EXISTS specializations (
  id INT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(120) NOT NULL UNIQUE,
  slug VARCHAR(120) NOT NULL UNIQUE,
  description TEXT NOT NULL,
  image_url VARCHAR(255) DEFAULT '',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 4. Doctors
CREATE TABLE IF NOT EXISTS doctors (
  id INT PRIMARY KEY AUTO_INCREMENT,
  doctor_code VARCHAR(30) NOT NULL UNIQUE,
  full_name VARCHAR(140) NOT NULL,
  specialization_id INT NULL,
  qualification VARCHAR(180) NOT NULL,
  experience_years INT NOT NULL DEFAULT 5,
  consultation_fee DECIMAL(10,2) NOT NULL DEFAULT 500.00,
  phone VARCHAR(40) DEFAULT '',
  email VARCHAR(160) DEFAULT '',
  description TEXT,
  photo_url VARCHAR(255) DEFAULT '',
  is_available TINYINT(1) NOT NULL DEFAULT 1,
  hospital_presence ENUM('Present', 'Absent', 'On Leave') NOT NULL DEFAULT 'Present',
  is_featured TINYINT(1) NOT NULL DEFAULT 1,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_doctors_spec
    FOREIGN KEY (specialization_id) REFERENCES specializations(id)
    ON DELETE SET NULL
) ENGINE=InnoDB;

-- 5. Doctor Availability & Timings (Monday - Sunday + Multiple Sessions)
CREATE TABLE IF NOT EXISTS doctor_availability (
  id INT PRIMARY KEY AUTO_INCREMENT,
  doctor_id INT NOT NULL,
  day_of_week ENUM('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday') NOT NULL,
  is_working TINYINT(1) NOT NULL DEFAULT 1,
  start_time VARCHAR(10) DEFAULT '09:00',
  end_time VARCHAR(10) DEFAULT '13:00',
  break_start VARCHAR(10) DEFAULT '',
  break_end VARCHAR(10) DEFAULT '',
  sessions_json TEXT,
  slot_duration_min INT NOT NULL DEFAULT 30,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_doctor_day (doctor_id, day_of_week),
  CONSTRAINT fk_avail_doctor
    FOREIGN KEY (doctor_id) REFERENCES doctors(id)
    ON DELETE CASCADE
) ENGINE=InnoDB;

-- 6. Doctor Leave / Temporary Unavailability Dates
CREATE TABLE IF NOT EXISTS doctor_leave (
  id INT PRIMARY KEY AUTO_INCREMENT,
  doctor_id INT NOT NULL,
  leave_date DATE NOT NULL,
  end_date DATE NULL,
  status ENUM('On Leave', 'Unavailable') NOT NULL DEFAULT 'On Leave',
  reason VARCHAR(255) DEFAULT '',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_leave_doctor
    FOREIGN KEY (doctor_id) REFERENCES doctors(id)
    ON DELETE CASCADE
) ENGINE=InnoDB;

-- 7. Appointments
CREATE TABLE IF NOT EXISTS appointments (
  id INT PRIMARY KEY AUTO_INCREMENT,
  registration_id VARCHAR(40) NOT NULL UNIQUE,
  patient_id INT NOT NULL,
  doctor_id INT NOT NULL,
  specialization_id INT NULL,
  appointment_date DATE NOT NULL,
  appointment_time VARCHAR(15) NOT NULL,
  visit_type VARCHAR(60) DEFAULT 'New Consultation',
  notes TEXT,
  status ENUM('Pending','Confirmed','Completed','Cancelled') NOT NULL DEFAULT 'Pending',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_apt_doctor_date (doctor_id, appointment_date, appointment_time),
  INDEX idx_apt_patient (patient_id),
  CONSTRAINT fk_apt_patient
    FOREIGN KEY (patient_id) REFERENCES users(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_apt_doctor
    FOREIGN KEY (doctor_id) REFERENCES doctors(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_apt_spec
    FOREIGN KEY (specialization_id) REFERENCES specializations(id)
    ON DELETE SET NULL
) ENGINE=InnoDB;

-- 8. Lab Reports (Structured laboratory checkups with PDF)
CREATE TABLE IF NOT EXISTS lab_reports (
  id INT PRIMARY KEY AUTO_INCREMENT,
  report_id VARCHAR(40) NOT NULL UNIQUE,
  patient_id INT NOT NULL,
  doctor_id INT NULL,
  doctor_name VARCHAR(140) DEFAULT '',
  test_name VARCHAR(180) NOT NULL,
  test_category VARCHAR(100) NOT NULL,
  test_date DATE NOT NULL,
  report_date DATE NOT NULL,
  lab_name VARCHAR(160) DEFAULT 'Meridian Central Diagnostic Lab',
  status ENUM('Pending','Processing','Ready','Delivered') NOT NULL DEFAULT 'Ready',
  result_description TEXT,
  pdf_filename VARCHAR(255) DEFAULT '',
  pdf_original_name VARCHAR(255) DEFAULT '',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_lab_patient (patient_id),
  CONSTRAINT fk_lab_patient
    FOREIGN KEY (patient_id) REFERENCES users(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_lab_doctor
    FOREIGN KEY (doctor_id) REFERENCES doctors(id)
    ON DELETE SET NULL
) ENGINE=InnoDB;

-- 9. Medications
CREATE TABLE IF NOT EXISTS medications (
  id INT PRIMARY KEY AUTO_INCREMENT,
  patient_id INT NOT NULL,
  doctor_id INT NULL,
  doctor_name VARCHAR(140) DEFAULT '',
  medication_name VARCHAR(180) NOT NULL,
  dosage VARCHAR(80) NOT NULL,
  frequency VARCHAR(100) NOT NULL,
  num_days INT NOT NULL DEFAULT 7,
  start_date DATE NOT NULL,
  end_date DATE NOT NULL,
  instructions TEXT,
  status ENUM('Active','Completed') NOT NULL DEFAULT 'Active',
  prescription_filename VARCHAR(255) DEFAULT '',
  prescription_original_name VARCHAR(255) DEFAULT '',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_med_patient (patient_id),
  CONSTRAINT fk_med_patient
    FOREIGN KEY (patient_id) REFERENCES users(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_med_doctor
    FOREIGN KEY (doctor_id) REFERENCES doctors(id)
    ON DELETE SET NULL
) ENGINE=InnoDB;

-- 10. Medication History (Audit trail)
CREATE TABLE IF NOT EXISTS medication_history (
  id INT PRIMARY KEY AUTO_INCREMENT,
  medication_id INT NULL,
  patient_id INT NOT NULL,
  action VARCHAR(40) NOT NULL,
  details TEXT,
  changed_by VARCHAR(140) DEFAULT 'Admin',
  changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_medhist_med
    FOREIGN KEY (medication_id) REFERENCES medications(id)
    ON DELETE SET NULL,
  CONSTRAINT fk_medhist_patient
    FOREIGN KEY (patient_id) REFERENCES users(id)
    ON DELETE CASCADE
) ENGINE=InnoDB;

-- 11. General Medical Reports (Distinct from Laboratory Checkups)
CREATE TABLE IF NOT EXISTS medical_reports (
  id INT PRIMARY KEY AUTO_INCREMENT,
  report_id VARCHAR(40) NOT NULL UNIQUE,
  patient_id INT NOT NULL,
  doctor_name VARCHAR(140) DEFAULT '',
  title VARCHAR(180) NOT NULL,
  report_date DATE NOT NULL,
  description TEXT,
  pdf_filename VARCHAR(255) DEFAULT '',
  pdf_original_name VARCHAR(255) DEFAULT '',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_medrep_patient (patient_id),
  CONSTRAINT fk_medrep_patient
    FOREIGN KEY (patient_id) REFERENCES users(id)
    ON DELETE CASCADE
) ENGINE=InnoDB;
