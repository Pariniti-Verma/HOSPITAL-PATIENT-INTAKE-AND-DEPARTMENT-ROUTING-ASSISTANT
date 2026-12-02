/**
 * Apex Care Hospital - Patient Intake & Department Routing Assistant
 * Frontend controller. Talks to the FastAPI backend; contains no medical logic.
 * All glyphs are inline SVG icons (see the sprite in index.html); no emoji.
 */
(() => {
  "use strict";

  // ------------------------------------------------------------------ helpers
  const $ = (id) => document.getElementById(id);

  const icon = (name, cls = "") =>
    `<svg class="icon ${cls}" aria-hidden="true" focusable="false"><use href="#i-${name}"/></svg>`;

  const esc = (v) =>
    v === null || v === undefined
      ? ""
      : String(v)
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#039;");

  // Escape first, then allow only **bold** and line breaks (safe by construction).
  const fmt = (text) =>
    esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>");

  const newSessionId = () => "session_" + Math.random().toString(36).slice(2, 10);

  async function api(path, { method = "GET", body } = {}) {
    const res = await fetch(path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) {
      let detail = `Server returned ${res.status}`;
      try {
        const j = await res.json();
        if (j && j.detail) detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
      } catch (_) { /* non-JSON error body */ }
      throw new Error(detail);
    }
    return res.json();
  }

  // ------------------------------------------------------------------ state
  const SESSION_KEY = "apex_hospital_session_id";
  let sessionId = localStorage.getItem(SESSION_KEY);
  if (!sessionId) {
    sessionId = newSessionId();
    localStorage.setItem(SESSION_KEY, sessionId);
  }
  let isProcessing = false;
  let cachedDocs = [];
  let cachedRecords = { patients: [], appointments: [] };
  let typingRow = null;

  // ------------------------------------------------------------------ elements
  const messages = $("messages-container");
  const chatForm = $("chat-form");
  const input = $("message-input");
  const btnSend = $("btn-send");
  const btnVoice = $("btn-voice");
  const mainContent = $("main-content");
  const caseTabDot = $("case-tab-dot");
  const chatSection = document.querySelector(".chat-section");

  // Each department has its own colour (see style.css) and icon.
  const DEPT_ICON = {
    Cardiology: "heart", Orthopaedics: "bone", Neurology: "zap", Gastroenterology: "coffee",
    Dermatology: "droplet", Pulmonology: "wind", Ophthalmology: "eye", ENT: "ear", "General Medicine": "stethoscope",
  };
  const deptIcon = (d) => DEPT_ICON[d] || "stethoscope";

  // ------------------------------------------------------------------ toasts
  function toast(message, kind = "info", ms = 4500) {
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    const ic = kind === "success" ? "check-circle" : kind === "error" ? "alert-circle" : "alert-circle";
    el.innerHTML = `${icon(ic, "icon-lg")}<span>${esc(message)}</span>`;
    $("toast-region").appendChild(el);
    setTimeout(() => el.remove(), ms);
  }

  // ------------------------------------------------------------------ modals
  let lastTrigger = null;
  function openModal(id, trigger) {
    const el = $(id);
    lastTrigger = trigger || document.activeElement;
    el.hidden = false;
    el.classList.add("is-open");
    const focusable = el.querySelector("input, button, [href]");
    if (focusable) focusable.focus();
  }
  function closeModal(id) {
    const el = $(id);
    el.classList.remove("is-open");
    el.hidden = true;
    if (lastTrigger && lastTrigger.focus) lastTrigger.focus();
  }
  document.querySelectorAll("[data-close]").forEach((b) =>
    b.addEventListener("click", () => closeModal(b.getAttribute("data-close")))
  );
  document.querySelectorAll(".modal-backdrop").forEach((m) =>
    m.addEventListener("mousedown", (e) => { if (e.target === m) closeModal(m.id); })
  );
  document.addEventListener("keydown", (e) => {
    const open = document.querySelector(".modal-backdrop.is-open");
    if (!open) return;
    if (e.key === "Escape") { closeModal(open.id); return; }
    if (e.key === "Tab") {           // keep focus inside the dialog
      const f = [...open.querySelectorAll("button, input, [href], select, textarea")].filter((n) => !n.disabled && n.offsetParent !== null);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });

  // ------------------------------------------------------------------ view tabs (small screens)
  document.querySelectorAll(".view-tab").forEach((tab) =>
    tab.addEventListener("click", () => setView(tab.getAttribute("data-view")))
  );
  function setView(view) {
    mainContent.setAttribute("data-view", view);
    document.querySelectorAll(".view-tab").forEach((t) => {
      const on = t.getAttribute("data-view") === view;
      t.classList.toggle("active", on);
      t.setAttribute("aria-pressed", String(on));
    });
    if (view === "case") caseTabDot.hidden = true;
    if (view === "chat") scrollToBottom();
  }

  // ------------------------------------------------------------------ message rendering
  function scrollToBottom() { messages.scrollTop = messages.scrollHeight; }

  function addRow({ role, avatar, avatarClass, badge, badgeIcon, badgeClass = "", body }) {
    const row = document.createElement("div");
    row.className = `message-row ${role}`;
    const badgeHtml = badge
      ? `<div class="agent-badge-pill ${badgeClass}">${badgeIcon ? icon(badgeIcon) : ""}${esc(badge)}</div>`
      : "";
    row.innerHTML = `
      <div class="avatar ${avatarClass}" aria-hidden="true">${icon(avatar, "icon-lg")}</div>
      <div class="message-bubble-wrapper">${badgeHtml}${body}</div>`;
    messages.appendChild(row);
    chatSection.classList.add("started");
    scrollToBottom();
    // A tall result card would scroll its own intro text out of view, so show its top instead.
    if (row.offsetHeight > messages.clientHeight * 0.6) {
      messages.scrollTop += row.getBoundingClientRect().top - messages.getBoundingClientRect().top - 12;
    }
    return row;
  }

  const bubble = (html, extra = "") => `<div class="message-bubble ${extra}">${html}</div>`;

  function addUser(text) {
    addRow({ role: "user", avatar: "user", avatarClass: "avatar-user", body: bubble(esc(text).replace(/\n/g, "<br>")) });
  }

  function addAssistantText(text, { error = false } = {}) {
    return addRow({
      role: "assistant", avatar: "plus", avatarClass: "avatar-assistant",
      badge: error ? "System" : "Hospital assistant", badgeIcon: error ? "alert-circle" : null,
      badgeClass: error ? "badge-danger" : "", body: bubble(fmt(text), error ? "is-error" : ""),
    });
  }

  function showTyping() {
    typingRow = addRow({
      role: "assistant", avatar: "plus", avatarClass: "avatar-assistant",
      body: bubble('<span class="typing" aria-label="Assistant is typing"><span></span><span></span><span></span></span>'),
    });
  }
  function hideTyping() { if (typingRow) { typingRow.remove(); typingRow = null; } }

  // The greeting is part of the page (see .hero in index.html); it shows until the first message.
  function renderWelcome() {
    chatSection.classList.remove("started");
  }

  function slotMeta(slot) {
    return `
      <div class="slot-meta">${icon("calendar")}<span>${esc(slot.date)} at ${esc(slot.time)}</span></div>
      <div class="slot-meta">${icon("pin")}<span>${esc(slot.room)}</span></div>`;
  }

  function renderIntake(data) {
    addRow({
      role: "assistant", avatar: "plus", avatarClass: "avatar-assistant",
      badge: "Intake agent", badgeIcon: "clipboard", body: bubble(fmt(data.message)),
    });
  }

  function renderUrgent(data) {
    const text = data.urgent_advisory || data.message;
    addRow({
      role: "assistant", avatar: "alert", avatarClass: "avatar-urgent",
      badge: "Safety gate alert", badgeIcon: "shield", badgeClass: "badge-danger",
      body: `
        <div class="urgent-advisory-card" role="alert">
          <div class="urgent-title">${icon("alert", "icon-lg")}Urgent: please get in-person care now</div>
          <div class="urgent-body">${esc(text)}</div>
          <div class="urgent-action-row">
            <a href="tel:112" class="btn-emergency-call">${icon("phone")}Call emergency services (112)</a>
          </div>
          <div class="urgent-foot">Routing has been stopped. This tool cannot assess emergencies, so please do not wait for an appointment.</div>
        </div>`,
    });
  }

  function renderReturning(data, { pending = true } = {}) {
    const prev = esc(data.previous_department || "previous clinic");
    const row = addRow({
      role: "assistant", avatar: "database", avatarClass: "avatar-assistant",
      badge: "Records memory", badgeIcon: "database", badgeClass: "badge-info",
      body: `${bubble(fmt(data.message))}
        <div class="returning-card">
          <p>Choose how you would like to continue:</p>
          <div class="returning-options">
            <button class="btn-choice btn-choice-reuse" data-choice="reuse" ${pending ? "" : "disabled"}>${icon("repeat")}Reuse previous (${prev})</button>
            <button class="btn-choice btn-choice-fresh" data-choice="fresh" ${pending ? "" : "disabled"}>${icon("compass")}Route my new concern</button>
          </div>
        </div>`,
    });
    row.querySelectorAll(".btn-choice").forEach((b) =>
      b.addEventListener("click", () => {
        row.querySelectorAll(".btn-choice").forEach((x) => (x.disabled = true));
        sendReturningChoice(b.getAttribute("data-choice"));
      })
    );
  }

  function listHtml(items, fallback) {
    const list = items && items.length ? items : [fallback];
    return list.map((i) => `<li>${esc(i)}</li>`).join("");
  }

  function renderRouted(data, { bookedSlot = null } = {}) {
    const slot = data.offered_slot;
    let slotHtml = "";
    if (bookedSlot) {
      slotHtml = `<div class="slot-offer-card"><div><div class="slot-doctor">${esc(bookedSlot.doctor)}</div>${slotMeta(bookedSlot)}</div>
        <span class="badge badge-success">${icon("check")}&nbsp;Booked</span></div>`;
    } else if (slot) {
      slotHtml = `<div class="slot-offer-card"><div><div class="slot-doctor">${esc(slot.doctor)}</div>${slotMeta(slot)}</div>
        <button class="btn btn-primary btn-sm btn-book-slot" data-slot-id="${esc(slot.slot_id)}">${icon("calendar")}Book this slot</button></div>`;
    } else {
      slotHtml = `<div class="slot-offer-card"><span class="slot-none">${icon("alert-circle")}&nbsp;No open slots are listed for this department. Please contact the front desk.</span></div>`;
    }

    const sources = (data.sources || [])
      .map((s) => `<button class="source-tag" data-source="${esc(s)}" title="Open source document">${icon("file")}${esc(s)}</button>`)
      .join("");

    const row = addRow({
      role: "assistant", avatar: "plus", avatarClass: "avatar-assistant",
      badge: "Triage and appointment", badgeIcon: "compass",
      body: `${bubble(fmt(data.message))}
        <div class="routing-result-card" data-dept="${esc(data.department)}">
          <div class="routing-header">
            <span class="dept-pill-large">${icon(deptIcon(data.department), "icon-lg")}${esc(data.department)}</span>
            <span class="badge badge-success">${icon("check")}&nbsp;Routing complete</span>
          </div>
          <div class="rag-section">
            <div class="rag-head">${icon("clipboard")}Intake &amp; preparation</div>
            <ul class="rag-list">${listHtml(data.intake_instructions, "Arrive 15 minutes before your visit.")}</ul>
          </div>
          <div class="rag-section">
            <div class="rag-head">${icon("briefcase")}What to bring</div>
            <ul class="rag-list">${listHtml(data.what_to_bring, "Photo ID, insurance card, list of current medications.")}</ul>
          </div>
          ${sources ? `<div class="rag-section"><div class="rag-head">${icon("link")}Sources</div><div class="sources-pills">${sources}</div></div>` : ""}
          ${slotHtml}
          <div class="routing-note">This is a routing aid, not a diagnosis. Please consult a medical professional.</div>
        </div>`,
    });

    const book = row.querySelector(".btn-book-slot");
    if (book) book.addEventListener("click", () => bookSlot(book, book.getAttribute("data-slot-id"), row));
    row.querySelectorAll(".source-tag").forEach((t) =>
      t.addEventListener("click", () => openDocBySource(t.getAttribute("data-source"), t))
    );
  }

  function renderBooking(slot) {
    const row = addRow({
      role: "assistant", avatar: "check-circle", avatarClass: "avatar-ok",
      badge: "Appointment agent", badgeIcon: "calendar",
      body: `
        <div class="booking-confirmed-card">
          <div class="print-only">Apex Care Hospital: Appointment Voucher</div>
          <div class="booking-title">${icon("check-circle", "icon-lg")}Appointment booked</div>
          <div>Reference <span class="booking-ref-number">${esc(slot.booking_reference)}</span></div>
          <div class="booking-details">
            Patient: <strong>${esc(slot.patient_name)}</strong><br>
            Physician: <strong>${esc(slot.doctor)}</strong><br>
            Date and time: <strong>${esc(slot.date)} at ${esc(slot.time)}</strong><br>
            Location: <strong>${esc(slot.room)}</strong>
          </div>
          <button class="print-slip-btn" type="button">${icon("printer")}Print voucher</button>
        </div>`,
    });
    const card = row.querySelector(".booking-confirmed-card");
    row.querySelector(".print-slip-btn").addEventListener("click", () => {
      document.querySelectorAll(".print-me").forEach((n) => n.classList.remove("print-me"));
      card.classList.add("print-me");
      window.print();
    });
  }

  function renderResponse(data) {
    if (data.status === "urgent") renderUrgent(data);
    else if (data.status === "returning_check") renderReturning(data);
    else if (data.status === "routed") renderRouted(data);
    else renderIntake(data);
  }

  // ------------------------------------------------------------------ API actions
  function setBusy(busy) {
    isProcessing = busy;
    btnSend.disabled = busy;
    input.disabled = busy;
    btnSend.querySelector("svg use").setAttribute("href", busy ? "#i-loader" : "#i-send");
    btnSend.querySelector("svg").classList.toggle("icon-spin", busy);
    if (!busy) input.focus({ preventScroll: true });
  }

  async function sendMessage(text) {
    setBusy(true);
    addUser(text);
    showTyping();
    try {
      const data = await api("/api/chat", { method: "POST", body: { session_id: sessionId, message: text } });
      hideTyping();
      renderResponse(data);
      updateDashboard(data.patient_case, data.status);
    } catch (err) {
      hideTyping();
      addAssistantText("Your message did not go through. Check that the server is running, then send it again.", { error: true });
      input.value = text;                 // give the text back so nothing is lost
      console.error(err);
    } finally {
      setBusy(false);
    }
  }

  async function sendReturningChoice(choice) {
    setBusy(true);
    showTyping();
    try {
      const data = await api("/api/returning/choice", { method: "POST", body: { session_id: sessionId, choice } });
      hideTyping();
      renderResponse(data);
      updateDashboard(data.patient_case, data.status);
    } catch (err) {
      hideTyping();
      addAssistantText("Your choice could not be applied: " + err.message, { error: true });
    } finally {
      setBusy(false);
    }
  }

  async function bookSlot(btn, slotId, row) {
    btn.disabled = true;
    btn.innerHTML = `${icon("loader", "icon-spin")}Booking...`;
    try {
      const data = await api("/api/book", { method: "POST", body: { session_id: sessionId, slot_id: slotId } });
      const slot = data.booked_slot;
      // Turn the offer card into a booked state so it cannot be submitted twice.
      const offer = row.querySelector(".slot-offer-card");
      if (offer) offer.innerHTML = `<div><div class="slot-doctor">${esc(slot.doctor)}</div>${slotMeta(slot)}</div>
        <span class="badge badge-success">${icon("check")}&nbsp;Booked</span>`;
      renderBooking(slot);
      if (data.patient_case) updateDashboard(data.patient_case, "booked");
      toast("Appointment booked.", "success");
    } catch (err) {
      btn.disabled = false;
      btn.innerHTML = `${icon("calendar")}Book this slot`;
      toast("Booking failed: " + err.message, "error");
    }
  }

  // ------------------------------------------------------------------ dashboard
  const STEP_ICON = { idle: "circle", active: "loader", done: "check", halt: "alert", skipped: "minus" };

  function setStep(i, state) {
    const node = $(`step-${i}`);
    node.className = "step-node" + (state === "idle" ? "" : state === "halt" ? " urgent-stop" : ` ${state}`);
    $(`step-status-${i}`).innerHTML = icon(STEP_ICON[state], state === "active" ? "icon-spin" : "");
  }

  function updatePipeline(c, status) {
    const turns = (c.conversation_turns || []).length;
    if (status === "urgent") {
      setStep(1, "done"); setStep(2, "halt");
      for (let i = 3; i <= 6; i++) setStep(i, "skipped");
      $("pipeline-status-badge").textContent = "Halted: urgent";
      $("pipeline-status-badge").className = "badge badge-urgent";
      return;
    }
    setStep(1, c.intake_complete ? "done" : turns ? "active" : "idle");
    setStep(2, turns ? "done" : "idle");
    setStep(3, status === "returning_check" ? "active" : (c.phone || c.name) ? "done" : "idle");
    setStep(4, c.routed_department ? "done" : c.intake_complete && turns && status !== "returning_check" ? "active" : "idle");
    setStep(5, c.intake_instructions && c.intake_instructions.length ? "done" : "idle");
    setStep(6, c.booked_slot ? "done" : c.offered_slot ? "active" : "idle");
    const badge = $("pipeline-status-badge");
    badge.textContent = turns ? statusLabel(status) : "Ready";
    badge.className = "badge " + statusBadgeClass(status);
  }

  const statusLabel = (s) =>
    ({ intake: "Intake", returning_check: "Returning patient", routed: "Routed", booked: "Booked", urgent: "Urgent" }[s] || s);
  const statusBadgeClass = (s) =>
    ({ urgent: "badge-urgent", routed: "badge-active", booked: "badge-success" }[s] || "badge-neutral");

  function updateDashboard(c, status) {
    if (!c) return;
    $("case-status-badge").textContent = statusLabel(status);
    $("case-status-badge").className = "badge " + statusBadgeClass(status);
    $("meta-name").textContent = c.name || "—";
    $("meta-age-sex").textContent = `${c.age ? c.age + " yrs" : "—"} / ${c.sex || "—"}`;
    $("meta-phone").textContent = c.phone || "—";
    $("meta-duration").textContent = c.duration || "—";
    $("meta-concern").textContent = c.concern || "Waiting for the patient to describe it";

    const dept = $("meta-department");
    dept.textContent = c.routed_department || "Not routed yet";
    dept.classList.toggle("is-set", !!c.routed_department);
    const fileCard = dept.closest(".card");
    if (c.routed_department) { dept.dataset.dept = c.routed_department; fileCard.dataset.dept = c.routed_department; }
    else { delete dept.dataset.dept; delete fileCard.dataset.dept; }

    const block = $("meta-booking-block");
    if (c.booked_slot) {
      block.hidden = false;
      $("meta-booking").textContent = `${c.booked_slot.booking_reference}  |  ${c.booked_slot.date} ${c.booked_slot.time}`;
    } else {
      block.hidden = true;
    }
    renderAudit(c.audit_logs || []);
    updatePipeline(c, status);

    if (mainContent.getAttribute("data-view") === "chat" && getComputedStyle($("view-tabs")).display !== "none") {
      caseTabDot.hidden = false;
    }
  }

  function renderAudit(logs) {
    const box = $("audit-log-container");
    $("audit-count").textContent = `${logs.length} event${logs.length === 1 ? "" : "s"}`;
    if (!logs.length) {
      box.innerHTML = '<div class="audit-empty">Nothing yet. Send a message and every step shows up here.</div>';
      return;
    }
    box.innerHTML = [...logs].reverse().map((e) => `
      <details class="audit-item">
        <summary>
          <span><span class="audit-agent">${esc(e.agent)}</span> <span class="audit-step">${esc(e.step)}</span></span>
          <span class="audit-time">${esc(e.timestamp)}</span>
        </summary>
        <div class="audit-details">${esc(JSON.stringify(e.details, null, 2))}</div>
      </details>`).join("");
  }

  function resetDashboard() {
    updateDashboard({ conversation_turns: [], audit_logs: [] }, "intake");
    $("case-status-badge").textContent = "Intake";
    $("pipeline-status-badge").textContent = "Ready";
    $("pipeline-status-badge").className = "badge";
    caseTabDot.hidden = true;
  }

  // ------------------------------------------------------------------ session restore
  async function restoreSession() {
    try {
      const c = await api(`/api/session/${encodeURIComponent(sessionId)}`);
      const turns = c.conversation_turns || [];
      if (!turns.length) return false;

      const lastAssistantIdx = turns.map((t) => t.sender).lastIndexOf("assistant");
      turns.forEach((t, idx) => {
        if (t.sender === "patient") addUser(t.text);
        else if (idx !== lastAssistantIdx) addAssistantText(t.text);
      });

      if (lastAssistantIdx >= 0) {
        const text = turns[lastAssistantIdx].text;
        const data = {
          status: c.status, message: text, patient_case: c, department: c.routed_department,
          offered_slot: c.offered_slot, intake_instructions: c.intake_instructions,
          what_to_bring: c.what_to_bring, sources: c.sources, urgent_advisory: c.urgent_advisory,
          previous_department: c.previous_department,
        };
        if (c.status === "booked" && c.booked_slot) {
          renderRouted({ ...data, message: "You were routed to the " + c.routed_department + " department." }, { bookedSlot: c.booked_slot });
          renderBooking(c.booked_slot);
        } else if (c.status === "returning_check") {
          renderReturning(data, { pending: c.returning_choice === "pending" });
        } else {
          renderResponse(data);
        }
      }
      updateDashboard(c, c.status);
      return true;
    } catch (_) {
      return false;
    }
  }

  // ------------------------------------------------------------------ health / settings
  async function checkHealth() {
    const sys = $("system-status-pill");
    const ai = $("ai-status-pill");
    try {
      const h = await api("/api/health");
      sys.classList.remove("is-offline");
      $("system-status-text").textContent = "Backend online";
      if (h.gemini_configured) {
        ai.classList.remove("is-fallback");
        $("ai-status-text").textContent = h.gemini_model;
        ai.title = "Gemini API key is set. Model: " + h.gemini_model;
      } else {
        ai.classList.add("is-fallback");
        $("ai-status-text").textContent = "Fallback mode (no API key)";
        ai.title = "No Gemini API key is set, so the built-in rule-based fallback answers instead of Gemini.";
      }
      $("settings-chunks-count").textContent = h.vector_store_chunks;
      $("settings-embedding-model").textContent = h.embedding_model;
      $("input-model").value = h.gemini_model;
      const dl = $("model-options");
      if (![...dl.options].some((o) => o.value === h.gemini_model)) {
        const o = document.createElement("option");
        o.value = h.gemini_model;
        dl.appendChild(o);
      }
    } catch (err) {
      sys.classList.add("is-offline");
      $("system-status-text").textContent = "Backend offline";
    }
  }

  $("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const key = $("input-api-key").value.trim();
    const model = $("input-model").value.trim();
    try {
      await api("/api/config/api_key", { method: "POST", body: { api_key: key, model } });
      $("input-api-key").value = "";
      closeModal("modal-settings");
      await checkHealth();
      toast("Configuration saved.", "success");
    } catch (err) {
      toast("Could not save configuration: " + err.message, "error");
    }
  });

  // ------------------------------------------------------------------ records modal
  const tabPatients = $("tab-patients");
  const tabBookings = $("tab-bookings");
  const recordsBox = $("records-table-container");

  async function loadRecords() {
    recordsBox.innerHTML = '<div class="empty-state">Loading records...</div>';
    try {
      cachedRecords = await api("/api/records");
      tabPatients.classList.contains("active") ? renderPatients() : renderBookings();
    } catch (err) {
      recordsBox.innerHTML = `<div class="empty-state is-error">Could not load records: ${esc(err.message)}</div>`;
    }
  }
  function renderPatients() {
    const rows = cachedRecords.patients || [];
    if (!rows.length) { recordsBox.innerHTML = '<div class="empty-state">No patients registered yet.</div>'; return; }
    recordsBox.innerHTML = `<table class="records-table"><thead><tr>
      <th>Name</th><th>Phone</th><th>Age / Sex</th><th>Last department</th><th>Last visit</th><th>Visits</th><th>Concern</th></tr></thead><tbody>
      ${rows.map((p) => `<tr>
        <td><strong>${esc(p.name || "—")}</strong></td><td>${esc(p.phone || "—")}</td>
        <td>${p.age ? esc(p.age) + " yrs" : "—"} / ${esc(p.sex || "—")}</td>
        <td><span class="badge badge-active">${esc(p.last_department || "—")}</span></td>
        <td>${esc(p.last_visit_date || "—")}</td><td>${esc(p.visit_count || 1)}</td>
        <td class="cell-clip" title="${esc(p.concern_summary || "")}">${esc(p.concern_summary || "—")}</td></tr>`).join("")}
      </tbody></table>`;
  }
  function renderBookings() {
    const rows = cachedRecords.appointments || [];
    if (!rows.length) { recordsBox.innerHTML = '<div class="empty-state">No appointments booked yet.</div>'; return; }
    recordsBox.innerHTML = `<table class="records-table"><thead><tr>
      <th>Reference</th><th>Patient</th><th>Phone</th><th>Department</th><th>Physician</th><th>Slot</th><th>Room</th><th>Booked at</th></tr></thead><tbody>
      ${rows.map((b) => `<tr>
        <td class="cell-mono">${esc(b.booking_id)}</td><td>${esc(b.name)}</td><td>${esc(b.phone)}</td>
        <td><span class="badge badge-active">${esc(b.department)}</span></td><td>${esc(b.doctor)}</td>
        <td>${esc(b.slot_time)}</td><td>${esc(b.room)}</td><td class="cell-clip">${esc(b.booked_at || "")}</td></tr>`).join("")}
      </tbody></table>`;
  }
  tabPatients.addEventListener("click", () => { tabPatients.classList.add("active"); tabBookings.classList.remove("active"); renderPatients(); });
  tabBookings.addEventListener("click", () => { tabBookings.classList.add("active"); tabPatients.classList.remove("active"); renderBookings(); });

  // ------------------------------------------------------------------ knowledge base modal
  const slug = (t) => t.replace(/[^\w\s-]/g, "").trim().toLowerCase().replace(/[-\s]+/g, "-");

  function markdownToHtml(md) {
    const out = [];
    let inList = false;
    const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    const closeList = () => { if (inList) { out.push("</ul>"); inList = false; } };
    md.split("\n").forEach((raw) => {
      const line = raw.trimEnd();
      let m;
      if ((m = line.match(/^(#{1,3})\s+(.*)$/))) {
        closeList();
        out.push(`<h${m[1].length} id="${esc(slug(m[2]))}">${inline(m[2])}</h${m[1].length}>`);
      } else if ((m = line.match(/^\s*[-*]\s+(.*)$/))) {
        if (!inList) { out.push("<ul>"); inList = true; }
        out.push(`<li>${inline(m[1])}</li>`);
      } else if (line.trim() === "") {
        closeList();
      } else {
        closeList();
        out.push(`<p>${inline(line)}</p>`);
      }
    });
    closeList();
    return out.join("");
  }

  function showDoc(doc, anchor) {
    document.querySelectorAll(".doc-nav-item").forEach((n) => n.classList.toggle("active", n.dataset.file === doc.filename));
    $("docs-content").innerHTML = `<div class="doc-file">${esc(doc.filename)}</div>${markdownToHtml(doc.full_content || "")}`;
    if (anchor) {
      const el = $("docs-content").querySelector("#" + CSS.escape(anchor));
      if (el) el.scrollIntoView({ block: "start" });
    } else {
      $("docs-content").scrollTop = 0;
    }
  }

  async function loadDocs() {
    if (cachedDocs.length) return;
    try {
      const data = await api("/api/docs/list");
      cachedDocs = data.documents || [];
      const side = $("docs-sidebar");
      side.innerHTML = "";
      cachedDocs.forEach((d) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "doc-nav-item";
        b.dataset.file = d.filename;
        b.textContent = d.title || d.filename;
        b.addEventListener("click", () => showDoc(d));
        side.appendChild(b);
      });
    } catch (err) {
      $("docs-sidebar").innerHTML = `<div class="empty-state is-error">Could not load documents: ${esc(err.message)}</div>`;
    }
  }

  async function openDocBySource(sourceRef, trigger) {
    openModal("modal-docs", trigger);
    await loadDocs();
    const [filename, anchor] = sourceRef.split("#");
    const doc = cachedDocs.find((d) => d.filename === filename);
    if (doc) showDoc(doc, anchor);
  }

  // ------------------------------------------------------------------ wiring
  chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text || isProcessing) return;
    input.value = "";
    input.style.height = "auto";
    sendMessage(text);
  });

  input.addEventListener("input", () => {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 120) + "px";
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); chatForm.requestSubmit(); }
  });

  const PRESETS = {
    ortho: "Hello, my name is John Smith, age 42, Male, phone 9871234567. I have had sharp right knee joint pain for 3 weeks after running.",
    cardio: "Hello, I am Sarah Miller, 51 years old, Female, phone 9812345678. I have experienced occasional heart fluttering and palpitations for 2 weeks.",
    urgent: "I am experiencing sudden crushing chest pain radiating to my left arm and feeling dizzy.",
    ent: "My name is David Lee, 35M, phone 9923456789. I have had severe ear pressure, ringing, and pain for 4 days.",
    returning: "Hi, my name is Amit Sharma, phone is 9876543210. I am checking in.",
    derma: "I am Elena, 29F, phone 9834567890. I have developed a dry itchy red rash on both my elbows over the past 10 days.",
  };
  document.querySelectorAll(".chip").forEach((chip) =>
    chip.addEventListener("click", () => {
      input.value = PRESETS[chip.getAttribute("data-preset")] || "";
      input.dispatchEvent(new Event("input"));
      input.focus();
    })
  );

  $("btn-reset-session").addEventListener("click", async () => {
    if (!confirm("Start a new patient? The current conversation will be cleared.")) return;
    sessionId = newSessionId();
    localStorage.setItem(SESSION_KEY, sessionId);
    try { await api("/api/reset", { method: "POST", body: { session_id: sessionId } }); } catch (_) { /* new id is enough */ }
    messages.innerHTML = "";
    renderWelcome();
    resetDashboard();
    setView("chat");
    input.focus();
  });

  $("btn-open-records").addEventListener("click", (e) => { openModal("modal-records", e.currentTarget); loadRecords(); });
  $("btn-open-docs").addEventListener("click", async (e) => {
    openModal("modal-docs", e.currentTarget);
    await loadDocs();
    if (cachedDocs.length && !document.querySelector(".doc-nav-item.active")) showDoc(cachedDocs[0]);
  });
  $("btn-open-settings").addEventListener("click", (e) => { openModal("modal-settings", e.currentTarget); checkHealth(); });

  // Voice dictation (progressive enhancement)
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (SR) {
    const rec = new SR();
    rec.continuous = false;
    rec.interimResults = false;
    rec.lang = navigator.language || "en-US";
    rec.onstart = () => btnVoice.classList.add("is-listening");
    rec.onend = () => btnVoice.classList.remove("is-listening");
    rec.onerror = () => { btnVoice.classList.remove("is-listening"); toast("Voice input is unavailable right now.", "error"); };
    rec.onresult = (ev) => {
      input.value = (input.value + " " + ev.results[0][0].transcript).trim();
      input.dispatchEvent(new Event("input"));
    };
    btnVoice.addEventListener("click", () => { try { rec.start(); } catch (_) { /* already listening */ } });
  } else {
    btnVoice.hidden = true;
  }

  // ------------------------------------------------------------------ boot
  (async function init() {
    resetDashboard();
    checkHealth();
    const restored = await restoreSession();
    if (!restored) renderWelcome();
    scrollToBottom();
  })();
})();
