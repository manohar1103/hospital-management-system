/* ==========================================================================
   Meridian Multispeciality Hospital — Patient Dashboard Controller
   ========================================================================== */

(async function () {
  "use strict";
  const { api, esc, toast } = window.Meridian;
  await window.Meridian.ready;

  const user = window.Meridian.user;
  if (!user) {
    document.getElementById("patient-auth-gate").style.display = "block";
    return;
  }

  document.getElementById("patient-shell").style.display = "grid";
  document.getElementById("pt-sidebar-name").textContent = user.full_name;
  document.getElementById("pt-sidebar-mrn").textContent = `${user.mrn || "Patient"} · ${user.email}`;
  document.getElementById("pt-welcome").textContent = `Welcome, ${user.full_name}`;

  let allAppts = [];
  let aptFilter = "all";
  let medFilter = "all";
  let labFilter = "all";

  function statusBadge(s) {
    if (s === "Confirmed" || s === "Ready" || s === "Completed" || s === "Delivered" || s === "Active") return `<span class="badge badge-success">${esc(s)}</span>`;
    if (s === "Pending" || s === "Processing") return `<span class="badge badge-pending">${esc(s)}</span>`;
    return `<span class="badge badge-cancelled">${esc(s)}</span>`;
  }

  function showSection(id) {
    document.querySelectorAll("#patient-shell .dash-section").forEach((el) => el.classList.remove("active"));
    const target = document.getElementById("sec-" + id);
    if (target) target.classList.add("active");
    document.querySelectorAll("#patient-nav button[data-section]").forEach((b) => {
      b.classList.toggle("active", b.dataset.section === id);
    });
    window.history.replaceState({}, "", `#${id}`);
  }

  document.querySelectorAll("#patient-nav button[data-section]").forEach((btn) => {
    btn.addEventListener("click", () => showSection(btn.dataset.section));
  });

  document.getElementById("pt-logout-btn").addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  });

  async function loadOverviewAndAppts() {
    const [ov, appts] = await Promise.all([api("/api/patient/overview"), api("/api/patient/appointments")]);
    allAppts = appts;
    document.getElementById("pt-stats").innerHTML = `
      <div class="stat-card"><div class="stat-label">Upcoming Visits</div><div class="stat-value">${ov.upcoming_appointments}</div></div>
      <div class="stat-card" style="border-top-color:var(--green-700);"><div class="stat-label">Active Medications</div><div class="stat-value">${ov.active_medications}</div></div>
      <div class="stat-card" style="border-top-color:var(--teal-600);"><div class="stat-label">Lab Checkup Reports</div><div class="stat-value">${ov.lab_reports}</div></div>
      <div class="stat-card" style="border-top-color:var(--blue-800);"><div class="stat-label">Medical Summaries</div><div class="stat-value">${ov.medical_reports}</div></div>`;

    document.getElementById("pt-dash-appts").innerHTML = appts.slice(0, 5).map((a) => `
      <tr>
        <td><strong>${esc(a.registration_id)}</strong></td>
        <td>${esc(a.doctor_name)}</td>
        <td>${esc(a.specialization_name)}</td>
        <td>${esc(a.appointment_date)}</td>
        <td>${esc(a.time_label)}</td>
        <td>${statusBadge(a.status)}</td>
      </tr>`).join("") || `<tr><td colspan="6" style="text-align:center;" class="form-hint">No appointments yet. <a href="/appointment">Book your first consultation</a>.</td></tr>`;

    renderAppts();
  }

  function renderAppts() {
    const todayS = new Date().toISOString().split("T")[0];
    const rows = allAppts.filter((a) => {
      if (aptFilter === "all") return true;
      if (aptFilter === "upcoming") return (a.status === "Pending" || a.status === "Confirmed") && a.appointment_date >= todayS;
      return a.status === aptFilter;
    });
    document.getElementById("pt-appts-tbody").innerHTML = rows.map((a) => `
      <tr>
        <td><strong>${esc(a.registration_id)}</strong></td>
        <td>${esc(a.doctor_name)}</td>
        <td>${esc(a.specialization_name)}</td>
        <td>${esc(a.appointment_date)}</td>
        <td>${esc(a.time_label)}</td>
        <td>${statusBadge(a.status)}</td>
      </tr>`).join("") || `<tr><td colspan="6" style="text-align:center;" class="form-hint">No appointments in this category.</td></tr>`;
  }

  async function loadMedications() {
    const rows = await api(`/api/patient/medications?status=${encodeURIComponent(medFilter)}`);
    document.getElementById("pt-meds-tbody").innerHTML = rows.map((m) => `
      <tr>
        <td><strong>${esc(m.medication_name)}</strong><div class="form-hint">${esc(m.instructions || '')}</div></td>
        <td>${esc(m.dosage)}</td>
        <td>${esc(m.frequency)}</td>
        <td>${m.num_days} days</td>
        <td style="white-space:nowrap;">${esc(m.start_date)} &rarr; ${esc(m.end_date)}</td>
        <td>${esc(m.doctor_name)}</td>
        <td>${statusBadge(m.status)}</td>
        <td style="white-space:nowrap;">
          ${m.prescription_filename
            ? `<a class="btn btn-outline btn-sm" target="_blank" href="/files/prescription/${m.id}">View</a> <a class="btn btn-primary btn-sm" href="/files/prescription/${m.id}?download=1">PDF</a>`
            : `<span class="form-hint">—</span>`}
        </td>
      </tr>`).join("") || `<tr><td colspan="8" style="text-align:center;" class="form-hint">No medications recorded in this filter.</td></tr>`;
  }

  async function loadLabReports() {
    const rows = await api(`/api/patient/lab-reports?category=${encodeURIComponent(labFilter)}`);
    document.getElementById("pt-labs-tbody").innerHTML = rows.map((r) => `
      <tr>
        <td><strong>${esc(r.report_id)}</strong></td>
        <td><strong>${esc(r.test_name)}</strong></td>
        <td>${esc(r.test_category)}</td>
        <td style="white-space:nowrap;">Test: ${esc(r.test_date)}<br><span class="form-hint">Report: ${esc(r.report_date)}</span></td>
        <td>${esc(r.doctor_name)}<br><span class="form-hint">${esc(r.lab_name)}</span></td>
        <td>${statusBadge(r.status)}</td>
        <td style="min-width:190px;">
          <div class="form-hint" style="margin-bottom:5px;">${esc(r.result_description || '')}</div>
          ${r.pdf_filename
            ? `<a class="btn btn-outline btn-sm" target="_blank" href="/files/lab-report/${r.id}">View Report</a> <a class="btn btn-primary btn-sm" href="/files/lab-report/${r.id}?download=1">Download PDF</a>`
            : `<span class="form-hint">PDF pending</span>`}
        </td>
      </tr>`).join("") || `<tr><td colspan="7" style="text-align:center;" class="form-hint">No laboratory reports are available yet.</td></tr>`;
  }

  async function loadMedicalReports() {
    const rows = await api("/api/patient/medical-reports");
    document.getElementById("pt-medreps-tbody").innerHTML = rows.map((r) => `
      <tr>
        <td><strong>${esc(r.report_id)}</strong></td>
        <td><strong>${esc(r.title)}</strong></td>
        <td>${esc(r.doctor_name)}</td>
        <td style="white-space:nowrap;">${esc(r.report_date)}</td>
        <td>${esc(r.description || '')}</td>
        <td style="white-space:nowrap;">
          ${r.pdf_filename
            ? `<a class="btn btn-outline btn-sm" target="_blank" href="/files/medical-report/${r.id}">View</a> <a class="btn btn-primary btn-sm" href="/files/medical-report/${r.id}?download=1">Download</a>`
            : `<span class="form-hint">—</span>`}
        </td>
      </tr>`).join("") || `<tr><td colspan="6" style="text-align:center;" class="form-hint">No general medical reports uploaded yet.</td></tr>`;
  }

  function fillProfile(p) {
    document.getElementById("pf-mrn").value = p.mrn || "";
    document.getElementById("pf-email").value = p.email || "";
    document.getElementById("pf-name").value = p.full_name || "";
    document.getElementById("pf-phone").value = p.phone || "";
    document.getElementById("pf-dob").value = p.dob || "";
    document.getElementById("pf-gender").value = p.gender || "Female";
    document.getElementById("pf-blood").value = p.blood_group || "";
    document.getElementById("pf-address").value = p.address || "";
  }

  document.getElementById("pt-profile-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/patient/profile", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          full_name: document.getElementById("pf-name").value.trim(),
          phone: document.getElementById("pf-phone").value.trim(),
          dob: document.getElementById("pf-dob").value,
          gender: document.getElementById("pf-gender").value,
          blood_group: document.getElementById("pf-blood").value.trim(),
          address: document.getElementById("pf-address").value.trim()
        })
      });
      document.getElementById("pt-sidebar-name").textContent = res.user.full_name;
      document.getElementById("pt-welcome").textContent = `Welcome, ${res.user.full_name}`;
      toast(res.message);
    } catch (err) {
      toast(err.message, true);
    }
  });

  // Wire filter pills
  document.querySelectorAll("#pt-apt-filters .pill").forEach((p) => p.addEventListener("click", () => {
    aptFilter = p.dataset.st;
    document.querySelectorAll("#pt-apt-filters .pill").forEach((x) => x.classList.toggle("active", x === p));
    renderAppts();
  }));
  document.querySelectorAll("#pt-med-filters .pill").forEach((p) => p.addEventListener("click", () => {
    medFilter = p.dataset.st;
    document.querySelectorAll("#pt-med-filters .pill").forEach((x) => x.classList.toggle("active", x === p));
    loadMedications();
  }));
  document.querySelectorAll("#pt-lab-filters .pill").forEach((p) => p.addEventListener("click", () => {
    labFilter = p.dataset.cat;
    document.querySelectorAll("#pt-lab-filters .pill").forEach((x) => x.classList.toggle("active", x === p));
    loadLabReports();
  }));

  // Initial loads
  fillProfile(user);
  await Promise.all([loadOverviewAndAppts(), loadMedications(), loadLabReports(), loadMedicalReports()]);

  // Honor URL hash (e.g., /patient#lab-checkups)
  const hash = (window.location.hash || "").replace("#", "");
  if (hash && document.getElementById("sec-" + hash)) showSection(hash);
})();
