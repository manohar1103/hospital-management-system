/* ==========================================================================
   Meridian Multispeciality Hospital — Shared Header, Nav, Footer & API Helpers
   ========================================================================== */

(function () {
  "use strict";

  const DEFAULT_INFO = {
    name: "Meridian Multispeciality Hospital",
    tagline: "NABH Accredited Multispeciality Care",
    address: "420 Oakridge Medical Avenue, Indiranagar, Bengaluru 560038",
    phone: "+91 (080) 4120-8800",
    emergency_phone: "+91 (080) 4120-9111",
    email: "care@meridianhospital.org",
    opd_hours: "Mon - Sat: 8:00 AM - 8:00 PM",
    sunday_hours: "Sunday OPD: 9:00 AM - 1:00 PM"
  };

  function svg(paths) {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
  }

  const ICONS = {
    home: svg('<path d="M3 10.5L12 3l9 7.5"/><path d="M5 10v10h14V10"/>'),
    doctors: svg('<path d="M4.5 3v6a4.5 4.5 0 0 0 9 0V3"/><path d="M9 13.5v2a5 5 0 0 0 10 0v-2.5"/><circle cx="19" cy="11" r="2"/>'),
    appointment: svg('<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>'),
    reports: svg('<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h6"/>'),
    login: svg('<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/><path d="M10 17l5-5-5-5"/><path d="M15 12H3"/>'),
    register: svg('<path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="8.5" cy="7" r="4"/><path d="M20 8v6M23 11h-6"/>'),
    admin: svg('<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>'),
    patient: svg('<circle cx="12" cy="8" r="4"/><path d="M4 21v-2a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v2"/>'),
    mapPin: svg('<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>'),
    phone: svg('<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.8 19.8 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.8 19.8 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.9.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z"/>'),
    menu: svg('<path d="M3 6h18M3 12h18M3 18h18"/>'),
    close: svg('<path d="M18 6L6 18M6 6l12 12"/>')
  };

  function hospitalLogoSVG() {
    return `
      <svg class="hospital-logo" viewBox="0 0 72 72" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Hospital Logo">
        <rect x="2" y="2" width="68" height="68" rx="14" fill="#0b5ea8"/>
        <rect x="7" y="7" width="58" height="58" rx="10" stroke="rgba(255,255,255,0.28)" stroke-width="1.5"/>
        <path d="M30 16h12v14h14v12H42v14H30V42H16V30h14V16z" fill="#ffffff"/>
        <path d="M18 36h9l3.5-7 5 14 4-9 2.5 2H54" stroke="#0e7e8f" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>`;
  }

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  async function api(url, options) {
    const res = await fetch(url, Object.assign({ credentials: "same-origin" }, options || {}));
    const ct = res.headers.get("content-type") || "";
    const data = ct.includes("application/json") ? await res.json() : await res.text();
    if (!res.ok) {
      const msg = (data && data.error) ? data.error : `Request failed (${res.status})`;
      const err = new Error(msg);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function toast(message, isError) {
    let box = document.getElementById("toast-container");
    if (!box) {
      box = document.createElement("div");
      box.id = "toast-container";
      box.className = "toast-container";
      document.body.appendChild(box);
    }
    const el = document.createElement("div");
    el.className = "toast" + (isError ? " error" : "");
    el.textContent = message;
    box.appendChild(el);
    setTimeout(() => { el.remove(); }, 3400);
  }

  function formatTime12h(hhmm) {
    if (!hhmm) return "";
    const parts = hhmm.split(":");
    if (parts.length < 2) return hhmm;
    const h24 = parseInt(parts[0], 10);
    const mn = parseInt(parts[1], 10);
    if (Number.isNaN(h24) || Number.isNaN(mn)) return hhmm;
    const suf = h24 < 12 ? "AM" : "PM";
    const h12 = h24 % 12 || 12;
    return mn ? `${h12}:${String(mn).padStart(2, "0")} ${suf}` : `${h12} ${suf}`;
  }

  function buildNavItems(user) {
    const items = [
      { id: "home", label: "HOME", href: "/", icon: ICONS.home },
      { id: "doctors", label: "DOCTORS", href: "/doctors", icon: ICONS.doctors },
      { id: "appointment", label: "APPOINTMENT", href: "/appointment", icon: ICONS.appointment },
      { id: "reports", label: "MY REPORTS", href: user && user.role === "patient" ? "/patient#lab-checkups" : "/reports", icon: ICONS.reports }
    ];
    if (user && user.role === "patient") {
      items.push({ id: "patient", label: "DASHBOARD", href: "/patient", icon: ICONS.patient });
    } else {
      items.push({ id: "login", label: "LOGIN", href: "/login", icon: ICONS.login });
      items.push({ id: "register", label: "REGISTER", href: "/register", icon: ICONS.register });
    }
    items.push({ id: "admin", label: "ADMIN", href: "/admin", icon: ICONS.admin });
    return items;
  }

  function renderHeader(activePage, info, user) {
    const slot = document.getElementById("site-header-slot");
    if (!slot) return;
    const navItems = buildNavItems(user);
    const currentItem = navItems.find((n) => n.id === activePage) || navItems[0];

    slot.innerHTML = `
      <header class="site-header">
        <div class="container">
          <div class="header-inner">
            <a href="/" class="hospital-brand">
              ${hospitalLogoSVG()}
              <div class="brand-text">
                <h1 class="hospital-name">${esc(info.name)}</h1>
                <div class="hospital-meta">
                  <span class="meta-item">${ICONS.mapPin}<span>${esc(info.address)}</span></span>
                  <span class="meta-item">${ICONS.phone}<span><strong>${esc(info.phone)}</strong></span></span>
                </div>
              </div>
            </a>
            <div class="header-emergency">
              <span class="emergency-dot" aria-hidden="true"></span>
              <div class="emergency-info">
                <span class="emergency-label">24/7 Emergency</span>
                <a href="tel:${esc(info.emergency_phone)}" class="emergency-phone">${esc(info.emergency_phone)}</a>
              </div>
            </div>
          </div>
        </div>
      </header>
      <nav class="main-nav" aria-label="Primary Navigation">
        <div class="container">
          <div class="nav-inner">
            <div class="nav-mobile-bar">
              <span class="nav-current-label">${currentItem.icon}<span>${currentItem.label}</span></span>
              <button type="button" class="nav-toggle" id="nav-toggle" aria-expanded="false" aria-controls="primary-nav-list" aria-label="Toggle navigation menu">
                ${ICONS.menu}
              </button>
            </div>
            <ul class="nav-list" id="primary-nav-list">
              ${navItems.map((item) => {
                const isActive = item.id === activePage;
                return `<li class="nav-item"><a href="${item.href}" class="nav-link${isActive ? " active" : ""}"${isActive ? ' aria-current="page"' : ""}>${item.icon}<span>${item.label}</span></a></li>`;
              }).join("")}
            </ul>
          </div>
        </div>
      </nav>`;

    const toggle = document.getElementById("nav-toggle");
    const list = document.getElementById("primary-nav-list");
    if (toggle && list) {
      toggle.addEventListener("click", () => {
        const isOpen = list.classList.toggle("open");
        toggle.setAttribute("aria-expanded", String(isOpen));
        toggle.innerHTML = isOpen ? ICONS.close : ICONS.menu;
      });
    }
  }

  function renderFooter(info) {
    const slot = document.getElementById("site-footer-slot");
    if (!slot) return;
    slot.innerHTML = `
      <footer class="site-footer">
        <div class="container">
          <div class="contact-strip">
            <div>
              <h3 class="footer-col-title">${esc(info.name)}</h3>
              <p class="footer-text">${esc(info.address)}</p>
              <p class="footer-text">${esc(info.tagline)}</p>
            </div>
            <div>
              <h3 class="footer-col-title">Appointments &amp; Inquiries</h3>
              <ul class="footer-list">
                <li><a class="footer-link" href="tel:${esc(info.phone)}">Reception: ${esc(info.phone)}</a></li>
                <li><a class="footer-link" href="tel:${esc(info.emergency_phone)}">Emergency: ${esc(info.emergency_phone)}</a></li>
                <li><a class="footer-link" href="mailto:${esc(info.email)}">${esc(info.email)}</a></li>
              </ul>
            </div>
            <div>
              <h3 class="footer-col-title">OPD &amp; Visiting Hours</h3>
              <ul class="footer-list">
                <li class="footer-text">${esc(info.opd_hours)}</li>
                <li class="footer-text">${esc(info.sunday_hours)}</li>
                <li class="footer-text">Emergency &amp; Lab: Open 24/7</li>
              </ul>
            </div>
            <div>
              <h3 class="footer-col-title">Patient Quick Links</h3>
              <ul class="footer-list">
                <li><a class="footer-link" href="/doctors">Find a Specialist</a></li>
                <li><a class="footer-link" href="/appointment">Book Appointment</a></li>
                <li><a class="footer-link" href="/patient">Patient Dashboard</a></li>
              </ul>
            </div>
          </div>
          <div class="footer-bottom">
            <span>&copy; 2026 ${esc(info.name)}. All rights reserved.</span>
            <div class="footer-bottom-links">
              <a href="/appointment">Patient Desk</a>
              <a href="/reports">Records</a>
              <a href="/admin">Admin Portal</a>
            </div>
          </div>
        </div>
      </footer>`;
  }

  let readyResolve;
  const ready = new Promise((resolve) => { readyResolve = resolve; });

  window.Meridian = {
    api,
    esc,
    toast,
    formatTime12h,
    ready,
    user: null,
    hospitalInfo: DEFAULT_INFO,
    async refreshHeader() {
      try {
        const [info, auth] = await Promise.all([api("/api/hospital-info"), api("/api/auth/me")]);
        window.Meridian.hospitalInfo = Object.assign({}, DEFAULT_INFO, info || {});
        window.Meridian.user = auth.authenticated ? auth.user : null;
      } catch (_) {}
      const activePage = document.body.dataset.page || "home";
      renderHeader(activePage, window.Meridian.hospitalInfo, window.Meridian.user);
      renderFooter(window.Meridian.hospitalInfo);
    }
  };

  document.addEventListener("DOMContentLoaded", async () => {
    const activePage = document.body.dataset.page || "home";
    // Immediate paint with defaults so there's zero layout shift
    renderHeader(activePage, DEFAULT_INFO, null);
    renderFooter(DEFAULT_INFO);
    await window.Meridian.refreshHeader();
    readyResolve({ user: window.Meridian.user, info: window.Meridian.hospitalInfo });
  });
})();
