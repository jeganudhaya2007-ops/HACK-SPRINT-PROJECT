/* Shared API helper, toast notifications, badges, protected download, and EvidenceChainCard modal */
window.GenoAPI = {
  async request(path, options = {}, token = null) {
    const isForm = options.body instanceof FormData;
    const headers = { ...(options.headers || {}) };
    if (!isForm && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
    if (token) headers["Authorization"] = `Bearer ${token}`;
    const res = await fetch(path, { ...options, headers });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
    return data;
  },

  async downloadFile(path, filename, token) {
    const res = await fetch(path, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Download failed (${res.status})`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  escapeHtml(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  },

  toast(message, type = "info") {
    let wrap = document.querySelector(".toast-container");
    if (!wrap) {
      wrap = document.createElement("div");
      wrap.className = "toast-container";
      document.body.appendChild(wrap);
    }
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    wrap.appendChild(el);
    setTimeout(() => el.remove(), 3800);
  },

  statusBadge(status) {
    const s = String(status || "").toLowerCase();
    if (["approved", "granted", "allowed", "verified", "confirmed", "confirmed_by_patient", "reviewed_by_professional", "clinician_reviewed", "completed", "login_success", "referral_summary_ready"].includes(s)) {
      return `<span class="badge badge-ok">${this.escapeHtml(status)}</span>`;
    }
    if (["rejected", "denied", "expired", "withdrawn", "failed", "biometric_failed", "unauthorized_doctor", "unknown_card", "replay_rejected", "information_incomplete"].includes(s)) {
      return `<span class="badge badge-err">${this.escapeHtml(status)}</span>`;
    }
    if (["pending", "awaiting_consent", "simulated", "extracted", "needs_verification", "needs_review", "needs_manual_entry", "estimated", "additional_information_recommended", "edited_by_patient"].includes(s)) {
      return `<span class="badge badge-warn">${this.escapeHtml(status)}</span>`;
    }
    return `<span class="badge badge-info">${this.escapeHtml(status)}</span>`;
  },

  showEvidenceModal(obs) {
    const old = document.getElementById("gb-evidence-modal");
    if (old) old.remove();
    const history = Array.isArray(obs.edit_history) ? obs.edit_history : [];
    const div = document.createElement("div");
    div.id = "gb-evidence-modal";
    div.className = "modal-backdrop";
    div.innerHTML = `
      <div class="modal-card" role="dialog" aria-modal="true" aria-label="Evidence Chain Details">
        <div class="card-header">
          <h3 style="margin:0">Evidence Chain — Observation #${obs.id}</h3>
          <button class="btn btn-sm btn-secondary" id="gb-ev-close">Close</button>
        </div>
        <div class="evidence-flow">
          <span class="evidence-step">1. Source (${this.escapeHtml(obs.source_type)})</span>
          <span class="wf-arrow">→</span>
          <span class="evidence-step">2. Extracted</span>
          <span class="wf-arrow">→</span>
          <span class="evidence-step">3. Human Verification</span>
          <span class="wf-arrow">→</span>
          <span class="evidence-step">4. Professional Review</span>
        </div>
        <p><strong>Category:</strong> <code>${this.escapeHtml(obs.category)}</code></p>
        <p><strong>Extracted / Current Value:</strong> ${this.escapeHtml(obs.extracted_value)}</p>
        <p><strong>Original Statement:</strong><br/><em>"${this.escapeHtml(obs.original_statement)}"</em></p>
        <p><strong>Source Reference:</strong> ${this.escapeHtml(obs.source_type)} #${obs.source_id || "-"} · ${this.escapeHtml(obs.source_location || "-")}</p>
        <p><strong>Confidence:</strong> ${obs.confidence === null || obs.confidence === undefined ? "Not supplied by engine (never invented)" : this.escapeHtml(obs.confidence)}</p>
        <p><strong>Verification Status:</strong> ${this.statusBadge(obs.verification_status)}</p>
        <p><strong>Created:</strong> <span class="mono">${this.escapeHtml(obs.created_at)}</span><br/><strong>Updated:</strong> <span class="mono">${this.escapeHtml(obs.updated_at)}</span></p>
        ${obs.review_note ? `<div class="status-msg status-info"><strong>Professional note:</strong> ${this.escapeHtml(obs.review_note)}</div>` : ""}
        <h4 style="margin-top:14px">Edit &amp; Review History (${history.length})</h4>
        ${history.length
          ? `<ul>${history.map((h) => `<li class="muted"><span class="mono">${this.escapeHtml(h.ts)}</span> — <strong>${this.escapeHtml(h.actor)}</strong>: ${this.escapeHtml(h.action)} ${h.note ? "(" + this.escapeHtml(h.note) + ")" : ""}</li>`).join("")}</ul>`
          : `<p class="muted">No edits or reviews recorded yet.</p>`}
      </div>
    `;
    document.body.appendChild(div);
    div.querySelector("#gb-ev-close").onclick = () => div.remove();
    div.onclick = (e) => { if (e.target === div) div.remove(); };
  },
};
