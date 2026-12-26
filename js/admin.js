/* ==========================================================================
   Meridian Multispeciality Hospital — Complete Admin Dashboard Controller
   ========================================================================== */

(async function () {
  "use strict";
  const { api, esc, toast, formatTime12h } = window.Meridian;
  await window.Meridian.ready;

  const user = window.Meridian.user;
  if (!user || user.role !== "admin") {
    document.getElementById("admin-auth-gate").style.display = "block";
    return;
  }

  document.getElementById("admin-shell").style.display = "grid";
  document.getElementById("adm-user-name").textContent = user.full_name;

  const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const LAB_CATEGORIES = [
    "Complete Blood Count", "Blood Sugar", "Lipid Profile", "Thyroid Function Test",
    "Liver Function Test", "Kidney Function Test", "Urine Test", "Vitamin D Test"
  ];

  let cacheSpecs = [];
  let cacheDoctors = [];
  let cachePatients = [];

  /* Modal Helpers */
  const modalBg = document.getElementById("adm-modal-bg");
  const modalDlg = document.getElementById("adm-modal-dialog");
  const modalTitle = document.getElementById("adm-modal-title");
  const modalBody = document.getElementById("adm-modal-body");
  const modalFoot = document.getElementById("adm-modal-foot");

  function openModal(title, bodyHtml, footHtml, wide) {
    modalTitle.textContent = title;
    modalBody.innerHTML = bodyHtml;
    modalFoot.innerHTML = footHtml || '<button type="button" class="btn btn-outline btn-sm" id="modal-cancel-btn">Close</button>';
    modalDlg.classList.toggle("wide", Boolean(wide));
    modalBg.classList.add("open");
    const cb = document.getElementById("modal-cancel-btn");
    if (cb) cb.onclick = closeModal;
  }
  function closeModal() { modalBg.classList.remove("open"); }
  document.getElementById("adm-modal-close").addEventListener("click", closeModal);
  modalBg.addEventListener("click", (e) => { if (e.target === modalBg) closeModal(); });

  function badge(s) {
    if (["Confirmed", "Completed", "Ready", "Delivered", "Present", "Active"].includes(s)) return `<span class="badge badge-success">${esc(s)}</span>`;
    if (["Pending", "Processing", "On Leave"].includes(s)) return `<span class="badge badge-pending">${esc(s)}</span>`;
    return `<span class="badge badge-danger">${esc(s)}</span>`;
  }

  /* Sidebar Navigation */
  function showSection(id) {
    document.querySelectorAll("#admin-shell .dash-section").forEach((el) => el.classList.remove("active"));
    const target = document.getElementById("sec-" + id);
    if (target) target.classList.add("active");
    document.querySelectorAll("#admin-nav button[data-section]").forEach((b) => b.classList.toggle("active", b.dataset.section === id));
    window.history.replaceState({}, "", `#${id}`);
  }
  document.querySelectorAll("#admin-nav button[data-section]").forEach((btn) => {
    btn.addEventListener("click", () => showSection(btn.dataset.section));
  });
  document.getElementById("adm-logout-btn").addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  });

  /* Shared Cache Refresh */
  async function refreshLookups() {
    const [specs, docs, pts] = await Promise.all([
      api("/api/specializations"),
      api("/api/doctors"),
      api("/api/admin/patients")
    ]);
    cacheSpecs = specs;
    cacheDoctors = docs;
    cachePatients = pts;

    const docSel = document.getElementById("apt-f-doc");
    docSel.innerHTML = `<option value="">All Doctors</option>` + docs.map((d) => `<option value="${d.id}">${esc(d.full_name)}</option>`).join("");
    const specSel = document.getElementById("apt-f-spec");
    specSel.innerHTML = `<option value="">All Specializations</option>` + specs.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("");
  }

  /* 1. Overview */
  async function loadOverview() {
    const ov = await api("/api/admin/overview");
    document.getElementById("adm-db-badge").textContent = `Backend: ${ov.database_backend.toUpperCase()}`;
    document.getElementById("ov-backend-pill").textContent = `Live DB: ${ov.database_backend.toUpperCase()}`;
    document.getElementById("ov-stats").innerHTML = `
      <div class="stat-card"><div class="stat-label">Registered Patients</div><div class="stat-value">${ov.total_patients}</div></div>
      <div class="stat-card"><div class="stat-label">Total Doctors</div><div class="stat-value">${ov.total_doctors}</div></div>
      <div class="stat-card" style="border-top-color:var(--green-700);"><div class="stat-label">Available Doctors</div><div class="stat-value">${ov.available_doctors}</div></div>
      <div class="stat-card" style="border-top-color:var(--teal-600);"><div class="stat-label">Present in Hospital</div><div class="stat-value">${ov.present_doctors}</div></div>
      <div class="stat-card"><div class="stat-label">Total Appointments</div><div class="stat-value">${ov.total_appointments}</div></div>
      <div class="stat-card" style="border-top-color:var(--blue-500);"><div class="stat-label">Today's Appointments</div><div class="stat-value">${ov.today_appointments}</div></div>
      <div class="stat-card" style="border-top-color:var(--amber-700);"><div class="stat-label">Pending Appointments</div><div class="stat-value">${ov.pending_appointments}</div></div>
      <div class="stat-card" style="border-top-color:var(--green-700);"><div class="stat-label">Completed</div><div class="stat-value">${ov.completed_appointments}</div></div>
      <div class="stat-card" style="border-top-color:var(--teal-600);"><div class="stat-label">Lab Reports Uploaded</div><div class="stat-value">${ov.total_lab_reports}</div></div>`;

    const maxSpec = Math.max(1, ...ov.appointments_by_specialization.map((x) => x.count));
    document.getElementById("chart-by-spec").innerHTML = ov.appointments_by_specialization.map((x) => `
      <div class="bar-row"><span>${esc(x.label)}</span><div class="bar-track"><div class="bar-fill" style="width:${(x.count / maxSpec) * 100}%"></div></div><strong>${x.count}</strong></div>`).join("") || '<span class="form-hint">No appointments yet.</span>';

    const statusData = [
      { label: "Pending", count: ov.pending_appointments, color: "#b7791f" },
      { label: "Confirmed", count: ov.confirmed_appointments, color: "#0b5ea8" },
      { label: "Completed", count: ov.completed_appointments, color: "#166534" },
      { label: "Cancelled", count: ov.cancelled_appointments, color: "#c02e2e" }
    ];
    const maxSt = Math.max(1, ...statusData.map((x) => x.count));
    document.getElementById("chart-by-status").innerHTML = statusData.map((x) => `
      <div class="bar-row"><span>${x.label}</span><div class="bar-track"><div class="bar-fill" style="width:${(x.count / maxSt) * 100}%; background:${x.color};"></div></div><strong>${x.count}</strong></div>`).join("");

    document.getElementById("ov-recent-appts").innerHTML = ov.recent_appointments.map((a) => `
      <tr>
        <td><strong>${esc(a.registration_id)}</strong></td>
        <td>${esc(a.patient_name)}</td>
        <td>${esc(a.doctor_name)}</td>
        <td>${esc(a.specialization_name)}</td>
        <td>${esc(a.appointment_date)} &middot; ${esc(a.time_label)}</td>
        <td>${badge(a.status)}</td>
      </tr>`).join("") || '<tr><td colspan="6" class="form-hint" style="text-align:center;">No appointments yet.</td></tr>';
  }

  /* 2. Manage Doctors */
  function renderDoctors() {
    document.getElementById("adm-doctors-tbody").innerHTML = cacheDoctors.map((d) => `
      <tr>
        <td><img src="${esc(d.photo_url || '/assets/dr-kavita.svg')}" class="thumb-sm" alt=""></td>
        <td><strong>${esc(d.full_name)}</strong><div class="form-hint">${esc(d.doctor_code)}</div></td>
        <td>${esc(d.specialization_name || 'Unassigned')}</td>
        <td>${esc(d.qualification)}<div class="form-hint">${d.experience_years} yrs exp</div></td>
        <td>&#8377;${Number(d.consultation_fee).toFixed(0)}</td>
        <td>${d.is_available ? '<span class="badge badge-success">Available</span>' : '<span class="badge badge-danger">Unavailable</span>'}</td>
        <td>${badge(d.hospital_presence)}</td>
        <td style="white-space:nowrap;">
          <button type="button" class="btn btn-outline btn-sm" data-edit-doc="${d.id}">Edit</button>
          <button type="button" class="btn btn-danger btn-sm" data-del-doc="${d.id}">Delete</button>
        </td>
      </tr>`).join("");

    document.querySelectorAll("[data-edit-doc]").forEach((b) => b.onclick = () => openDoctorForm(cacheDoctors.find((x) => x.id === Number(b.dataset.editDoc))));
    document.querySelectorAll("[data-del-doc]").forEach((b) => b.onclick = async () => {
      if (!confirm("Delete this doctor and their schedules?")) return;
      await api(`/api/admin/doctors/${b.dataset.delDoc}`, { method: "DELETE" });
      toast("Doctor deleted.");
      await reloadAll();
    });
  }

  function openDoctorForm(doc) {
    const isEdit = Boolean(doc);
    const specOpts = cacheSpecs.map((s) => `<option value="${s.id}" ${doc && doc.specialization_id === s.id ? 'selected' : ''}>${esc(s.name)}</option>`).join("");
    openModal(
      isEdit ? `Edit Doctor — ${doc.full_name}` : "Add New Doctor",
      `<form id="doc-modal-form" class="form-grid">
        <div class="form-group"><label class="form-label">Full Name</label><input name="full_name" class="form-control" value="${esc(doc ? doc.full_name : '')}" required></div>
        <div class="form-group"><label class="form-label">Specialization</label><select name="specialization_id" class="form-control">${specOpts}</select></div>
        <div class="form-group"><label class="form-label">Qualification</label><input name="qualification" class="form-control" value="${esc(doc ? doc.qualification : '')}" placeholder="e.g., MD, DM (Cardiology)" required></div>
        <div class="form-group"><label class="form-label">Experience (Years)</label><input name="experience_years" type="number" class="form-control" value="${doc ? doc.experience_years : 5}" min="0" required></div>
        <div class="form-group"><label class="form-label">Consultation Fee (₹)</label><input name="consultation_fee" type="number" class="form-control" value="${doc ? doc.consultation_fee : 600}" min="0" required></div>
        <div class="form-group"><label class="form-label">Phone</label><input name="phone" class="form-control" value="${esc(doc ? doc.phone : '')}"></div>
        <div class="form-group"><label class="form-label">Email</label><input name="email" type="email" class="form-control" value="${esc(doc ? doc.email : '')}"></div>
        <div class="form-group"><label class="form-label">Hospital Presence</label>
          <select name="hospital_presence" class="form-control">
            <option ${doc && doc.hospital_presence === 'Present' ? 'selected' : ''}>Present</option>
            <option ${doc && doc.hospital_presence === 'Absent' ? 'selected' : ''}>Absent</option>
            <option ${doc && doc.hospital_presence === 'On Leave' ? 'selected' : ''}>On Leave</option>
          </select>
        </div>
        <div class="form-group full"><label class="form-label">Professional Description</label><textarea name="description" class="form-control">${esc(doc ? doc.description : '')}</textarea></div>
        <div class="form-group"><label class="form-label">Doctor Photo (JPG/PNG/WEBP)</label><input name="photo" type="file" accept="image/*" class="form-control"></div>
        <div class="form-group" style="justify-content:center; gap:8px;">
          <label><input type="checkbox" name="is_available" ${!doc || doc.is_available ? 'checked' : ''}> Available for appointments</label>
          <label><input type="checkbox" name="is_featured" ${!doc || doc.is_featured ? 'checked' : ''}> Feature on homepage</label>
        </div>
      </form>`,
      `<button type="button" class="btn btn-outline btn-sm" id="modal-cancel-btn">Cancel</button>
       <button type="button" class="btn btn-primary btn-sm" id="modal-save-doc">${isEdit ? 'Save Changes' : 'Add Doctor'}</button>`
    );
    document.getElementById("modal-save-doc").onclick = async () => {
      const form = document.getElementById("doc-modal-form");
      if (!form.reportValidity()) return;
      const fd = new FormData(form);
      fd.set("is_available", form.is_available.checked ? "1" : "0");
      fd.set("is_featured", form.is_featured.checked ? "1" : "0");
      try {
        await api(isEdit ? `/api/admin/doctors/${doc.id}` : "/api/admin/doctors", { method: isEdit ? "PUT" : "POST", body: fd });
        closeModal();
        toast(isEdit ? "Doctor updated." : "Doctor added.");
        await reloadAll();
      } catch (e) { toast(e.message, true); }
    };
  }
  document.getElementById("btn-add-doctor").onclick = () => openDoctorForm(null);

  /* 3. Doctor Availability & Timings */
  function renderAvailability() {
    document.getElementById("adm-avail-tbody").innerHTML = cacheDoctors.map((d) => {
      const workDays = (d.availability || []).filter((a) => a.is_working);
      const daySummary = workDays.map((a) => a.day_of_week.slice(0, 3)).join(", ") || "None";
      const first = workDays[0];
      const hrs = first ? `${formatTime12h(first.start_time)} – ${formatTime12h(first.end_time)}` : "Unavailable";
      const brk = first && first.break_start && first.break_end ? `${formatTime12h(first.break_start)} – ${formatTime12h(first.break_end)}` : "None";
      return `
        <tr>
          <td><strong>${esc(d.doctor_code)}</strong></td>
          <td>${esc(d.full_name)}</td>
          <td>${esc(d.specialization_name || '')}</td>
          <td>${esc(daySummary)}</td>
          <td style="white-space:nowrap;">${esc(hrs)}</td>
          <td style="white-space:nowrap;">${esc(brk)}</td>
          <td>${d.is_available ? '<span class="badge badge-success">Available</span>' : '<span class="badge badge-danger">Unavailable</span>'}</td>
          <td>${badge(d.hospital_presence)}</td>
          <td><button type="button" class="btn btn-primary btn-sm" data-edit-avail="${d.id}">Edit Schedule</button></td>
        </tr>`;
    }).join("");

    document.querySelectorAll("[data-edit-avail]").forEach((b) => {
      b.onclick = () => openAvailabilityModal(cacheDoctors.find((x) => x.id === Number(b.dataset.editAvail)));
    });
  }

  function openAvailabilityModal(doc) {
    const byDay = {};
    (doc.availability || []).forEach((a) => { byDay[a.day_of_week] = a; });

    const rowsHtml = DAYS.map((day) => {
      const a = byDay[day] || { is_working: false, start_time: "09:00", end_time: "13:00", break_start: "", break_end: "", slot_duration_min: 30 };
      const s2 = (a.sessions && a.sessions[1]) ? `${a.sessions[1].start}-${a.sessions[1].end}` : "";
      return `
        <div class="sched-row" data-day="${day}">
          <strong>${day}</strong>
          <label><input type="checkbox" class="sc-work" ${a.is_working ? 'checked' : ''}> Open</label>
          <input type="time" class="form-control sc-start" value="${esc(a.start_time || '')}" style="padding:4px 6px;">
          <input type="time" class="form-control sc-end" value="${esc(a.end_time || '')}" style="padding:4px 6px;">
          <input type="time" class="form-control sc-bstart" value="${esc(a.break_start || '')}" style="padding:4px 6px;" title="Break Start">
          <input type="time" class="form-control sc-bend" value="${esc(a.break_end || '')}" style="padding:4px 6px;" title="Break End">
          <input type="number" class="form-control sc-dur" value="${a.slot_duration_min || 30}" min="10" max="120" style="padding:4px 6px;" title="Slot mins">
        </div>`;
    }).join("");

    const leavesHtml = (doc.leaves || []).map((lv) => `
      <div style="display:flex; justify-content:space-between; align-items:center; padding:6px 10px; background:var(--slate-50); border:1px solid var(--slate-200); border-radius:4px; font-size:0.81rem; margin-bottom:6px;">
        <span><strong>${esc(lv.leave_date)}${lv.end_date && lv.end_date !== lv.leave_date ? ' → ' + esc(lv.end_date) : ''}</strong> · ${esc(lv.status)} — ${esc(lv.reason || 'No reason')}</span>
        <button type="button" class="btn btn-danger btn-sm" data-del-leave="${lv.id}">Remove</button>
      </div>`).join("") || '<span class="form-hint">No temporary unavailability dates scheduled.</span>';

    openModal(
      `Edit Schedule — ${doc.full_name} (${doc.specialization_name || ''})`,
      `<div class="form-grid" style="margin-bottom:14px; padding-bottom:12px; border-bottom:1px solid var(--slate-200);">
        <div class="form-group"><label class="form-label">Appointment Availability (Booking Open?)</label>
          <select id="sc-is-avail" class="form-control"><option value="1" ${doc.is_available ? 'selected' : ''}>Available</option><option value="0" ${!doc.is_available ? 'selected' : ''}>Unavailable</option></select>
        </div>
        <div class="form-group"><label class="form-label">Hospital Presence (Live Status)</label>
          <select id="sc-presence" class="form-control">
            <option ${doc.hospital_presence === 'Present' ? 'selected' : ''}>Present</option>
            <option ${doc.hospital_presence === 'Absent' ? 'selected' : ''}>Absent</option>
            <option ${doc.hospital_presence === 'On Leave' ? 'selected' : ''}>On Leave</option>
          </select>
        </div>
      </div>
      <div class="sched-row hdr"><span>Day</span><span>Status</span><span>Start</span><span>End</span><span>Break Start</span><span>Break End</span><span>Slot(m)</span></div>
      <div id="sched-matrix">${rowsHtml}</div>
      <div style="margin-top:18px; padding-top:14px; border-top:1px solid var(--slate-200);">
        <h4 style="margin:0 0 8px; font-size:0.9rem; color:var(--blue-900);">Temporary Unavailability / Leave Dates</h4>
        <div id="leaves-list" style="margin-bottom:10px;">${leavesHtml}</div>
        <div style="display:grid; grid-template-columns:1fr 1fr 1fr 1.4fr auto; gap:8px; align-items:end;">
          <div><label class="form-label">From</label><input type="date" id="lv-start" class="form-control" style="padding:5px 7px;"></div>
          <div><label class="form-label">To</label><input type="date" id="lv-end" class="form-control" style="padding:5px 7px;"></div>
          <div><label class="form-label">Status</label><select id="lv-status" class="form-control" style="padding:5px 7px;"><option>On Leave</option><option>Unavailable</option></select></div>
          <div><label class="form-label">Reason</label><input type="text" id="lv-reason" class="form-control" placeholder="Conference, leave..." style="padding:5px 7px;"></div>
          <button type="button" class="btn btn-outline btn-sm" id="lv-add-btn">Add Leave</button>
        </div>
      </div>`,
      `<button type="button" class="btn btn-outline btn-sm" id="modal-cancel-btn">Cancel</button>
       <button type="button" class="btn btn-primary btn-sm" id="modal-save-sched">Save Schedule</button>`,
      true
    );

    document.querySelectorAll("[data-del-leave]").forEach((btn) => {
      btn.onclick = async () => {
        await api(`/api/admin/leaves/${btn.dataset.delLeave}`, { method: "DELETE" });
        toast("Leave removed.");
        await reloadAll();
        openAvailabilityModal(cacheDoctors.find((x) => x.id === doc.id));
      };
    });

    document.getElementById("lv-add-btn").onclick = async () => {
      const ld = document.getElementById("lv-start").value;
      if (!ld) { toast("Choose a leave date.", true); return; }
      await api(`/api/admin/doctors/${doc.id}/leaves`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          leave_date: ld,
          end_date: document.getElementById("lv-end").value || ld,
          status: document.getElementById("lv-status").value,
          reason: document.getElementById("lv-reason").value.trim()
        })
      });
      toast("Leave date saved.");
      await reloadAll();
      openAvailabilityModal(cacheDoctors.find((x) => x.id === doc.id));
    };

    document.getElementById("modal-save-sched").onclick = async () => {
      const daysPayload = Array.from(document.querySelectorAll("#sched-matrix .sched-row")).map((row) => {
        const is_working = row.querySelector(".sc-work").checked;
        const start_time = row.querySelector(".sc-start").value;
        const end_time = row.querySelector(".sc-end").value;
        return {
          day_of_week: row.dataset.day,
          is_working,
          start_time,
          end_time,
          break_start: row.querySelector(".sc-bstart").value,
          break_end: row.querySelector(".sc-bend").value,
          slot_duration_min: Number(row.querySelector(".sc-dur").value) || 30,
          sessions: is_working && start_time && end_time ? [{ start: start_time, end: end_time }] : []
        };
      });
      await api(`/api/admin/doctors/${doc.id}/availability`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          is_available: document.getElementById("sc-is-avail").value === "1",
          hospital_presence: document.getElementById("sc-presence").value,
          days: daysPayload
        })
      });
      closeModal();
      toast("Doctor schedule & presence updated!");
      await reloadAll();
    };
  }

  /* 4. Manage Patients */
  async function loadPatients() {
    const q = document.getElementById("adm-patient-search").value.trim();
    const list = await api(`/api/admin/patients${q ? '?q=' + encodeURIComponent(q) : ''}`);
    document.getElementById("adm-patients-tbody").innerHTML = list.map((p) => `
      <tr>
        <td><strong>${esc(p.mrn)}</strong></td>
        <td>${esc(p.full_name)}</td>
        <td>${esc(p.email)}</td>
        <td>${esc(p.phone || '—')}</td>
        <td>${esc(p.gender || '—')} ${p.blood_group ? '&middot; ' + esc(p.blood_group) : ''}</td>
        <td><button type="button" class="btn btn-outline btn-sm" data-view-pt="${p.id}">View Record</button></td>
      </tr>`).join("") || '<tr><td colspan="6" class="form-hint" style="text-align:center;">No patients found.</td></tr>';

    document.querySelectorAll("[data-view-pt]").forEach((b) => b.onclick = async () => {
      const det = await api(`/api/admin/patients/${b.dataset.viewPt}`);
      const p = det.patient;
      openModal(
        `Patient Record — ${p.full_name} (${p.mrn})`,
        `<div class="form-grid" style="margin-bottom:14px; font-size:0.84rem;">
          <div><strong>Email:</strong> ${esc(p.email)}</div><div><strong>Phone:</strong> ${esc(p.phone)}</div>
          <div><strong>DOB:</strong> ${esc(p.dob || '—')}</div><div><strong>Blood Group:</strong> ${esc(p.blood_group || '—')}</div>
          <div style="grid-column:1/-1;"><strong>Address:</strong> ${esc(p.address || '—')}</div>
        </div>
        <h4 style="margin:10px 0 6px; font-size:0.9rem;">Appointments (${det.appointments.length})</h4>
        <div class="table-wrap"><table class="data-table"><tbody>${det.appointments.map((a) => `<tr><td>${esc(a.registration_id)}</td><td>${esc(a.doctor_name)}</td><td>${esc(a.appointment_date)}</td><td>${badge(a.status)}</td></tr>`).join("") || '<tr><td class="form-hint">None</td></tr>'}</tbody></table></div>
        <h4 style="margin:12px 0 6px; font-size:0.9rem;">Medications (${det.medications.length})</h4>
        <div class="table-wrap"><table class="data-table"><tbody>${det.medications.map((m) => `<tr><td><strong>${esc(m.medication_name)}</strong></td><td>${esc(m.dosage)}</td><td>${esc(m.frequency)}</td><td>${badge(m.status)}</td></tr>`).join("") || '<tr><td class="form-hint">None</td></tr>'}</tbody></table></div>
        <h4 style="margin:12px 0 6px; font-size:0.9rem;">Lab Reports (${det.lab_reports.length})</h4>
        <div class="table-wrap"><table class="data-table"><tbody>${det.lab_reports.map((r) => `<tr><td>${esc(r.report_id)}</td><td>${esc(r.test_name)}</td><td>${esc(r.report_date)}</td><td>${badge(r.status)}</td></tr>`).join("") || '<tr><td class="form-hint">None</td></tr>'}</tbody></table></div>`,
        null, true
      );
    });
  }
  document.getElementById("adm-patient-search").addEventListener("input", loadPatients);

  /* 5. Manage Appointments */
  async function loadAppointments() {
    const qs = new URLSearchParams();
    const q = document.getElementById("apt-f-q").value.trim();
    const d = document.getElementById("apt-f-doc").value;
    const s = document.getElementById("apt-f-spec").value;
    const dt = document.getElementById("apt-f-date").value;
    const st = document.getElementById("apt-f-status").value;
    if (q) qs.set("q", q);
    if (d) qs.set("doctor_id", d);
    if (s) qs.set("specialization_id", s);
    if (dt) qs.set("date", dt);
    if (st) qs.set("status", st);

    const rows = await api(`/api/admin/appointments?${qs.toString()}`);
    document.getElementById("adm-appts-tbody").innerHTML = rows.map((a) => `
      <tr>
        <td><strong>${esc(a.registration_id)}</strong></td>
        <td>${esc(a.patient_name)}<div class="form-hint">${esc(a.patient_mrn || '')}</div></td>
        <td>${esc(a.doctor_name)}</td>
        <td>${esc(a.specialization_name)}</td>
        <td style="white-space:nowrap;">${esc(a.appointment_date)}<div class="form-hint">${esc(a.time_label)}</div></td>
        <td>${badge(a.status)}</td>
        <td style="white-space:nowrap;">
          ${a.status !== 'Confirmed' ? `<button type="button" class="btn btn-outline btn-sm" data-apt-st="${a.id}:Confirmed">Confirm</button>` : ''}
          ${a.status !== 'Completed' ? `<button type="button" class="btn btn-success btn-sm" data-apt-st="${a.id}:Completed">Complete</button>` : ''}
          ${a.status !== 'Cancelled' ? `<button type="button" class="btn btn-danger btn-sm" data-apt-st="${a.id}:Cancelled">Cancel</button>` : ''}
        </td>
      </tr>`).join("") || '<tr><td colspan="7" class="form-hint" style="text-align:center;">No appointments match these filters.</td></tr>';

    document.querySelectorAll("[data-apt-st]").forEach((b) => b.onclick = async () => {
      const [id, status] = b.dataset.aptSt.split(":");
      await api(`/api/admin/appointments/${id}/status`, {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status })
      });
      toast(`Appointment marked ${status}.`);
      await Promise.all([loadAppointments(), loadOverview()]);
    });
  }
  ["apt-f-q", "apt-f-doc", "apt-f-spec", "apt-f-date", "apt-f-status"].forEach((id) => {
    document.getElementById(id).addEventListener("input", loadAppointments);
    document.getElementById(id).addEventListener("change", loadAppointments);
  });
  document.getElementById("apt-f-reset").onclick = () => {
    ["apt-f-q", "apt-f-doc", "apt-f-spec", "apt-f-date"].forEach((id) => { document.getElementById(id).value = ""; });
    document.getElementById("apt-f-status").value = "all";
    loadAppointments();
  };

  /* 6. Manage Lab Reports */
  async function loadLabReports() {
    const qs = new URLSearchParams();
    if (document.getElementById("lab-f-q").value.trim()) qs.set("q", document.getElementById("lab-f-q").value.trim());
    if (document.getElementById("lab-f-cat").value) qs.set("category", document.getElementById("lab-f-cat").value);
    if (document.getElementById("lab-f-date").value) qs.set("date", document.getElementById("lab-f-date").value);
    const rows = await api(`/api/admin/lab-reports?${qs.toString()}`);

    document.getElementById("adm-labs-tbody").innerHTML = rows.map((r) => `
      <tr>
        <td><strong>${esc(r.report_id)}</strong></td>
        <td>${esc(r.patient_name)}<div class="form-hint">${esc(r.patient_mrn || '')}</div></td>
        <td><strong>${esc(r.test_name)}</strong><div class="form-hint">${esc(r.test_category)}</div></td>
        <td style="white-space:nowrap;">T: ${esc(r.test_date)}<div class="form-hint">R: ${esc(r.report_date)}</div></td>
        <td>${esc(r.doctor_name)}<div class="form-hint">${esc(r.lab_name)}</div></td>
        <td>${badge(r.status)}</td>
        <td>${r.pdf_filename ? `<a class="btn btn-outline btn-sm" target="_blank" href="/files/lab-report/${r.id}">View PDF</a>` : '<span class="form-hint">None</span>'}</td>
        <td style="white-space:nowrap;">
          <button type="button" class="btn btn-outline btn-sm" data-edit-lab="${r.id}">Edit</button>
          <button type="button" class="btn btn-danger btn-sm" data-del-lab="${r.id}">Delete</button>
        </td>
      </tr>`).join("") || '<tr><td colspan="8" class="form-hint" style="text-align:center;">No lab reports found.</td></tr>';

    document.querySelectorAll("[data-edit-lab]").forEach((b) => b.onclick = () => openLabForm(rows.find((x) => x.id === Number(b.dataset.editLab))));
    document.querySelectorAll("[data-del-lab]").forEach((b) => b.onclick = async () => {
      if (!confirm("Delete this lab report?")) return;
      await api(`/api/admin/lab-reports/${b.dataset.delLab}`, { method: "DELETE" });
      toast("Lab report deleted.");
      await Promise.all([loadLabReports(), loadOverview()]);
    });
  }
  ["lab-f-q", "lab-f-cat", "lab-f-date"].forEach((id) => {
    document.getElementById(id).addEventListener("input", loadLabReports);
    document.getElementById(id).addEventListener("change", loadLabReports);
  });

  function openLabForm(rep) {
    const isEdit = Boolean(rep);
    const todayS = new Date().toISOString().split("T")[0];
    const ptOpts = cachePatients.map((p) => `<option value="${p.id}" ${rep && rep.patient_id === p.id ? 'selected' : ''}>${esc(p.mrn)} — ${esc(p.full_name)}</option>`).join("");
    const catOpts = LAB_CATEGORIES.map((c) => `<option ${rep && rep.test_category === c ? 'selected' : ''}>${esc(c)}</option>`).join("");
    const docOpts = `<option value="">Select or type below</option>` + cacheDoctors.map((d) => `<option ${rep && rep.doctor_name === d.full_name ? 'selected' : ''}>${esc(d.full_name)}</option>`).join("");
    openModal(
      isEdit ? `Edit Lab Report — ${rep.report_id}` : "Upload New Lab Report",
      `<form id="lab-modal-form" class="form-grid">
        <div class="form-group full"><label class="form-label">Select Patient</label><select name="patient_id" class="form-control" ${isEdit ? 'disabled' : 'required'}>${ptOpts}</select></div>
        <div class="form-group"><label class="form-label">Test Name</label><input name="test_name" class="form-control" value="${esc(rep ? rep.test_name : '')}" placeholder="e.g., Complete Blood Count" required></div>
        <div class="form-group"><label class="form-label">Test Category</label><select name="test_category" class="form-control">${catOpts}</select></div>
        <div class="form-group"><label class="form-label">Test Date</label><input name="test_date" type="date" class="form-control" value="${esc(rep ? rep.test_date : todayS)}" required></div>
        <div class="form-group"><label class="form-label">Report Date</label><input name="report_date" type="date" class="form-control" value="${esc(rep ? rep.report_date : todayS)}" required></div>
        <div class="form-group"><label class="form-label">Doctor Name</label><select name="doctor_name" class="form-control">${docOpts}</select></div>
        <div class="form-group"><label class="form-label">Laboratory Name</label><input name="lab_name" class="form-control" value="${esc(rep ? rep.lab_name : 'Meridian Central Diagnostic Lab')}"></div>
        <div class="form-group"><label class="form-label">Report Status</label><select name="status" class="form-control"><option ${rep && rep.status === 'Ready' ? 'selected' : ''}>Ready</option><option ${rep && rep.status === 'Processing' ? 'selected' : ''}>Processing</option><option ${rep && rep.status === 'Pending' ? 'selected' : ''}>Pending</option><option ${rep && rep.status === 'Delivered' ? 'selected' : ''}>Delivered</option></select></div>
        <div class="form-group"><label class="form-label">${isEdit ? 'Replace PDF (optional)' : 'Upload PDF Report'}</label><input name="pdf" type="file" accept="application/pdf" class="form-control"></div>
        <div class="form-group full"><label class="form-label">Result Description</label><textarea name="result_description" class="form-control">${esc(rep ? rep.result_description : '')}</textarea></div>
      </form>`,
      `<button type="button" class="btn btn-outline btn-sm" id="modal-cancel-btn">Cancel</button>
       <button type="button" class="btn btn-primary btn-sm" id="modal-save-lab">${isEdit ? 'Update Report' : 'Upload Report'}</button>`
    );
    document.getElementById("modal-save-lab").onclick = async () => {
      const form = document.getElementById("lab-modal-form");
      if (!form.reportValidity()) return;
      const fd = new FormData(form);
      try {
        await api(isEdit ? `/api/admin/lab-reports/${rep.id}` : "/api/admin/lab-reports", { method: isEdit ? "PUT" : "POST", body: fd });
        closeModal();
        toast(isEdit ? "Lab report updated." : "Lab report uploaded & published to patient account!");
        await Promise.all([loadLabReports(), loadOverview()]);
      } catch (e) { toast(e.message, true); }
    };
  }
  document.getElementById("btn-add-lab").onclick = () => openLabForm(null);

  /* 7. Manage Medications */
  async function loadMedications() {
    const qs = new URLSearchParams();
    if (document.getElementById("med-f-q").value.trim()) qs.set("q", document.getElementById("med-f-q").value.trim());
    if (document.getElementById("med-f-st").value) qs.set("status", document.getElementById("med-f-st").value);
    const [rows, hist] = await Promise.all([
      api(`/api/admin/medications?${qs.toString()}`),
      api("/api/admin/medication-history")
    ]);
    document.getElementById("adm-meds-tbody").innerHTML = rows.map((m) => `
      <tr>
        <td>${esc(m.patient_name)}<div class="form-hint">${esc(m.patient_mrn || '')}</div></td>
        <td><strong>${esc(m.medication_name)}</strong><div class="form-hint">${esc(m.instructions || '')}</div></td>
        <td>${esc(m.dosage)}<div class="form-hint">${esc(m.frequency)}</div></td>
        <td>${m.num_days}d<div class="form-hint">${esc(m.start_date)} → ${esc(m.end_date)}</div></td>
        <td>${esc(m.doctor_name)}</td>
        <td>${badge(m.status)}</td>
        <td>${m.prescription_filename ? `<a class="btn btn-outline btn-sm" target="_blank" href="/files/prescription/${m.id}">View</a>` : '—'}</td>
        <td style="white-space:nowrap;">
          <button type="button" class="btn btn-outline btn-sm" data-edit-med="${m.id}">Edit</button>
          <button type="button" class="btn btn-danger btn-sm" data-del-med="${m.id}">Delete</button>
        </td>
      </tr>`).join("") || '<tr><td colspan="8" class="form-hint" style="text-align:center;">No medications recorded.</td></tr>';

    document.getElementById("adm-medhist-tbody").innerHTML = hist.map((h) => `
      <tr><td>${esc(h.patient_name)} (${esc(h.patient_mrn || '')})</td><td>${badge(h.action === 'Deleted' ? 'Cancelled' : 'Active')}</td><td>${esc(h.details)}</td><td>${esc(h.changed_by)}</td><td>${esc(String(h.changed_at).slice(0, 16))}</td></tr>`).join("") || '<tr><td colspan="5" class="form-hint">No history yet.</td></tr>';

    document.querySelectorAll("[data-edit-med]").forEach((b) => b.onclick = () => openMedForm(rows.find((x) => x.id === Number(b.dataset.editMed))));
    document.querySelectorAll("[data-del-med]").forEach((b) => b.onclick = async () => {
      if (!confirm("Delete this medication?")) return;
      await api(`/api/admin/medications/${b.dataset.delMed}`, { method: "DELETE" });
      toast("Medication deleted.");
      await loadMedications();
    });
  }
  ["med-f-q", "med-f-st"].forEach((id) => {
    document.getElementById(id).addEventListener("input", loadMedications);
    document.getElementById(id).addEventListener("change", loadMedications);
  });

  function openMedForm(med) {
    const isEdit = Boolean(med);
    const todayS = new Date().toISOString().split("T")[0];
    const ptOpts = cachePatients.map((p) => `<option value="${p.id}" ${med && med.patient_id === p.id ? 'selected' : ''}>${esc(p.mrn)} — ${esc(p.full_name)}</option>`).join("");
    const docOpts = cacheDoctors.map((d) => `<option ${med && med.doctor_name === d.full_name ? 'selected' : ''}>${esc(d.full_name)}</option>`).join("");
    openModal(
      isEdit ? `Edit Medication — ${med.medication_name}` : "Add Medication for Patient",
      `<form id="med-modal-form" class="form-grid">
        <div class="form-group full"><label class="form-label">Select Patient</label><select name="patient_id" class="form-control" ${isEdit ? 'disabled' : 'required'}>${ptOpts}</select></div>
        <div class="form-group"><label class="form-label">Doctor Name</label><select name="doctor_name" class="form-control">${docOpts}</select></div>
        <div class="form-group"><label class="form-label">Medication Name</label><input name="medication_name" class="form-control" value="${esc(med ? med.medication_name : '')}" required></div>
        <div class="form-group"><label class="form-label">Dosage</label><input name="dosage" class="form-control" value="${esc(med ? med.dosage : '')}" placeholder="e.g., 500 mg" required></div>
        <div class="form-group"><label class="form-label">Frequency</label><input name="frequency" class="form-control" value="${esc(med ? med.frequency : '')}" placeholder="e.g., Twice daily" required></div>
        <div class="form-group"><label class="form-label">Number of Days</label><input name="num_days" type="number" class="form-control" value="${med ? med.num_days : 7}" min="1" required></div>
        <div class="form-group"><label class="form-label">Start Date</label><input name="start_date" type="date" class="form-control" value="${esc(med ? med.start_date : todayS)}" required></div>
        <div class="form-group"><label class="form-label">End Date</label><input name="end_date" type="date" class="form-control" value="${esc(med ? med.end_date : todayS)}" required></div>
        <div class="form-group"><label class="form-label">Status</label><select name="status" class="form-control"><option ${!med || med.status === 'Active' ? 'selected' : ''}>Active</option><option ${med && med.status === 'Completed' ? 'selected' : ''}>Completed</option></select></div>
        <div class="form-group full"><label class="form-label">Instructions</label><textarea name="instructions" class="form-control">${esc(med ? med.instructions : '')}</textarea></div>
        <div class="form-group full"><label class="form-label">Prescription PDF (optional)</label><input name="pdf" type="file" accept="application/pdf" class="form-control"></div>
      </form>`,
      `<button type="button" class="btn btn-outline btn-sm" id="modal-cancel-btn">Cancel</button>
       <button type="button" class="btn btn-primary btn-sm" id="modal-save-med">${isEdit ? 'Save Changes' : 'Add Medication'}</button>`
    );
    document.getElementById("modal-save-med").onclick = async () => {
      const form = document.getElementById("med-modal-form");
      if (!form.reportValidity()) return;
      const fd = new FormData(form);
      try {
        await api(isEdit ? `/api/admin/medications/${med.id}` : "/api/admin/medications", { method: isEdit ? "PUT" : "POST", body: fd });
        closeModal();
        toast(isEdit ? "Medication updated." : "Medication added to patient account!");
        await loadMedications();
      } catch (e) { toast(e.message, true); }
    };
  }
  document.getElementById("btn-add-med").onclick = () => openMedForm(null);

  /* 8. Manage Specializations */
  function renderSpecializations() {
    document.getElementById("adm-specs-tbody").innerHTML = cacheSpecs.map((s) => `
      <tr>
        <td><img src="${esc(s.image_url || '/assets/hero-banner.jpg')}" class="thumb-sm" style="width:68px;" alt=""></td>
        <td><strong>${esc(s.name)}</strong></td>
        <td>${esc(s.description)}</td>
        <td>${s.doctor_count}</td>
        <td style="white-space:nowrap;">
          <button type="button" class="btn btn-outline btn-sm" data-edit-spec="${s.id}">Edit</button>
          <button type="button" class="btn btn-danger btn-sm" data-del-spec="${s.id}">Delete</button>
        </td>
      </tr>`).join("");

    document.querySelectorAll("[data-edit-spec]").forEach((b) => b.onclick = () => openSpecForm(cacheSpecs.find((x) => x.id === Number(b.dataset.editSpec))));
    document.querySelectorAll("[data-del-spec]").forEach((b) => b.onclick = async () => {
      if (!confirm("Delete this specialization?")) return;
      try {
        await api(`/api/admin/specializations/${b.dataset.delSpec}`, { method: "DELETE" });
        toast("Specialization deleted.");
        await reloadAll();
      } catch (e) { toast(e.message, true); }
    });
  }

  function openSpecForm(spec) {
    const isEdit = Boolean(spec);
    openModal(
      isEdit ? `Edit Specialization — ${spec.name}` : "Add New Specialization",
      `<form id="spec-modal-form" class="form-grid">
        <div class="form-group full"><label class="form-label">Specialization Name</label><input name="name" class="form-control" value="${esc(spec ? spec.name : '')}" placeholder="e.g., Dermatology" required></div>
        <div class="form-group full"><label class="form-label">Short Description</label><textarea name="description" class="form-control" required>${esc(spec ? spec.description : '')}</textarea></div>
        <div class="form-group full"><label class="form-label">Specialization Image (JPG/PNG/WEBP)</label><input name="image" type="file" accept="image/*" class="form-control"></div>
      </form>`,
      `<button type="button" class="btn btn-outline btn-sm" id="modal-cancel-btn">Cancel</button>
       <button type="button" class="btn btn-primary btn-sm" id="modal-save-spec">${isEdit ? 'Save Changes' : 'Add Specialization'}</button>`
    );
    document.getElementById("modal-save-spec").onclick = async () => {
      const form = document.getElementById("spec-modal-form");
      if (!form.reportValidity()) return;
      const fd = new FormData(form);
      try {
        await api(isEdit ? `/api/admin/specializations/${spec.id}` : "/api/admin/specializations", { method: isEdit ? "PUT" : "POST", body: fd });
        closeModal();
        toast(isEdit ? "Specialization updated." : "Specialization added! Now visible on Homepage.");
        await reloadAll();
      } catch (e) { toast(e.message, true); }
    };
  }
  document.getElementById("btn-add-spec").onclick = () => openSpecForm(null);

  /* 9. Hospital Info */
  async function loadHospitalInfo() {
    const info = await api("/api/hospital-info");
    document.getElementById("hi-name").value = info.name || "";
    document.getElementById("hi-tagline").value = info.tagline || "";
    document.getElementById("hi-address").value = info.address || "";
    document.getElementById("hi-phone").value = info.phone || "";
    document.getElementById("hi-emerg").value = info.emergency_phone || "";
    document.getElementById("hi-email").value = info.email || "";
    document.getElementById("hi-opd").value = info.opd_hours || "";
    document.getElementById("hi-sun").value = info.sunday_hours || "";
  }
  document.getElementById("adm-info-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/admin/hospital-info", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: document.getElementById("hi-name").value.trim(),
        tagline: document.getElementById("hi-tagline").value.trim(),
        address: document.getElementById("hi-address").value.trim(),
        phone: document.getElementById("hi-phone").value.trim(),
        emergency_phone: document.getElementById("hi-emerg").value.trim(),
        email: document.getElementById("hi-email").value.trim(),
        opd_hours: document.getElementById("hi-opd").value.trim(),
        sunday_hours: document.getElementById("hi-sun").value.trim()
      })
    });
    await window.Meridian.refreshHeader();
    toast("Hospital information updated across the site!");
  });

  async function reloadAll() {
    await refreshLookups();
    renderDoctors();
    renderAvailability();
    renderSpecializations();
    await Promise.all([loadOverview(), loadPatients(), loadAppointments(), loadLabReports(), loadMedications(), loadHospitalInfo()]);
  }

  await reloadAll();
  const hash = (window.location.hash || "").replace("#", "");
  if (hash && document.getElementById("sec-" + hash)) showSection(hash);
})();
