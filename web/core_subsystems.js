/*
 * web/core_subsystems.js
 * ───────────────────────────────────────────────────────────────────────────
 * Phase B–F Live Core Subsystems Observability Drawer for J.A.R.V.I.S. HUD.
 * - Adaptive polling: polls /api/v2/subsystems/overview ONLY while drawer is open (every 5s).
 * - Displays real measured telemetry only (never fabricates unavailable sensor values).
 * - Provides live Mic Mute/Unmute, Vision Consent / Emergency Stop controls.
 */
(function () {
    "use strict";

    const POLL_INTERVAL_MS = 5000;
    let pollTimer = null;
    let drawerOpen = false;

    function authHeaders() {
        const headers = { "Content-Type": "application/json" };
        if (window.JARVIS_TOKEN && window.JARVIS_TOKEN !== "{{ api_token }}") {
            headers["X-JARVIS-TOKEN"] = window.JARVIS_TOKEN;
        }
        return headers;
    }

    function escapeHtml(value) {
        return String(value == null ? "" : value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function injectStyles() {
        if (document.getElementById("jarvis-core-subsystems-style")) return;
        const style = document.createElement("style");
        style.id = "jarvis-core-subsystems-style";
        style.textContent = [
            "#jarvis-core-toggle-btn {",
            "  position: fixed; right: 16px; bottom: 52px; z-index: 1200;",
            "  background: rgba(6, 20, 34, 0.88); color: #00d8ff;",
            "  border: 1px solid rgba(0, 216, 255, 0.55); border-radius: 6px;",
            "  padding: 6px 11px; font-family: 'JetBrains Mono', monospace;",
            "  font-size: 11px; letter-spacing: 0.8px; cursor: pointer;",
            "  box-shadow: 0 0 12px rgba(0, 200, 255, 0.25); backdrop-filter: blur(8px);",
            "}",
            "#jarvis-core-toggle-btn:hover { background: rgba(0, 200, 255, 0.18); }",
            "#jarvis-core-drawer {",
            "  position: fixed; right: 16px; bottom: 92px; width: 360px; max-width: calc(100vw - 32px);",
            "  max-height: 70vh; overflow-y: auto; z-index: 1200; display: none;",
            "  background: rgba(4, 14, 24, 0.94); color: #d8f4ff;",
            "  border: 1px solid rgba(0, 216, 255, 0.5); border-radius: 8px;",
            "  padding: 12px; font-family: 'JetBrains Mono', 'Noto Sans Thai', monospace;",
            "  font-size: 11px; box-shadow: 0 8px 28px rgba(0, 0, 0, 0.65); backdrop-filter: blur(12px);",
            "}",
            ".jcs-header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid rgba(0,216,255,0.25); padding-bottom: 6px; margin-bottom: 8px; }",
            ".jcs-title { color: #00d8ff; font-weight: 700; letter-spacing: 1px; }",
            ".jcs-card { background: rgba(10, 30, 48, 0.65); border: 1px solid rgba(0,216,255,0.2); border-radius: 6px; padding: 8px; margin-bottom: 8px; }",
            ".jcs-card-title { color: #6ee7ff; font-weight: 600; margin-bottom: 4px; font-size: 10px; text-transform: uppercase; }",
            ".jcs-row { display: flex; justify-content: space-between; gap: 8px; margin: 2px 0; }",
            ".jcs-muted { color: #8ab4c9; }",
            ".jcs-actions { display: flex; gap: 6px; margin-top: 6px; flex-wrap: wrap; }",
            ".jcs-btn { background: rgba(0, 200, 255, 0.15); color: #c8f6ff; border: 1px solid rgba(0, 200, 255, 0.45); border-radius: 4px; padding: 3px 8px; font-size: 10px; cursor: pointer; }",
            ".jcs-btn-danger { background: rgba(239, 68, 68, 0.2); color: #fecaca; border-color: rgba(239, 68, 68, 0.6); }",
        ].join("\n");
        document.head.appendChild(style);
    }

    function createDrawer() {
        if (document.getElementById("jarvis-core-toggle-btn")) return;
        injectStyles();

        const btn = document.createElement("button");
        btn.id = "jarvis-core-toggle-btn";
        btn.type = "button";
        btn.textContent = "CORE MATRIX";
        btn.title = "Open Phase B–F Live Core Subsystems Telemetry";
        btn.addEventListener("click", toggleDrawer);

        const drawer = document.createElement("div");
        drawer.id = "jarvis-core-drawer";
        drawer.innerHTML =
            '<div class="jcs-header">' +
            '  <span class="jcs-title">CORE SUBSYSTEMS (LIVE)</span>' +
            '  <button type="button" class="jcs-btn" id="jcs-refresh-btn">REFRESH</button>' +
            "</div>" +
            '<div id="jcs-content"><span class="jcs-muted">Loading telemetry...</span></div>';

        document.body.appendChild(btn);
        document.body.appendChild(drawer);

        const refreshBtn = document.getElementById("jcs-refresh-btn");
        if (refreshBtn) {
            refreshBtn.addEventListener("click", fetchOverview);
        }
    }

    async function sendControl(endpoint, action) {
        try {
            await fetch(endpoint, {
                method: "POST",
                headers: authHeaders(),
                body: JSON.stringify({ action: action }),
            });
            await fetchOverview();
        } catch (err) {
            console.warn("[CoreSubsystems] Control action failed:", err);
        }
    }

    function renderOverview(data) {
        const container = document.getElementById("jcs-content");
        if (!container) return;

        const hw = data.hardware || {};
        const snap = hw.snapshot || {};
        const router = data.router || {};
        const mem = data.memory || {};
        const voice = data.voice || {};
        const vision = data.vision || {};
        const gpu = data.gpu_scheduler || {};
        const nodes = data.nodes || {};
        const ha = data.smart_home || {};
        const sec = data.security || {};

        const providerEntries = Object.entries(router.providers || {});
        const configuredProviders = providerEntries
            .filter(function (pair) { return pair[1] && pair[1].configured; })
            .map(function (pair) { return pair[0]; });

        const vramText = snap.vram_total_mb != null
            ? Math.round(snap.vram_available_mb || 0) + " / " + Math.round(snap.vram_total_mb) + " MB"
            : "N/A";
        const gpuName = snap.gpu_name || "No NVIDIA GPU";

        container.innerHTML =
            '<div class="jcs-card">' +
            '  <div class="jcs-card-title">Hardware Governor (' + escapeHtml(hw.profile || "UNKNOWN") + ")</div>" +
            '  <div class="jcs-row"><span class="jcs-muted">Pressure / Mode</span><span>' + escapeHtml(hw.pressure_state) + " / " + escapeHtml(data.deployment_mode) + "</span></div>" +
            '  <div class="jcs-row"><span class="jcs-muted">RAM Free / Total</span><span>' + Math.round(hw.ram_available_mb || 0) + " / " + Math.round(hw.ram_total_mb || 0) + " MB (" + escapeHtml(hw.ram_percent) + "%)</span></div>" +
            '  <div class="jcs-row"><span class="jcs-muted">CPU / Workers</span><span>' + escapeHtml(hw.cpu_percent) + "% / cap " + escapeHtml(hw.recommended_workers) + "</span></div>" +
            '  <div class="jcs-row"><span class="jcs-muted">GPU / VRAM</span><span>' + escapeHtml(gpuName) + " (" + escapeHtml(vramText) + ")</span></div>" +
            "</div>" +

            '<div class="jcs-card">' +
            '  <div class="jcs-card-title">Unified AI Router & GPU Scheduler</div>' +
            '  <div class="jcs-row"><span class="jcs-muted">Configured</span><span>' + escapeHtml(configuredProviders.join(", ") || "none") + "</span></div>" +
            '  <div class="jcs-row"><span class="jcs-muted">Queue / In-Flight</span><span>' + escapeHtml(router.queued) + " / " + escapeHtml(router.in_flight) + "</span></div>" +
            '  <div class="jcs-row"><span class="jcs-muted">GPU Sched Free</span><span>' + Math.round(gpu.free_vram_mb || 0) + " MB (Train: " + (gpu.training_maintenance_mode ? "ON" : "OFF") + ")</span></div>" +
            "</div>" +

            '<div class="jcs-card">' +
            '  <div class="jcs-card-title">5-Tier Memory & Perception</div>' +
            '  <div class="jcs-row"><span class="jcs-muted">Working / Short-Term</span><span>' + escapeHtml(mem.working_count) + " / " + escapeHtml(mem.short_term_count) + "</span></div>" +
            '  <div class="jcs-row"><span class="jcs-muted">Voice Mic / Whisper</span><span>' + (voice.user_muted ? "MUTED" : (voice.mic_active ? "LIVE" : "IDLE")) + " / " + escapeHtml((voice.whisper_profile || {}).recommended_whisper_model || "-") + "</span></div>" +
            '  <div class="jcs-row"><span class="jcs-muted">Vision Consent / Res</span><span>' + (vision.user_consented ? "GRANTED" : "OFF") + " / " + escapeHtml((vision.adaptive_resolution || []).join("x")) + "</span></div>" +
            '  <div class="jcs-actions">' +
            '    <button type="button" class="jcs-btn" data-jcs-ep="/api/v2/voice/control" data-jcs-act="' + (voice.user_muted ? "unmute" : "mute") + '">' + (voice.user_muted ? "UNMUTE MIC" : "MUTE MIC") + "</button>" +
            '    <button type="button" class="jcs-btn" data-jcs-ep="/api/v2/vision/control" data-jcs-act="grant_consent">VISION ALLOW</button>' +
            '    <button type="button" class="jcs-btn jcs-btn-danger" data-jcs-ep="/api/v2/vision/control" data-jcs-act="emergency_stop">VISION STOP</button>' +
            "  </div>" +
            "</div>" +

            '<div class="jcs-card">' +
            '  <div class="jcs-card-title">Distributed Nodes, Smart Home & Security</div>' +
            '  <div class="jcs-row"><span class="jcs-muted">Satellite Nodes</span><span>' + escapeHtml(nodes.count || 0) + " registered</span></div>" +
            '  <div class="jcs-row"><span class="jcs-muted">Home Assistant (Pi 5)</span><span>' + (ha.configured ? "CONFIGURED" : "UNCONFIGURED") + " (Isolated)</span></div>" +
            '  <div class="jcs-row"><span class="jcs-muted">Protected Sec Modules</span><span>' + escapeHtml(sec.protected_security_modules || 0) + " locked</span></div>" +
            "</div>";

        container.querySelectorAll("[data-jcs-ep]").forEach(function (el) {
            el.addEventListener("click", function () {
                sendControl(el.getAttribute("data-jcs-ep"), el.getAttribute("data-jcs-act"));
            });
        });
    }

    async function fetchOverview() {
        const container = document.getElementById("jcs-content");
        try {
            const resp = await fetch("/api/v2/subsystems/overview", { headers: authHeaders() });
            if (!resp.ok) {
                if (container) container.innerHTML = '<span class="jcs-muted">API HTTP ' + resp.status + "</span>";
                return;
            }
            const data = await resp.json();
            renderOverview(data);
        } catch (err) {
            if (container) container.innerHTML = '<span class="jcs-muted">Offline: ' + escapeHtml(err.message) + "</span>";
        }
    }

    function toggleDrawer() {
        const drawer = document.getElementById("jarvis-core-drawer");
        if (!drawer) return;
        drawerOpen = !drawerOpen;
        drawer.style.display = drawerOpen ? "block" : "none";
        if (drawerOpen) {
            fetchOverview();
            if (!pollTimer) {
                pollTimer = setInterval(fetchOverview, POLL_INTERVAL_MS);
            }
        } else if (pollTimer) {
            clearInterval(pollTimer);
            pollTimer = null;
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", createDrawer);
    } else {
        createDrawer();
    }
})();
