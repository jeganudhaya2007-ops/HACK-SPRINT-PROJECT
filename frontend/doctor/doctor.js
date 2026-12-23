(() => {
  const TOKEN_KEY = "genosecure_doctor_token";
  let token = localStorage.getItem(TOKEN_KEY) || "";
  let activePatientId = null;
  let currentBundle = null;
  const $ = (id) => document.getElementById(id);

  function switchTab(name) {
    document.querySelectorAll(".sidebar .side-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${name}`));
    if (name === "knowledge") searchKnowledge();
  }

  function showSignedIn(on) {
    $("auth-view").classList.toggle("hidden", on);
    $("app-view").classList.toggle("hidden", !on);
  }

  async function openPatientBundle(patientId) {
    $("review-error").innerHTML = "";
    try {
      const b = await GenoAPI.request(`/api/gb/doctor/patients/${patientId}/bundle`, {}, token);
      activePatientId = patientId;
      currentBundle = b;
      $("review-header").textContent = `Reviewing: ${b.patient.full_name} (#${b.patient.id})`;
      $("review-sub").textContent = `Access basis: ${b.access_meta.basis} · Approved scope: ${b.access_meta.scope}`;
      $("review-body").classList.remove("hidden");
      $("doc-pdf-btn").disabled = false;
      $("end-session-btn").disabled = false;

      const ext = b.profile_ext || {};
      $("rv-profile").innerHTML = `
        <p><strong>Current Concerns:</strong> ${GenoAPI.escapeHtml(ext.current_concerns || "-")}</p>
        <p><strong>Past History:</strong> ${GenoAPI.escapeHtml(ext.past_history || "-")}</p>
        <p><strong>Allergies (reported):</strong> ${GenoAPI.escapeHtml(ext.allergies || "-")}</p>
        <p><strong>Language:</strong> <code>${GenoAPI.escapeHtml(ext.preferred_language || "en")}</code></p>
        <p class="muted">Distinguish patient-reported statements from professional assessment.</p>
      `;

      const r = b.readiness;
      $("rv-readiness").innerHTML = `
        ${r.safety_message ? `<div class="status-msg status-err">${GenoAPI.escapeHtml(r.safety_message)}</div>` : ""}
        <p>${GenoAPI.statusBadge(r.status)} <strong>${GenoAPI.escapeHtml(r.label)}</strong></p>
        <p class="muted">${GenoAPI.escapeHtml(r.why_this_result)}</p>
        <p><strong>Missing info prompts:</strong> ${(r.missing_information || []).join("; ") || "None"}</p>
        <div class="status-msg status-warn">${GenoAPI.escapeHtml(r.prototype_notice)}</div>
      `;

      $("rv-observations").innerHTML = b.observations.length
        ? b.observations.map((o) => `
          <div class="evidence-card">
            <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px">
              <div><span class="badge badge-info">${GenoAPI.escapeHtml(o.category)}</span> ${GenoAPI.statusBadge(o.verification_status)}</div>
              <div class="btn-row" style="margin:0">
                <button class="btn btn-sm btn-secondary" data-ev-open="${o.id}">Inspect Evidence</button>
                <button class="btn btn-sm btn-success" data-doc-review="${o.id}">Mark Reviewed</button>
              </div>
            </div>
            <p style="margin:6px 0 3px"><strong>${GenoAPI.escapeHtml(o.extracted_value)}</strong></p>
            <p class="muted" style="margin:0">Original: <em>"${GenoAPI.escapeHtml(o.original_statement)}"</em></p>
            ${o.review_note ? `<p class="muted" style="color:var(--ok);margin:4px 0 0">Review note: ${GenoAPI.escapeHtml(o.review_note)}</p>` : ""}
          </div>`).join("")
        : `<div class="empty-state">No observations recorded.</div>`;

      document.querySelectorAll("[data-ev-open]").forEach((btn) => {
        btn.onclick = () => {
          const obs = currentBundle.observations.find((x) => String(x.id) === btn.dataset.evOpen);
          if (obs) GenoAPI.showEvidenceModal(obs);
        };
      });
      document.querySelectorAll("[data-doc-review]").forEach((btn) => {
        btn.onclick = async () => {
          const note = prompt("Optional professional review note:", "Reviewed by clinician");
          if (note === null) return;
          try {
            await GenoAPI.request(`/api/gb/doctor/patients/${activePatientId}/observations/${btn.dataset.docReview}/review`, { method: "POST", body: JSON.stringify({ review_note: note }) }, token);
            GenoAPI.toast("Observation marked reviewed.", "ok");
            await openPatientBundle(activePatientId);
          } catch (e) { GenoAPI.toast(e.message, "err"); }
        };
      });

      $("rv-rx").innerHTML = b.prescriptions.length
        ? `<table><thead><tr><th>Medicine (as written)</th><th>Strength</th><th>Freq / Dur</th><th>Status</th></tr></thead><tbody>` +
          b.prescriptions.map((p) => `<tr><td>${GenoAPI.escapeHtml(p.medicine_name)}${p.clarity_warning ? `<div class="muted" style="color:var(--err);font-size:0.75rem">${GenoAPI.escapeHtml(p.clarity_warning)}</div>` : ""}</td><td>${GenoAPI.escapeHtml(p.strength_as_written)}</td><td>${GenoAPI.escapeHtml(p.frequency_as_written)} / ${GenoAPI.escapeHtml(p.duration_as_written)}</td><td>${GenoAPI.statusBadge(p.verification_status)}</td></tr>`).join("") + `</tbody></table>`
        : `<div class="empty-state">No prescriptions in permitted scope.</div>`;

      const invRows = b.investigations.map((i) => `<tr><td>${GenoAPI.escapeHtml(i.test_name)}</td><td class="mono">${GenoAPI.escapeHtml(i.value_as_written)} ${GenoAPI.escapeHtml(i.unit)}</td><td>${GenoAPI.escapeHtml(i.reference_range)}</td><td>${GenoAPI.statusBadge(i.verification_status)}</td></tr>`).join("");
      const genRows = b.genomic_reports.map((g) => `<tr><td><strong>${GenoAPI.escapeHtml(g.gene)}</strong> (${GenoAPI.escapeHtml(g.report_ref)})</td><td class="mono">${GenoAPI.escapeHtml(g.variant)}</td><td>${GenoAPI.escapeHtml(g.classification)}</td><td>${GenoAPI.statusBadge(g.verification_status)}</td></tr>`).join("");
      $("rv-inv").innerHTML = (invRows || genRows)
        ? `<table><thead><tr><th>Test / Gene</th><th>Value / Variant</th><th>Ref / Class</th><th>Status</th></tr></thead><tbody>${invRows}${genRows}</tbody></table>`
        : `<div class="empty-state">No investigations/genomic reports in approved scope.</div>`;

      $("rv-family").innerHTML = `
        <p><strong>Birth / Milestones:</strong> ${GenoAPI.escapeHtml(ext.birth_history || "-")} · ${GenoAPI.escapeHtml(ext.developmental_milestones || "-")}</p>
        <p><strong>Speech:</strong> ${GenoAPI.escapeHtml(ext.speech_development || "-")}</p>
        <hr style="border:0;border-top:1px solid var(--border);margin:10px 0" />
        ${b.family_history.map((f) => `<p style="margin:4px 0"><strong>${GenoAPI.escapeHtml(f.relationship)}:</strong> ${GenoAPI.escapeHtml(f.condition_name)} (${GenoAPI.escapeHtml(f.reported_age_onset || "N/A")}) ${GenoAPI.statusBadge(f.verification_status)}</p>`).join("") || `<p class="muted">No family history entries.</p>`}
      `;

      $("rv-timeline").innerHTML = b.timeline.length
        ? b.timeline.map((ev) => `<div class="tl-item"><span class="mono muted">${GenoAPI.escapeHtml(ev.event_date)}</span> ${GenoAPI.statusBadge(ev.date_precision)}<h4 style="margin:4px 0">${GenoAPI.escapeHtml(ev.title)}</h4><p class="muted" style="margin:0">${GenoAPI.escapeHtml(ev.description || "")}</p></div>`).join("")
        : `<div class="empty-state">No timeline events.</div>`;

      $("rv-notes").innerHTML = b.doctor_notes.length
        ? b.doctor_notes.map((n) => `<div style="padding:8px 0;border-bottom:1px solid var(--border)"><span class="badge badge-info">${GenoAPI.escapeHtml(n.note_type)}</span> <span class="badge badge-teal">${GenoAPI.escapeHtml(n.section)}</span> <span class="muted mono" style="font-size:0.75rem">${GenoAPI.escapeHtml(n.created_at)}</span><p style="margin:4px 0 0">${GenoAPI.escapeHtml(n.content)}</p></div>`).join("")
        : `<p class="muted">No professional notes added yet.</p>`;

      switchTab("review");
    } catch (err) {
      activePatientId = null;
      currentBundle = null;
      $("review-body").classList.add("hidden");
      $("doc-pdf-btn").disabled = true;
      $("end-session-btn").disabled = true;
      $("review-error").innerHTML = `<div class="status-msg status-err">${GenoAPI.escapeHtml(err.message)}</div>`;
      switchTab("review");
    }
  }

  async function searchKnowledge() {
    const q = $("kb-query").value.trim();
    try {
      const data = await GenoAPI.request(`/api/gb/knowledge/search?q=${encodeURIComponent(q)}`);
      if (!data.count) {
        $("kb-results").innerHTML = `<div class="status-msg status-warn">${GenoAPI.escapeHtml(data.message)}</div>`;
        return;
      }
      $("kb-results").innerHTML = `<div class="status-msg status-info" style="margin-bottom:12px">${GenoAPI.escapeHtml(data.disclaimer)}</div>` +
        data.results.map((r) => `
          <div class="evidence-card">
            <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px">
              <strong>${GenoAPI.escapeHtml(r.name)}</strong>
              <span class="mono badge badge-teal">${GenoAPI.escapeHtml(r.stable_id)}</span>
            </div>
            <p class="muted" style="margin:4px 0">Source: ${GenoAPI.escapeHtml(r.source_name)} · Version: ${GenoAPI.escapeHtml(r.source_version)} · Updated: ${GenoAPI.escapeHtml(r.updated_date)}</p>
            <p style="margin:4px 0"><strong>Genes:</strong> ${GenoAPI.escapeHtml(r.gene_associations || "-")} · <strong>HPO:</strong> ${GenoAPI.escapeHtml(r.hpo_ids || "-")} · <strong>Inheritance:</strong> ${GenoAPI.escapeHtml(r.inheritance || "-")}</p>
            <p class="muted" style="margin:4px 0">${GenoAPI.escapeHtml(r.evidence_note)}</p>
            <p class="muted" style="font-size:0.76rem;margin:2px 0">License: ${GenoAPI.escapeHtml(r.license_note)}</p>
          </div>`).join("");
    } catch (e) { GenoAPI.toast(e.message, "err"); }
  }

  async function loadDirectory(q = "") {
    const patients = await GenoAPI.request(`/api/doctor/patients/search?q=${encodeURIComponent(q)}`, {}, token);
    $("patients-table").innerHTML = patients.length
      ? `<table><thead><tr><th>ID</th><th>Name</th><th>Action</th></tr></thead><tbody>` +
        patients.map((p) => `<tr><td>#${p.id}</td><td>${GenoAPI.escapeHtml(p.full_name)}</td><td><button class="btn btn-sm btn-secondary" data-pick="${p.id}">Select</button></td></tr>`).join("") + `</tbody></table>`
      : `<div class="empty-state">No matching patients.</div>`;
    document.querySelectorAll("[data-pick]").forEach((btn) => {
      btn.onclick = () => {
        $("req-patient-id").value = btn.dataset.pick;
        $("view-patient-id").value = btn.dataset.pick;
      };
    });
  }

  async function loadAll() {
    const [profile, requests, logs] = await Promise.all([
      GenoAPI.request("/api/doctor/profile", {}, token),
      GenoAPI.request("/api/doctor/requests", {}, token),
      GenoAPI.request("/api/doctor/logs?limit=40", {}, token),
    ]);
    await loadDirectory($("search-input").value);

    $("doc-title").textContent = profile.full_name;
    $("doc-sub").textContent = `${profile.specialization} · ${profile.hospital} · License: ${profile.license_no}`;
    $("doc-auth-badge").innerHTML = profile.authorized
      ? '<span class="badge badge-ok">Authorized Clinician</span>'
      : '<span class="badge badge-err">Unauthorized Account</span>';

    $("doc-requests-table").innerHTML = requests.length
      ? `<table><thead><tr><th>ID</th><th>Patient</th><th>Scope</th><th>NFC</th><th>Bio*</th><th>Consent</th><th>Status</th><th>Action</th></tr></thead><tbody>` +
        requests.map((r) => `
          <tr>
            <td>#${r.id}</td><td>${GenoAPI.escapeHtml(r.patient_name)} (#${r.patient_id})</td><td><code>${GenoAPI.escapeHtml(r.scope)}</code></td>
            <td>${GenoAPI.statusBadge(r.nfc_verified ? "verified" : "pending")}</td>
            <td>${GenoAPI.statusBadge(r.biometric_verified ? "verified" : "pending")}</td>
            <td>${GenoAPI.statusBadge(r.consent_status)}</td><td>${GenoAPI.statusBadge(r.request_status)}</td>
            <td><button class="btn btn-sm btn-teal" data-open="${r.patient_id}">Review Case</button></td>
          </tr>`).join("") + `</tbody></table>`
      : `<div class="empty-state">No access requests yet.</div>`;

    document.querySelectorAll("[data-open]").forEach((btn) => {
      btn.onclick = () => {
        $("view-patient-id").value = btn.dataset.open;
        openPatientBundle(Number(btn.dataset.open));
      };
    });

    $("doc-logs-table").innerHTML = logs.length
      ? `<table><thead><tr><th>Time (UTC)</th><th>Result</th><th>Patient</th><th>Card</th><th>Reason</th></tr></thead><tbody>` +
        logs.map((l) => `<tr><td class="mono" style="font-size:0.75rem">${GenoAPI.escapeHtml(l.ts)}</td><td>${GenoAPI.statusBadge(l.result)}</td><td>${l.patient_id ? "#" + l.patient_id : "-"}</td><td class="mono">${GenoAPI.escapeHtml(l.card_id || "-")}</td><td>${GenoAPI.escapeHtml(l.reason || "-")}</td></tr>`).join("") + `</tbody></table>`
      : `<div class="empty-state">No activity yet.</div>`;
  }

  document.querySelectorAll(".sidebar .side-btn").forEach((b) => { b.onclick = () => switchTab(b.dataset.tab); });
  $("doctor-lang").onchange = (e) => window.GeneI18N.setLang(e.target.value);
  document.querySelectorAll("[data-doc-demo]").forEach((btn) => {
    btn.onclick = () => { $("doc-email").value = btn.dataset.docDemo; $("doc-password").value = "DoctorDemo@123"; };
  });

  $("doc-login-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const data = await GenoAPI.request("/api/auth/doctor/login", { method: "POST", body: JSON.stringify({ email: $("doc-email").value, password: $("doc-password").value }) });
      token = data.access_token;
      localStorage.setItem(TOKEN_KEY, token);
      showSignedIn(true);
      await loadAll();
    } catch (err) { $("doc-login-msg").innerHTML = `<div class="status-msg status-err">${GenoAPI.escapeHtml(err.message)}</div>`; }
  };

  $("req-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await GenoAPI.request("/api/doctor/requests", { method: "POST", body: JSON.stringify({ patient_id: Number($("req-patient-id").value), scope: $("req-scope").value, purpose: $("req-purpose").value, duration_minutes: Number($("req-duration").value) }) }, token);
      GenoAPI.toast(`Request #${res.request_id} sent to patient.`, "ok");
      await loadAll();
    } catch (err) { GenoAPI.toast(err.message, "err"); }
  };

  $("doc-note-form").onsubmit = async (e) => {
    e.preventDefault();
    if (!activePatientId) return;
    try {
      await GenoAPI.request(`/api/gb/doctor/patients/${activePatientId}/notes`, { method: "POST", body: JSON.stringify({ section: $("note-section").value, note_type: $("note-type").value, content: $("note-content").value }) }, token);
      $("note-content").value = "";
      GenoAPI.toast("Professional note saved.", "ok");
      await openPatientBundle(activePatientId);
    } catch (err) { GenoAPI.toast(err.message, "err"); }
  };

  $("search-btn").onclick = () => loadDirectory($("search-input").value).catch((e) => GenoAPI.toast(e.message, "err"));
  $("load-bundle-btn").onclick = () => openPatientBundle(Number($("view-patient-id").value));
  $("doc-pdf-btn").onclick = () => activePatientId && GenoAPI.downloadFile(`/api/gb/pdf/doctor/${activePatientId}`, `genebridge_doctor_patient_${activePatientId}.pdf`, token).then(() => GenoAPI.toast("Doctor PDF downloaded.", "ok")).catch((e) => GenoAPI.toast(e.message, "err"));
  $("end-session-btn").onclick = async () => {
    if (!activePatientId) return;
    await GenoAPI.request(`/api/gb/doctor/patients/${activePatientId}/end-session`, { method: "POST" }, token);
    GenoAPI.toast("Access session ended.", "ok");
    activePatientId = null;
    $("review-body").classList.add("hidden");
    $("doc-pdf-btn").disabled = true;
    $("end-session-btn").disabled = true;
    await loadAll();
  };
  $("kb-search-btn").onclick = searchKnowledge;
  $("doc-refresh-btn").onclick = () => loadAll().catch((e) => GenoAPI.toast(e.message, "err"));
  $("doc-logout-btn").onclick = () => { token = ""; localStorage.removeItem(TOKEN_KEY); showSignedIn(false); };

  if (token) {
    showSignedIn(true);
    loadAll().catch(() => { token = ""; localStorage.removeItem(TOKEN_KEY); showSignedIn(false); });
  }
})();
