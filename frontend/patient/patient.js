(() => {
  const TOKEN_KEY = "genosecure_patient_token";
  let token = localStorage.getItem(TOKEN_KEY) || "";
  let bundle = null;
  let selectedFile = null;
  let mediaRecorder = null;
  let audioChunks = [];
  let audioCtx = null;
  let analyser = null;
  let rafId = null;
  let recTimerId = null;
  let recStart = 0;
  let speechRec = null;
  let lastAudioBlob = null;

  const $ = (id) => document.getElementById(id);

  function switchTab(name) {
    document.querySelectorAll(".sidebar .side-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${name}`));
    if (name === "followup") loadNextQuestion();
  }

  function showSignedIn(on) {
    $("auth-view").classList.toggle("hidden", on);
    $("app-view").classList.toggle("hidden", !on);
  }

  function computeCompletion(b) {
    const ext = b.profile_ext || {};
    const checks = [
      Boolean(ext.current_concerns), Boolean(ext.past_history), Boolean(ext.allergies),
      b.family_history.length > 0, b.documents.length > 0, b.timeline.length > 0,
      b.observations.some((o) => ["confirmed_by_patient", "edited_by_patient", "reviewed_by_professional"].includes(o.verification_status)),
    ];
    return Math.round((checks.filter(Boolean).length / checks.length) * 100);
  }

  function renderReadiness(r, targetEl) {
    const safety = r.safety_message ? `<div class="status-msg status-err"><strong>Safety Notice:</strong> ${GenoAPI.escapeHtml(r.safety_message)}</div>` : "";
    targetEl.innerHTML = `
      ${safety}
      <p style="margin-top:6px">Status: ${GenoAPI.statusBadge(r.status)} <strong>${GenoAPI.escapeHtml(r.label)}</strong></p>
      <p class="muted">${GenoAPI.escapeHtml(r.why_this_result)}</p>
      <p><strong>Verified info contributed:</strong></p>
      <ul>${(r.verified_information_contributed || []).map((x) => `<li>${GenoAPI.escapeHtml(x)}</li>`).join("") || `<li class="muted">None yet</li>`}</ul>
      <p><strong>Missing information:</strong></p>
      <ul>${(r.missing_information || []).map((x) => `<li>${GenoAPI.escapeHtml(x)}</li>`).join("") || `<li class="muted">None missing</li>`}</ul>
      <p class="muted"><strong>Excluded unverified items:</strong> ${r.excluded_unverified_count} — ${GenoAPI.escapeHtml(r.excluded_note)}</p>
      <div class="status-msg status-warn">${GenoAPI.escapeHtml(r.prototype_notice)}</div>
    `;
  }

  let previewDocId = null;
  let previewObjectUrl = null;

  async function openDocPreview(docId) {
    const doc = (bundle.documents || []).find((d) => String(d.id) === String(docId));
    if (!doc) return;
    previewDocId = doc.id;
    $("doc-preview-title").textContent = `Preview: ${doc.display_name}`;
    $("doc-preview-ocr").value = doc.ocr_text || "";
    $("doc-preview-card").classList.remove("hidden");
    const media = $("doc-preview-media");
    media.innerHTML = `<p class="muted">Loading document preview...</p>`;
    if (previewObjectUrl) { URL.revokeObjectURL(previewObjectUrl); previewObjectUrl = null; }
    try {
      const res = await fetch(`/api/gb/documents/${doc.id}/file?inline=1`, { headers: { Authorization: `Bearer ${token}` } });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      previewObjectUrl = URL.createObjectURL(blob);
      const mime = (doc.mime_type || blob.type || "").toLowerCase();
      if (mime.startsWith("image/")) {
        media.innerHTML = `<img src="${previewObjectUrl}" alt="${GenoAPI.escapeHtml(doc.display_name)}" style="max-width:100%;max-height:360px;border-radius:6px;display:block;margin:0 auto" />`;
      } else if (mime === "application/pdf") {
        media.innerHTML = `<iframe src="${previewObjectUrl}" title="PDF Preview" style="width:100%;height:340px;border:0;border-radius:6px"></iframe>`;
      } else {
        const txt = await blob.text();
        media.innerHTML = `<pre class="mono" style="white-space:pre-wrap;font-size:0.8rem;margin:0;max-height:320px;overflow:auto">${GenoAPI.escapeHtml(txt)}</pre>`;
      }
    } catch (e) {
      media.innerHTML = `<div class="status-msg status-err">Preview unavailable: ${GenoAPI.escapeHtml(e.message)}</div>`;
    }
    $("doc-preview-card").scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderDocs() {
    const filter = $("doc-filter").value;
    const docs = (bundle.documents || []).filter((d) => filter === "all" || d.category === filter);
    $("docs-table").innerHTML = docs.length
      ? `<table><thead><tr><th>Document</th><th>Category</th><th>Date</th><th>OCR Status</th><th>Actions</th></tr></thead><tbody>` +
        docs.map((d) => `
          <tr>
            <td><strong>${GenoAPI.escapeHtml(d.display_name)}</strong>${d.ocr_warning ? `<div class="status-msg status-warn" style="margin-top:4px;font-size:0.78rem">${GenoAPI.escapeHtml(d.ocr_warning)}</div>` : ""}<div class="muted" style="font-size:0.78rem">${GenoAPI.escapeHtml((d.ocr_text || "").slice(0, 140))}</div></td>
            <td><code>${GenoAPI.escapeHtml(d.category)}</code></td>
            <td class="mono">${GenoAPI.escapeHtml(d.document_date || "-")}</td>
            <td>${GenoAPI.statusBadge(d.ocr_status)}<div class="muted" style="font-size:0.74rem">${GenoAPI.escapeHtml(d.ocr_engine)}</div></td>
            <td>
              <div class="btn-row" style="margin:0">
                <button class="btn btn-sm" data-prev-doc="${d.id}">Preview</button>
                <button class="btn btn-sm btn-secondary" data-dl-doc="${d.id}" data-dl-name="${GenoAPI.escapeHtml(d.display_name)}">Download</button>
                ${d.stored_filename ? `<button class="btn btn-sm btn-secondary" data-retry-doc="${d.id}">Retry OCR</button>` : ""}
                <button class="btn btn-sm btn-teal" data-extract-doc="${d.id}">Extract</button>
                <button class="btn btn-sm btn-danger" data-del-doc="${d.id}">Delete</button>
              </div>
            </td>
          </tr>`).join("") + `</tbody></table>`
      : `<div class="empty-state">No documents in this category yet. Upload a PDF, JPG, JPEG, PNG, or TXT file above.</div>`;

    document.querySelectorAll("[data-prev-doc]").forEach((btn) => {
      btn.onclick = () => openDocPreview(btn.dataset.prevDoc);
    });
    document.querySelectorAll("[data-dl-doc]").forEach((btn) => {
      btn.onclick = () => GenoAPI.downloadFile(`/api/gb/documents/${btn.dataset.dlDoc}/file`, btn.dataset.dlName, token).catch((e) => GenoAPI.toast(e.message, "err"));
    });
    document.querySelectorAll("[data-retry-doc]").forEach((btn) => {
      btn.onclick = async () => {
        try {
          const r = await GenoAPI.request(`/api/gb/documents/${btn.dataset.retryDoc}/retry-ocr`, { method: "POST" }, token);
          GenoAPI.toast(`Retry finished: ${r.ocr_status}`, r.ocr_status === "completed" ? "ok" : "info");
          await loadAll();
        } catch (e) { GenoAPI.toast(e.message, "err"); }
      };
    });
    document.querySelectorAll("[data-extract-doc]").forEach((btn) => {
      btn.onclick = async () => {
        const doc = bundle.documents.find((d) => String(d.id) === btn.dataset.extractDoc);
        if (!doc || !doc.ocr_text) { openDocPreview(btn.dataset.extractDoc); GenoAPI.toast("No OCR text yet — enter/paste text in the preview box.", "err"); return; }
        try {
          const r = await GenoAPI.request("/api/gb/extract", { method: "POST", body: JSON.stringify({ text: doc.ocr_text, source_type: "document", source_id: doc.id, source_location: doc.display_name }) }, token);
          GenoAPI.toast(`Extracted ${r.extracted_count} observation(s) for verification.`, "ok");
          await loadAll();
          switchTab("verify");
        } catch (e) { GenoAPI.toast(e.message, "err"); }
      };
    });
    document.querySelectorAll("[data-del-doc]").forEach((btn) => {
      btn.onclick = async () => {
        if (!confirm("Delete this document record?")) return;
        try {
          await GenoAPI.request(`/api/gb/documents/${btn.dataset.delDoc}`, { method: "DELETE" }, token);
          if (String(previewDocId) === String(btn.dataset.delDoc)) $("doc-preview-card").classList.add("hidden");
          GenoAPI.toast("Document deleted.", "ok");
          await loadAll();
        } catch (e) { GenoAPI.toast(e.message, "err"); }
      };
    });
  }

  function renderTimeline() {
    const f = $("tl-filter").value;
    const events = (bundle.timeline || []).filter((e) => f === "all" || e.event_type === f);
    $("tl-list").innerHTML = events.length
      ? events.map((ev) => `
        <div class="tl-item">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px">
            <div>
              <span class="mono muted">${GenoAPI.escapeHtml(ev.event_date)}</span>
              ${GenoAPI.statusBadge(ev.date_precision)}
              <span class="badge badge-info">${GenoAPI.escapeHtml(ev.event_type)}</span>
            </div>
            <div>${GenoAPI.statusBadge(ev.verification_status)} <button class="btn btn-sm btn-danger" data-del-tl="${ev.id}">Delete</button></div>
          </div>
          <h4 style="margin:6px 0 3px">${GenoAPI.escapeHtml(ev.title)}</h4>
          <p class="muted" style="margin:0">${GenoAPI.escapeHtml(ev.description || "")}</p>
        </div>`).join("")
      : `<div class="empty-state">No timeline events match this filter.</div>`;

    document.querySelectorAll("[data-del-tl]").forEach((btn) => {
      btn.onclick = async () => {
        if (!confirm("Delete this timeline event?")) return;
        try {
          await GenoAPI.request(`/api/gb/timeline/${btn.dataset.delTl}`, { method: "DELETE" }, token);
          GenoAPI.toast("Timeline event removed.", "ok");
          await loadAll();
        } catch (e) { GenoAPI.toast(e.message, "err"); }
      };
    });
  }

  async function loadNextQuestion() {
    const lang = window.GeneI18N.lang;
    const data = await GenoAPI.request(`/api/gb/questions/next?lang=${lang}`, {}, token);
    $("fq-progress").textContent = `${data.answered} / ${data.total} answered`;
    if (data.done || !data.question) {
      $("fq-box").innerHTML = `<div class="status-msg status-ok">All follow-up questions have been answered or skipped. Check your Referral Readiness tab!</div>`;
      return;
    }
    const q = data.question;
    $("fq-box").innerHTML = `
      <span class="badge badge-teal">${GenoAPI.escapeHtml(q.category)}</span>
      <h3 style="margin:10px 0 6px">${GenoAPI.escapeHtml(q.text)}</h3>
      <p class="muted">${GenoAPI.escapeHtml(q.explanation)}</p>
      <label for="fq-text">Optional details (text)</label>
      <input id="fq-text" placeholder="Add brief details if helpful..." />
      <div class="btn-row">
        <button class="btn btn-success btn-sm" data-ans="yes">Yes</button>
        <button class="btn btn-danger btn-sm" data-ans="no">No</button>
        <button class="btn btn-secondary btn-sm" data-ans="not_sure">Not sure</button>
        <button class="btn btn-secondary btn-sm" data-ans="prefer_not_to_answer">Prefer not to answer</button>
        <button class="btn btn-secondary btn-sm" data-ans="skip">Skip</button>
      </div>
    `;
    document.querySelectorAll("[data-ans]").forEach((btn) => {
      btn.onclick = async () => {
        try {
          await GenoAPI.request("/api/gb/questions/answer", {
            method: "POST",
            body: JSON.stringify({ question_code: q.code, answer_choice: btn.dataset.ans, answer_text: $("fq-text").value, language: lang, source: "text" }),
          }, token);
          GenoAPI.toast("Answer saved.", "ok");
          await loadAll();
          await loadNextQuestion();
        } catch (e) { GenoAPI.toast(e.message, "err"); }
      };
    });
  }

  async function loadAll() {
    const [b, profile, requests, logs] = await Promise.all([
      GenoAPI.request("/api/gb/patient/bundle", {}, token),
      GenoAPI.request("/api/patient/profile", {}, token),
      GenoAPI.request("/api/patient/requests", {}, token),
      GenoAPI.request("/api/patient/logs?limit=40", {}, token),
    ]);
    bundle = b;

    const comp = computeCompletion(b);
    const pendingObs = b.observations.filter((o) => o.verification_status === "needs_verification").length;
    const pendingReq = requests.filter((r) => r.consent_status === "pending").length;

    $("welcome-title").textContent = `Welcome, ${b.patient.full_name}`;
    $("welcome-sub").textContent = `${b.patient.email} · Patient ID #${b.patient.id}`;
    $("kpi-completion").textContent = `${comp}%`;
    $("completion-bar").style.width = `${comp}%`;
    $("kpi-unverified").textContent = pendingObs;
    $("kpi-docs").textContent = b.documents.length;
    $("kpi-pending-req").textContent = pendingReq;
    $("cnt-docs").textContent = b.documents.length;
    $("cnt-pending-obs").textContent = pendingObs;
    $("cnt-req").textContent = pendingReq;

    renderReadiness(b.readiness, $("overview-readiness"));
    renderReadiness(b.readiness, $("referral-box"));

    $("overview-activity").innerHTML = logs.slice(0, 6).length
      ? logs.slice(0, 6).map((l) => `<div style="padding:7px 0;border-bottom:1px solid var(--border)">${GenoAPI.statusBadge(l.result)} <span class="muted mono" style="font-size:0.75rem">${GenoAPI.escapeHtml(l.ts)}</span><div class="muted">${GenoAPI.escapeHtml(l.reason || "-")}</div></div>`).join("")
      : `<div class="empty-state">No activity yet.</div>`;

    // Voice list
    $("voice-list").innerHTML = b.voice_notes.length
      ? `<table><thead><tr><th>ID</th><th>Language</th><th>Transcript</th><th>Status</th><th>Confidence</th></tr></thead><tbody>` +
        b.voice_notes.map((v) => `<tr><td>#${v.id}</td><td><code>${GenoAPI.escapeHtml(v.detected_language)}</code></td><td>${GenoAPI.escapeHtml(v.original_transcript)}<div class="muted" style="font-size:0.75rem">${GenoAPI.escapeHtml(v.engine_note)}</div></td><td>${GenoAPI.statusBadge(v.processing_status)}</td><td>${v.confidence === null ? "N/A" : v.confidence}</td></tr>`).join("") + `</tbody></table>`
      : `<div class="empty-state">No voice transcripts saved yet.</div>`;

    renderDocs();

    $("rx-table").innerHTML = b.prescriptions.length
      ? b.prescriptions.map((p) => `
        <div class="evidence-card" style="border-left-color:${p.clarity_warning ? "var(--warn)" : "var(--teal)"}">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;align-items:center">
            <strong>${GenoAPI.escapeHtml(p.medicine_name)}</strong>
            ${GenoAPI.statusBadge(p.verification_status)}
          </div>
          <p class="muted" style="margin:5px 0">
            Strength: <strong>${GenoAPI.escapeHtml(p.strength_as_written || "Not specified")}</strong> ·
            Dose: <strong>${GenoAPI.escapeHtml(p.dosage_as_written || "Not specified")}</strong> ·
            Frequency: <strong>${GenoAPI.escapeHtml(p.frequency_as_written || "Not specified")}</strong> ·
            Duration: <strong>${GenoAPI.escapeHtml(p.duration_as_written || "Not specified")}</strong>
          </p>
          <p class="muted" style="font-size:0.78rem;margin:2px 0">
            Prescriber: ${GenoAPI.escapeHtml(p.prescriber || "Not specified")} · Date: ${GenoAPI.escapeHtml(p.prescription_date || "Not specified")}
            ${p.document_id ? ` · <button class="btn btn-sm btn-secondary" style="padding:1px 6px;font-size:0.72rem" data-rx-doc="${p.document_id}">View Source Doc #${p.document_id}</button>` : ""}
          </p>
          ${p.clarity_warning ? `<div class="status-msg status-warn" style="font-size:0.78rem;margin-top:6px">${GenoAPI.escapeHtml(p.clarity_warning)}</div>` : ""}
          <div class="btn-row">
            <button class="btn btn-sm btn-success" data-rx-act="${p.id}" data-act="confirm">Confirm</button>
            <button class="btn btn-sm btn-secondary" data-rx-act="${p.id}" data-act="edit">Edit</button>
            <button class="btn btn-sm btn-danger" data-rx-act="${p.id}" data-act="reject">Reject</button>
          </div>
        </div>`).join("")
      : `<div class="empty-state">No prescriptions recorded yet. Upload a prescription or use the parser above.</div>`;

    document.querySelectorAll("[data-rx-doc]").forEach((btn) => {
      btn.onclick = () => openDocPreview(btn.dataset.rxDoc);
    });
    document.querySelectorAll("[data-rx-act]").forEach((btn) => {
      btn.onclick = async () => {
        const id = btn.dataset.rxAct;
        const act = btn.dataset.act;
        const rx = b.prescriptions.find((x) => String(x.id) === id);
        let payload = { action: act };
        if (act === "edit" && rx) {
          const m = prompt("Medicine name (as written):", rx.medicine_name);
          if (m === null) return;
          const s = prompt("Strength (leave blank if unclear):", rx.strength_as_written || "");
          const f = prompt("Frequency (leave blank if unclear):", rx.frequency_as_written || "");
          const d = prompt("Duration (leave blank if unclear):", rx.duration_as_written || "");
          payload = { action: "edit", medicine_name: m, strength_as_written: s ?? "", frequency_as_written: f ?? "", duration_as_written: d ?? "" };
        }
        try {
          await GenoAPI.request(`/api/gb/prescriptions/${id}`, { method: "PUT", body: JSON.stringify(payload) }, token);
          GenoAPI.toast(`Prescription #${id} updated (${act}).`, "ok");
          await loadAll();
        } catch (e) { GenoAPI.toast(e.message, "err"); }
      };
    });

    $("inv-table").innerHTML = b.investigations.length
      ? `<table><thead><tr><th>Test</th><th>Value</th><th>Reference</th><th>Date</th><th>Status</th></tr></thead><tbody>` +
        b.investigations.map((i) => `<tr><td>${GenoAPI.escapeHtml(i.test_name)}</td><td class="mono">${GenoAPI.escapeHtml(i.value_as_written)} ${GenoAPI.escapeHtml(i.unit)}</td><td>${GenoAPI.escapeHtml(i.reference_range)}</td><td class="mono">${GenoAPI.escapeHtml(i.test_date)}</td><td>${GenoAPI.statusBadge(i.verification_status)}</td></tr>`).join("") + `</tbody></table>`
      : `<div class="empty-state">No investigations recorded.</div>`;

    // Observations / Evidence chain
    $("obs-list").innerHTML = b.observations.length
      ? b.observations.map((o) => `
        <div class="evidence-card">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;align-items:center">
            <div><span class="badge badge-info">${GenoAPI.escapeHtml(o.category)}</span> ${GenoAPI.statusBadge(o.verification_status)}</div>
            <button class="btn btn-sm btn-secondary" data-ev-open="${o.id}">Inspect Evidence Chain</button>
          </div>
          <p style="margin:8px 0 4px"><strong>${GenoAPI.escapeHtml(o.extracted_value)}</strong></p>
          <p class="muted" style="margin:0">Source: <em>"${GenoAPI.escapeHtml(o.original_statement)}"</em> (${GenoAPI.escapeHtml(o.source_type)} #${o.source_id || "-"})</p>
          <div class="btn-row">
            <button class="btn btn-sm btn-success" data-verify="${o.id}" data-act="confirm">Confirm</button>
            <button class="btn btn-sm btn-secondary" data-verify="${o.id}" data-act="edit">Edit</button>
            <button class="btn btn-sm btn-danger" data-verify="${o.id}" data-act="reject">Reject</button>
          </div>
        </div>`).join("")
      : `<div class="empty-state">No extracted observations yet. Use Voice &amp; Story Intake or Documents to extract.</div>`;

    document.querySelectorAll("[data-ev-open]").forEach((btn) => {
      btn.onclick = () => {
        const obs = b.observations.find((x) => String(x.id) === btn.dataset.evOpen);
        if (obs) GenoAPI.showEvidenceModal(obs);
      };
    });
    document.querySelectorAll("[data-verify]").forEach((btn) => {
      btn.onclick = async () => {
        const act = btn.dataset.act;
        let newVal = null;
        if (act === "edit") {
          const obs = b.observations.find((x) => String(x.id) === btn.dataset.verify);
          newVal = prompt("Edit observation value:", obs ? obs.extracted_value : "");
          if (!newVal) return;
        }
        try {
          await GenoAPI.request(`/api/gb/observations/${btn.dataset.verify}/verify`, { method: "POST", body: JSON.stringify({ action: act, new_value: newVal }) }, token);
          GenoAPI.toast(`Observation updated (${act}).`, "ok");
          await loadAll();
        } catch (e) { GenoAPI.toast(e.message, "err"); }
      };
    });

    renderTimeline();

    // Extended profile form fill
    const ext = b.profile_ext || {};
    $("pe-lang").value = ext.preferred_language || "en";
    $("pe-sex").value = ext.sex_optional || "";
    $("pe-gname").value = ext.guardian_name || "";
    $("pe-grel").value = ext.guardian_relation || "";
    $("pe-concerns").value = ext.current_concerns || "";
    $("pe-past").value = ext.past_history || "";
    $("pe-allergies").value = ext.allergies || "";
    $("pe-birth").value = ext.birth_history || "";
    $("pe-mile").value = ext.developmental_milestones || "";
    $("pe-speech").value = ext.speech_development || "";

    $("family-list").innerHTML = b.family_history.length
      ? b.family_history.map((f) => `<div style="padding:8px 0;border-bottom:1px solid var(--border)"><strong>${GenoAPI.escapeHtml(f.relationship)}</strong>: ${GenoAPI.escapeHtml(f.condition_name)} (${GenoAPI.escapeHtml(f.reported_age_onset || "onset N/A")}) ${GenoAPI.statusBadge(f.verification_status)}</div>`).join("")
      : `<div class="empty-state">No family history added.</div>`;

    $("genomic-table").innerHTML = b.genomic_reports.length
      ? `<table><thead><tr><th>Ref</th><th>Gene</th><th>Variant</th><th>Classification</th><th>Status</th></tr></thead><tbody>` +
        b.genomic_reports.map((g) => `<tr><td class="mono">${GenoAPI.escapeHtml(g.report_ref)}</td><td><strong>${GenoAPI.escapeHtml(g.gene)}</strong></td><td class="mono">${GenoAPI.escapeHtml(g.variant)}</td><td>${GenoAPI.escapeHtml(g.classification)}</td><td>${GenoAPI.statusBadge(g.verification_status)}</td></tr>`).join("") + `</tbody></table>`
      : `<div class="empty-state">No genomic reports linked.</div>`;

    // Requests, Cards & Logs
    $("requests-table").innerHTML = requests.length
      ? `<table><thead><tr><th>ID</th><th>Doctor</th><th>Scope</th><th>NFC</th><th>Bio*</th><th>Consent</th><th>Overall</th><th>Actions</th></tr></thead><tbody>` +
        requests.map((r) => `
          <tr>
            <td>#${r.id}</td><td>${GenoAPI.escapeHtml(r.doctor_name)}</td><td><code>${GenoAPI.escapeHtml(r.scope)}</code></td>
            <td>${GenoAPI.statusBadge(r.nfc_verified ? "verified" : "pending")}</td>
            <td>${GenoAPI.statusBadge(r.biometric_verified ? "verified" : "pending")}</td>
            <td>${GenoAPI.statusBadge(r.consent_status)}</td><td>${GenoAPI.statusBadge(r.request_status)}</td>
            <td><div class="btn-row" style="margin:0">
              ${r.consent_status === "pending" ? `<button class="btn btn-sm btn-success" data-decide="${r.id}" data-val="approve">Approve</button><button class="btn btn-sm btn-danger" data-decide="${r.id}" data-val="reject">Reject</button>` : ""}
              ${r.consent_status === "approved" ? `<button class="btn btn-sm btn-danger" data-withdraw="${r.id}">Withdraw</button>` : ""}
            </div></td>
          </tr>`).join("") + `</tbody></table>`
      : `<div class="empty-state">No doctor access requests yet.</div>`;

    document.querySelectorAll("[data-decide]").forEach((btn) => {
      btn.onclick = async () => {
        try {
          await GenoAPI.request(`/api/patient/requests/${btn.dataset.decide}/decision`, { method: "POST", body: JSON.stringify({ decision: btn.dataset.val }) }, token);
          GenoAPI.toast(`Consent ${btn.dataset.val}d.`, "ok");
          await loadAll();
        } catch (e) { GenoAPI.toast(e.message, "err"); }
      };
    });
    document.querySelectorAll("[data-withdraw]").forEach((btn) => {
      btn.onclick = async () => {
        try {
          await GenoAPI.request(`/api/patient/requests/${btn.dataset.withdraw}/withdraw`, { method: "POST" }, token);
          GenoAPI.toast("Consent withdrawn immediately.", "ok");
          await loadAll();
        } catch (e) { GenoAPI.toast(e.message, "err"); }
      };
    });

    $("cards-table").innerHTML = (profile.cards || []).map((c) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid var(--border)">
        <div><span class="mono"><strong>${GenoAPI.escapeHtml(c.card_id)}</strong></span> <div class="muted">${GenoAPI.escapeHtml(c.label)}</div></div>
        <div>${c.active ? '<span class="badge badge-ok">active</span>' : '<span class="badge badge-err">inactive</span>'}
          <button class="btn btn-sm ${c.active ? "btn-danger" : "btn-success"}" data-toggle-card="${GenoAPI.escapeHtml(c.card_id)}" data-next="${c.active ? "0" : "1"}">${c.active ? "Deactivate" : "Activate"}</button></div>
      </div>`).join("") || `<div class="empty-state">No cards registered.</div>`;

    document.querySelectorAll("[data-toggle-card]").forEach((btn) => {
      btn.onclick = async () => {
        try {
          await GenoAPI.request(`/api/patient/cards/${btn.dataset.toggleCard}/toggle`, { method: "POST", body: JSON.stringify({ active: btn.dataset.next === "1" }) }, token);
          GenoAPI.toast("NFC card status updated.", "ok");
          await loadAll();
        } catch (e) { GenoAPI.toast(e.message, "err"); }
      };
    });

    $("history-table").innerHTML = logs.length
      ? `<table><thead><tr><th>Time (UTC)</th><th>Result</th><th>Actor</th><th>Reason</th></tr></thead><tbody>` +
        logs.map((l) => `<tr><td class="mono" style="font-size:0.75rem">${GenoAPI.escapeHtml(l.ts)}</td><td>${GenoAPI.statusBadge(l.result)}</td><td>${GenoAPI.escapeHtml(l.actor_role)}</td><td>${GenoAPI.escapeHtml(l.reason || "-")}</td></tr>`).join("") + `</tbody></table>`
      : `<div class="empty-state">No access logs.</div>`;
  }

  // ---- Real Voice Recording & Waveform ----
  function drawIdleWave() {
    const c = $("waveform-canvas");
    if (!c) return;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#0b1f33";
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.strokeStyle = "#0d9488";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(0, c.height / 2);
    ctx.lineTo(c.width, c.height / 2);
    ctx.stroke();
  }

  function animateWave() {
    const c = $("waveform-canvas");
    const ctx = c.getContext("2d");
    const arr = new Uint8Array(analyser.frequencyBinCount);
    const step = () => {
      analyser.getByteTimeDomainData(arr);
      ctx.fillStyle = "#0b1f33";
      ctx.fillRect(0, 0, c.width, c.height);
      ctx.strokeStyle = "#2dd4bf";
      ctx.lineWidth = 2;
      ctx.beginPath();
      const slice = c.width / arr.length;
      for (let i = 0; i < arr.length; i++) {
        const y = (arr[i] / 128.0) * (c.height / 2);
        if (i === 0) ctx.moveTo(0, y);
        else ctx.lineTo(i * slice, y);
      }
      ctx.stroke();
      rafId = requestAnimationFrame(step);
    };
    step();
  }

  async function startRecording() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    $("speech-support-note").textContent = SR
      ? "Browser SpeechRecognition available for live preview. Confidence is never invented if omitted by engine."
      : "Browser SpeechRecognition is unavailable — real audio recording still works, or type/edit transcript manually below.";
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      audioChunks = [];
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.ondataavailable = (e) => { if (e.data.size > 0) audioChunks.push(e.data); };
      mediaRecorder.onstop = () => {
        lastAudioBlob = new Blob(audioChunks, { type: "audio/webm" });
        stream.getTracks().forEach((t) => t.stop());
      };
      mediaRecorder.start();

      audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      const src = audioCtx.createMediaStreamSource(stream);
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      animateWave();

      recStart = Date.now();
      $("rec-status").textContent = "Recording";
      $("rec-dot").classList.add("pulse");
      $("start-rec-btn").disabled = true;
      $("stop-rec-btn").disabled = false;
      recTimerId = setInterval(() => {
        const sec = Math.floor((Date.now() - recStart) / 1000);
        $("rec-timer").textContent = `${String(Math.floor(sec / 60)).padStart(2, "0")}:${String(sec % 60).padStart(2, "0")}`;
      }, 300);

      if (SR) {
        speechRec = new SR();
        speechRec.lang = $("voice-lang").value;
        speechRec.continuous = true;
        speechRec.interimResults = false;
        speechRec.onresult = (ev) => {
          const added = Array.from(ev.results).slice(ev.resultIndex).map((r) => r[0].transcript).join(" ");
          $("story-text").value = ($("story-text").value + " " + added).trim();
        };
        speechRec.start();
      }
    } catch (err) {
      $("speech-support-note").textContent = `Microphone access unavailable (${err.message}). Use the text box below instead.`;
      GenoAPI.toast("Microphone unavailable — text fallback ready.", "err");
    }
  }

  function stopRecording() {
    if (mediaRecorder && mediaRecorder.state !== "inactive") mediaRecorder.stop();
    if (speechRec) { try { speechRec.stop(); } catch (_) {} }
    if (rafId) cancelAnimationFrame(rafId);
    if (recTimerId) clearInterval(recTimerId);
    if (audioCtx) { try { audioCtx.close(); } catch (_) {} }
    drawIdleWave();
    $("rec-status").textContent = "Stopped (ready to save)";
    $("rec-dot").classList.remove("pulse");
    $("start-rec-btn").disabled = false;
    $("stop-rec-btn").disabled = true;
  }

  // ---- Event Wiring ----
  document.querySelectorAll(".sidebar .side-btn").forEach((b) => { b.onclick = () => switchTab(b.dataset.tab); });
  $("patient-lang").onchange = (e) => window.GeneI18N.setLang(e.target.value, () => {
    if (!$("tab-followup").classList.contains("hidden")) loadNextQuestion();
  });
  document.querySelectorAll("[data-demo-login]").forEach((btn) => {
    btn.onclick = () => {
      $("login-email").value = btn.dataset.demoLogin;
      $("login-password").value = "PatientDemo@123";
    };
  });

  $("login-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const data = await GenoAPI.request("/api/auth/patient/login", { method: "POST", body: JSON.stringify({ email: $("login-email").value, password: $("login-password").value }) });
      token = data.access_token;
      localStorage.setItem(TOKEN_KEY, token);
      showSignedIn(true);
      await loadAll();
      drawIdleWave();
    } catch (err) { $("login-msg").innerHTML = `<div class="status-msg status-err">${GenoAPI.escapeHtml(err.message)}</div>`; }
  };

  $("reg-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const data = await GenoAPI.request("/api/auth/patient/register", { method: "POST", body: JSON.stringify({ full_name: $("reg-name").value, email: $("reg-email").value, password: $("reg-password").value, card_id: $("reg-card").value || null }) });
      token = data.access_token;
      localStorage.setItem(TOKEN_KEY, token);
      showSignedIn(true);
      await loadAll();
      drawIdleWave();
    } catch (err) { $("reg-msg").innerHTML = `<div class="status-msg status-err">${GenoAPI.escapeHtml(err.message)}</div>`; }
  };

  $("start-rec-btn").onclick = startRecording;
  $("stop-rec-btn").onclick = stopRecording;
  $("retry-rec-btn").onclick = () => { lastAudioBlob = null; $("story-text").value = ""; $("rec-timer").textContent = "00:00"; $("rec-status").textContent = "Idle"; drawIdleWave(); };

  $("save-transcript-btn").onclick = async () => {
    const txt = $("story-text").value.trim();
    if (!txt) { GenoAPI.toast("Enter or record text first.", "err"); return; }
    try {
      if (lastAudioBlob) {
        const fd = new FormData();
        fd.append("file", lastAudioBlob, "recording.webm");
        fd.append("transcript", txt);
        fd.append("consented_storage", $("consent-audio-store").checked ? "1" : "0");
        await GenoAPI.request("/api/gb/voice/upload", { method: "POST", body: fd }, token);
        lastAudioBlob = null;
      } else {
        await GenoAPI.request("/api/gb/voice/transcript", { method: "POST", body: JSON.stringify({ original_transcript: txt }) }, token);
      }
      GenoAPI.toast("Transcript saved.", "ok");
      await loadAll();
    } catch (e) { GenoAPI.toast(e.message, "err"); }
  };

  $("extract-story-btn").onclick = async () => {
    const txt = $("story-text").value.trim();
    if (!txt) { GenoAPI.toast("Enter or record text first.", "err"); return; }
    try {
      const r = await GenoAPI.request("/api/gb/extract", { method: "POST", body: JSON.stringify({ text: txt, source_type: "text_intake", source_location: "Voice & Story panel" }) }, token);
      GenoAPI.toast(`Extracted ${r.extracted_count} observation(s) — please verify.`, "ok");
      await loadAll();
      switchTab("verify");
    } catch (e) { GenoAPI.toast(e.message, "err"); }
  };

  // Drag-and-drop upload
  const dz = $("doc-dropzone");
  const fileIn = $("doc-file");
  const clearSelBtn = $("clear-file-btn");
  function setSelectedFile(f) {
    selectedFile = f;
    if (f) {
      $("dropzone-label").textContent = `Selected: ${f.name} (${(f.size / 1024).toFixed(1)} KB)`;
      clearSelBtn.classList.remove("hidden");
    } else {
      $("dropzone-label").textContent = "Drag & drop PDF, JPG, JPEG, PNG, or TXT here";
      clearSelBtn.classList.add("hidden");
      fileIn.value = "";
    }
  }
  dz.onclick = () => fileIn.click();
  dz.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileIn.click(); } };
  dz.ondragover = (e) => { e.preventDefault(); dz.classList.add("dragover"); };
  dz.ondragleave = () => dz.classList.remove("dragover");
  dz.ondrop = (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    if (e.dataTransfer.files.length) setSelectedFile(e.dataTransfer.files[0]);
  };
  fileIn.onchange = () => { if (fileIn.files.length) setSelectedFile(fileIn.files[0]); };
  clearSelBtn.onclick = () => setSelectedFile(null);

  $("upload-doc-btn").onclick = async () => {
    if (!selectedFile) { GenoAPI.toast("Choose a PDF, JPG, JPEG, PNG, or TXT file first.", "err"); return; }
    const allowed = [".pdf", ".jpg", ".jpeg", ".png", ".txt"];
    const ext = selectedFile.name.slice(selectedFile.name.lastIndexOf(".")).toLowerCase();
    if (!allowed.includes(ext)) {
      $("doc-upload-result").innerHTML = `<div class="status-msg status-err">Unsupported file type (${GenoAPI.escapeHtml(ext)}). Allowed: PDF, JPG, JPEG, PNG, TXT.</div>`;
      return;
    }
    if (selectedFile.size === 0) {
      $("doc-upload-result").innerHTML = `<div class="status-msg status-err">Selected file is empty (0 bytes).</div>`;
      return;
    }
    if (selectedFile.size > 10 * 1024 * 1024) {
      $("doc-upload-result").innerHTML = `<div class="status-msg status-err">File exceeds the 10 MB upload limit.</div>`;
      return;
    }
    const fd = new FormData();
    fd.append("file", selectedFile);
    fd.append("category", $("doc-category").value);
    fd.append("document_date", $("doc-date").value);
    const btn = $("upload-doc-btn");
    btn.disabled = true;
    btn.textContent = "Uploading & Extracting...";
    $("doc-upload-result").innerHTML = `<div class="status-msg status-info">Validating, saving securely, and extracting text...</div>`;
    try {
      const res = await GenoAPI.request("/api/gb/documents/upload", { method: "POST", body: fd }, token);
      const summary = `Stored as Doc #${res.id} · Extracted observations: ${res.extracted_observations || 0} · Parsed medicines: ${(res.parsed_prescriptions || []).length}`;
      $("doc-upload-result").innerHTML = res.ocr_warning
        ? `<div class="status-msg status-warn"><strong>Saved (${GenoAPI.escapeHtml(res.ocr_status)})</strong> — ${GenoAPI.escapeHtml(summary)}<br/>${GenoAPI.escapeHtml(res.ocr_warning)}</div>`
        : `<div class="status-msg status-ok"><strong>Upload Complete!</strong> ${GenoAPI.escapeHtml(summary)} (${GenoAPI.escapeHtml(res.ocr_engine)}).</div>`;
      GenoAPI.toast("Document uploaded to your medical records.", "ok");
      setSelectedFile(null);
      await loadAll();
      openDocPreview(res.id);
    } catch (e) {
      $("doc-upload-result").innerHTML = `<div class="status-msg status-err"><strong>Upload failed:</strong> ${GenoAPI.escapeHtml(e.message)}</div>`;
      GenoAPI.toast(e.message, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "Upload & Extract";
    }
  };

  $("close-preview-btn").onclick = () => $("doc-preview-card").classList.add("hidden");
  $("save-doc-ocr-btn").onclick = async () => {
    if (!previewDocId) return;
    try {
      await GenoAPI.request(`/api/gb/documents/${previewDocId}`, { method: "PUT", body: JSON.stringify({ ocr_text: $("doc-preview-ocr").value }) }, token);
      GenoAPI.toast("Document text saved.", "ok");
      await loadAll();
    } catch (e) { GenoAPI.toast(e.message, "err"); }
  };
  $("extract-preview-rx-btn").onclick = async () => {
    const txt = $("doc-preview-ocr").value.trim();
    if (!txt) { GenoAPI.toast("Enter prescription text first.", "err"); return; }
    try {
      const r = await GenoAPI.request("/api/gb/prescriptions/parse", { method: "POST", body: JSON.stringify({ text: txt, document_id: previewDocId }) }, token);
      GenoAPI.toast(`Parsed ${r.count} prescription item(s) — please review & confirm.`, "ok");
      await loadAll();
    } catch (e) { GenoAPI.toast(e.message, "err"); }
  };
  $("parse-rx-btn").onclick = async () => {
    const txt = $("rx-paste-text").value.trim();
    if (!txt) { GenoAPI.toast("Paste prescription text first.", "err"); return; }
    try {
      const r = await GenoAPI.request("/api/gb/prescriptions/parse", { method: "POST", body: JSON.stringify({ text: txt }) }, token);
      GenoAPI.toast(`Parsed ${r.count} prescription item(s) for review.`, "ok");
      await loadAll();
    } catch (e) { GenoAPI.toast(e.message, "err"); }
  };

  // ---- Location-Based Nearby Doctors & Pharmacies ----
  function renderMapEmbed(boxEl, lat, lon) {
    const d = 0.03;
    const bbox = `${lon - d},${lat - d},${lon + d},${lat + d}`;
    boxEl.classList.remove("hidden");
    boxEl.innerHTML = `<iframe title="OpenStreetMap view" src="https://www.openstreetmap.org/export/embed.html?bbox=${encodeURIComponent(bbox)}&layer=mapnik&marker=${lat}%2C${lon}" style="width:100%;height:260px;border:0;border-radius:8px"></iframe>`;
  }

  function renderPlaces(data, statusEl, resultsEl, mapBoxEl, kind) {
    statusEl.innerHTML = data.available
      ? `<div class="status-msg status-ok">${GenoAPI.escapeHtml(data.message)} (Source: ${GenoAPI.escapeHtml(data.source)})</div>`
      : `<div class="status-msg status-warn">${GenoAPI.escapeHtml(data.message)}</div>`;

    if (data.center) renderMapEmbed(mapBoxEl, data.center.lat, data.center.lon);
    else mapBoxEl.classList.add("hidden");

    if (!data.results || !data.results.length) {
      resultsEl.innerHTML = `<div class="empty-state" style="grid-column:1/-1">No verified listings to display. Try a city/PIN code or wider radius.</div>`;
      return;
    }
    resultsEl.innerHTML = data.results.map((p) => `
      <div class="card">
        <div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start">
          <h4 style="margin:0">${GenoAPI.escapeHtml(p.name)}</h4>
          <span class="badge badge-teal">${p.distance_km} km</span>
        </div>
        <p class="muted" style="margin:4px 0"><strong>Type / Speciality:</strong> ${GenoAPI.escapeHtml(p.specialty)} (${GenoAPI.escapeHtml(p.type)})</p>
        <p style="margin:4px 0;font-size:0.86rem"><strong>Address:</strong> ${GenoAPI.escapeHtml(p.address)} ${p.address_verified ? '<span class="badge badge-ok">OSM Listed</span>' : '<span class="badge badge-warn">Unverified</span>'}</p>
        <p class="muted" style="margin:3px 0"><strong>Phone:</strong> ${GenoAPI.escapeHtml(p.phone)} · <strong>Hours:</strong> ${GenoAPI.escapeHtml(p.opening_hours)}</p>
        <p class="muted" style="margin:3px 0"><strong>Rating:</strong> ${GenoAPI.escapeHtml(p.rating)}</p>
        ${kind === "pharmacy" && p.stock_notice ? `<div class="status-msg status-warn" style="font-size:0.76rem">${GenoAPI.escapeHtml(p.stock_notice)}</div>` : ""}
        <div class="btn-row">
          <a class="btn btn-sm" target="_blank" rel="noopener noreferrer" href="${GenoAPI.escapeHtml(p.google_maps_url)}">Directions (Google Maps)</a>
          <a class="btn btn-sm btn-secondary" target="_blank" rel="noopener noreferrer" href="${GenoAPI.escapeHtml(p.directions_url)}">OpenStreetMap</a>
        </div>
      </div>`).join("");
  }

  let cachedCoords = null;
  function requestGeo(onOk, statusEl) {
    if (!navigator.geolocation) {
      statusEl.innerHTML = `<div class="status-msg status-warn">Geolocation is not supported in this browser. Enter a city, area, or PIN code instead.</div>`;
      return;
    }
    statusEl.innerHTML = `<div class="status-msg status-info">Requesting location permission...</div>`;
    navigator.geolocation.getCurrentPosition(
      (pos) => { cachedCoords = { lat: pos.coords.latitude, lon: pos.coords.longitude }; onOk(cachedCoords); },
      (err) => { statusEl.innerHTML = `<div class="status-msg status-warn">Location permission denied (${GenoAPI.escapeHtml(err.message)}). Please enter a city, area, or PIN code manually.</div>`; },
      { timeout: 10000 }
    );
  }

  async function searchNearbyDoctors(coords = null) {
    const statusEl = $("nd-status");
    const q = $("nd-query").value.trim();
    const params = new URLSearchParams({
      radius_m: $("nd-radius").value,
      specialty: $("nd-specialty").value,
      search: $("nd-search").value.trim(),
    });
    if (coords) { params.set("lat", coords.lat); params.set("lon", coords.lon); }
    else if (q) params.set("q", q);
    else { statusEl.innerHTML = `<div class="status-msg status-warn">Click <strong>Use My Location</strong> or enter a city, area, or PIN code.</div>`; return; }

    statusEl.innerHTML = `<div class="status-msg status-info">Searching live map data...</div>`;
    try {
      const data = await GenoAPI.request(`/api/gb/nearby/doctors?${params.toString()}`, {}, token);
      renderPlaces(data, statusEl, $("nd-results"), $("nd-map-box"), "doctor");
    } catch (e) { statusEl.innerHTML = `<div class="status-msg status-err">${GenoAPI.escapeHtml(e.message)}</div>`; }
  }

  async function searchNearbyPharmacies(coords = null) {
    const statusEl = $("np-status");
    const q = $("np-query").value.trim();
    const params = new URLSearchParams({
      radius_m: $("np-radius").value,
      search: $("np-search").value.trim(),
    });
    if (coords) { params.set("lat", coords.lat); params.set("lon", coords.lon); }
    else if (q) params.set("q", q);
    else { statusEl.innerHTML = `<div class="status-msg status-warn">Click <strong>Use My Location</strong> or enter a city, area, or PIN code.</div>`; return; }

    statusEl.innerHTML = `<div class="status-msg status-info">Searching live pharmacy data...</div>`;
    try {
      const data = await GenoAPI.request(`/api/gb/nearby/pharmacies?${params.toString()}`, {}, token);
      renderPlaces(data, statusEl, $("np-results"), $("np-map-box"), "pharmacy");
    } catch (e) { statusEl.innerHTML = `<div class="status-msg status-err">${GenoAPI.escapeHtml(e.message)}</div>`; }
  }

  $("doc-geo-btn").onclick = () => requestGeo((c) => searchNearbyDoctors(c), $("nd-status"));
  $("nd-search-btn").onclick = () => searchNearbyDoctors($("nd-query").value.trim() ? null : cachedCoords);
  $("ph-geo-btn").onclick = () => requestGeo((c) => searchNearbyPharmacies(c), $("np-status"));
  $("np-search-btn").onclick = () => searchNearbyPharmacies($("np-query").value.trim() ? null : cachedCoords);

  $("doc-filter").onchange = renderDocs;
  $("tl-filter").onchange = renderTimeline;

  $("rx-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await GenoAPI.request("/api/gb/prescriptions", { method: "POST", body: JSON.stringify({ medicine_name: $("rx-med").value, strength_as_written: $("rx-strength").value, frequency_as_written: $("rx-freq").value, duration_as_written: $("rx-dur").value, unclear: $("rx-unclear").checked }) }, token);
      e.target.reset();
      GenoAPI.toast("Prescription saved.", "ok");
      await loadAll();
    } catch (err) { GenoAPI.toast(err.message, "err"); }
  };

  $("tl-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await GenoAPI.request("/api/gb/timeline", { method: "POST", body: JSON.stringify({ event_type: $("tl-type").value, title: $("tl-title").value, event_date: $("tl-date").value, date_precision: $("tl-prec").value, description: $("tl-desc").value }) }, token);
      e.target.reset();
      GenoAPI.toast("Timeline event added.", "ok");
      await loadAll();
    } catch (err) { GenoAPI.toast(err.message, "err"); }
  };

  $("profile-ext-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await GenoAPI.request("/api/gb/patient/profile-ext", { method: "PUT", body: JSON.stringify({ preferred_language: $("pe-lang").value, sex_optional: $("pe-sex").value, guardian_name: $("pe-gname").value, guardian_relation: $("pe-grel").value, current_concerns: $("pe-concerns").value, past_history: $("pe-past").value, allergies: $("pe-allergies").value, birth_history: $("pe-birth").value, developmental_milestones: $("pe-mile").value, speech_development: $("pe-speech").value }) }, token);
      GenoAPI.toast("Profile saved.", "ok");
      await loadAll();
    } catch (err) { GenoAPI.toast(err.message, "err"); }
  };

  $("family-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await GenoAPI.request("/api/gb/patient/family-history", { method: "POST", body: JSON.stringify({ relationship: $("fh-rel").value, condition_name: $("fh-cond").value, reported_age_onset: $("fh-age").value }) }, token);
      e.target.reset();
      GenoAPI.toast("Family history added.", "ok");
      await loadAll();
    } catch (err) { GenoAPI.toast(err.message, "err"); }
  };

  $("add-card-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await GenoAPI.request("/api/patient/cards", { method: "POST", body: JSON.stringify({ card_id: $("new-card-id").value, label: $("new-card-label").value || "Patient NFC Card" }) }, token);
      e.target.reset();
      GenoAPI.toast("NFC card registered.", "ok");
      await loadAll();
    } catch (err) { GenoAPI.toast(err.message, "err"); }
  };

  const dlPdf = () => GenoAPI.downloadFile("/api/gb/pdf/patient", "genebridge_patient_summary.pdf", token).then(() => GenoAPI.toast("PDF downloaded.", "ok")).catch((e) => GenoAPI.toast(e.message, "err"));
  $("top-pdf-btn").onclick = dlPdf;
  $("referral-pdf-btn").onclick = dlPdf;
  $("refresh-btn").onclick = () => loadAll().catch((e) => GenoAPI.toast(e.message, "err"));
  $("logout-btn").onclick = () => { token = ""; localStorage.removeItem(TOKEN_KEY); showSignedIn(false); };

  if (token) {
    showSignedIn(true);
    loadAll().then(drawIdleWave).catch(() => { token = ""; localStorage.removeItem(TOKEN_KEY); showSignedIn(false); });
  }
})();
