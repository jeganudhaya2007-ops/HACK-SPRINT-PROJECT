(() => {
  const $ = (id) => document.getElementById(id);
  const logLines = [];

  function checkBadge(val) {
    if (val === true) return '<span class="badge badge-ok">VERIFIED</span>';
    if (val === false) return '<span class="badge badge-err">FAILED / NO</span>';
    return '<span class="badge badge-info">N/A</span>';
  }

  async function runScenario(code) {
    try {
      const res = await GenoAPI.request("/api/simulator/run", {
        method: "POST",
        body: JSON.stringify({ scenario: code }),
      });

      $("oled-l1").textContent = res.oled?.[0] || res.result.toUpperCase();
      $("oled-l2").textContent = res.oled?.[1] || "";
      $("led-g").classList.toggle("on", res.led === "GREEN");
      $("led-r").classList.toggle("on", res.led === "RED");
      $("buzzer-state").textContent = res.buzzer;

      $("sim-result-banner").innerHTML = res.granted
        ? `<div class="status-msg status-ok"><strong>Scenario ${res.scenario} — ${GenoAPI.escapeHtml(res.title)}:</strong> ACCESS GRANTED (SIMULATED INPUTS)</div>`
        : `<div class="status-msg status-err"><strong>Scenario ${res.scenario} — ${GenoAPI.escapeHtml(res.title)}:</strong> ACCESS DENIED (${GenoAPI.escapeHtml(res.result)})</div>`;

      const c = res.checks || {};
      $("checks-body").innerHTML = `
        <tr><td>Backend Connection</td><td>${checkBadge(c.backend_connected)}</td></tr>
        <tr><td>Device Authenticated</td><td>${checkBadge(c.device_authenticated)}</td></tr>
        <tr><td>NFC Card Verified</td><td>${checkBadge(c.nfc_verified)}</td></tr>
        <tr><td>Biometric Verified (Simulated)</td><td>${checkBadge(c.biometric_verified)}</td></tr>
        <tr><td>Doctor Authorized</td><td>${checkBadge(c.doctor_authorized)}</td></tr>
        <tr><td>Patient Consent Approved</td><td>${checkBadge(c.consent_approved)}</td></tr>
      `;

      const stamp = new Date().toISOString();
      logLines.unshift(`[${stamp}] Scenario ${res.scenario} (${res.title}) [SIMULATED]\n  ${res.messages.join(" -> ")}`);
      $("sim-log").textContent = logLines.slice(0, 12).join("\n\n");
    } catch (err) {
      $("oled-l1").textContent = "SERVER ERROR";
      $("oled-l2").textContent = "NO OFFLINE ACCESS";
      $("led-g").classList.remove("on");
      $("led-r").classList.add("on");
      $("buzzer-state").textContent = "LONG_BEEP";
      $("sim-result-banner").innerHTML = `<div class="status-msg status-err">${GenoAPI.escapeHtml(err.message)}</div>`;
    }
  }

  document.querySelectorAll("[data-scenario]").forEach((btn) => {
    btn.onclick = () => runScenario(btn.dataset.scenario);
  });
})();
