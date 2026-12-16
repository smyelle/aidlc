/*
 * Copyright 2026 Google LLC
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

"use strict";

(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";

  const STAGE_ORDER = [
    { key: "01_DISCOVER", num: "01", short: "Discover" },
    { key: "02_DEFINE", num: "02", short: "Define" },
    { key: "03_DESIGN", num: "03", short: "Design" },
    { key: "04_ARCHITECT", num: "04", short: "Architect" },
    { key: "05_BUILD", num: "05", short: "Build" },
    { key: "06_VERIFY", num: "06", short: "Verify" },
    { key: "07_RELEASE", num: "07", short: "Release" },
    { key: "08_COMMERCIALIZE", num: "08", short: "Comm." },
    { key: "09_OPERATE", num: "09", short: "Operate" },
    { key: "10_LEARN", num: "10", short: "Learn" },
  ];

  const STAGE_CONFIG_META = {
    "01_DISCOVER": [
      { key: "intake_id", label: "Intake ID", type: "text" },
      { key: "business_unit", label: "Business Unit", type: "text" },
      { key: "target_dropoff_reduction_pct", label: "Target Drop-Off Reduction (%)", type: "number", step: "0.5" },
      { key: "discovery_hypothesis", label: "Discovery Hypothesis", type: "text", wide: true },
    ],
    "02_DEFINE": [
      { key: "track", label: "Right-Sized Track", type: "select", options: ["FAST", "STANDARD", "DEEP"] },
      { key: "promo_discount_usd", label: "Promo Discount ($/mo)", type: "number", step: "0.5" },
      { key: "promo_term_months", label: "Promo Term (Months)", type: "number", step: "1" },
      { key: "require_autopay", label: "Require Auto-Pay Enrollment", type: "checkbox" },
      { key: "require_mobile_bundle", label: "Require Unlimited 5G Mobile Bundle", type: "checkbox" },
    ],
    "03_DESIGN": [
      { key: "wcag_level", label: "WCAG Target", type: "select", options: ["A", "AA", "AAA"] },
      { key: "ux_signoff_owner", label: "UX & CRO Sign-Off Owner", type: "text" },
      { key: "csp_enforced", label: "Strict CSP (Zero Inline Scripts or Styles)", type: "checkbox" },
    ],
    "04_ARCHITECT": [
      { key: "coding_model", label: "Coding & Spec Model", type: "select", options: ["gemini-4-neon", "gemini-4-carbon", "claude-sonnet-5-5"] },
      { key: "model_armor_tier", label: "Model Armor Policy Tier", type: "select", options: ["STRICT", "STANDARD"] },
      { key: "avdh_mode", label: "L4 AVDH Red-Team Mode", type: "select", options: ["ARMED", "MANDATORY_GATE"] },
      { key: "architecture_notes", label: "Architecture & Blast-Radius Notes", type: "text", wide: true },
    ],
    "05_BUILD": [
      { key: "target_service", label: "Target Service", type: "text" },
      { key: "target_version", label: "Target Release Version", type: "text" },
      { key: "commit_ref", label: "Git Commit / Branch Ref", type: "text" },
      { key: "source_twins_sha256", label: ".sdd/ Source Twins SHA-256", type: "text", wide: true },
    ],
    "06_VERIFY": [
      { key: "vdg_golden_cases_passed", label: "VDG Golden Vectors", type: "text" },
      { key: "goldfish_review_status", label: "L2 Goldfish PR Review", type: "select", options: ["PENDING", "PASSED", "CHANGES_REQUESTED"] },
      { key: "reviewer_session_id", label: "Zero-Context Reviewer ID", type: "text" },
    ],
    "07_RELEASE": [
      { key: "change_ticket_id", label: "Change Ticket (CHG-YYYY-NNNN)", type: "text" },
      { key: "canary_pct", label: "Traffic Rollout (%)", type: "select", options: ["10", "25", "50", "100"] },
      { key: "release_status", label: "Release State", type: "select", options: ["UNRELEASED", "CANARY", "LIVE", "ROLLED_BACK"] },
      { key: "released_by", label: "Release Steward", type: "text" },
    ],
    "08_COMMERCIALIZE": [
      { key: "launch_channel", label: "Launch Channel", type: "text" },
      { key: "target_attach_rate_pct", label: "Target Mobile Attach (%)", type: "number", step: "0.5" },
      { key: "care_faq_enabled", label: "Retail & Care Agent FAQ Enabled", type: "checkbox" },
    ],
    "09_OPERATE": [
      { key: "guardrail_drop_threshold_pct", label: "Guardrail Conversion Drop Trigger (%)", type: "number", step: "0.5" },
      { key: "slo_latency_ms", label: "Checkout Quote SLO (ms)", type: "number", step: "10" },
      { key: "auto_p0_fasttrack", label: "Auto-Fast-Track P0 Breach to 05 Build", type: "checkbox" },
    ],
    "10_LEARN": [
      { key: "eval_target_agent", label: "Primary Eval Sentinel Target", type: "select", options: ["Spec Writer", "Offer Modeler", "Implementation", "Test Automation", "PR Review"] },
      { key: "dora_idea_to_live_minutes", label: "Recorded Idea-to-Live (min)", type: "number", step: "0.5" },
      { key: "retrospective_notes", label: "Post-Release Learnings", type: "text", wide: true },
    ],
  };

  const STAGE_GATES_MAP = {
    "02_DEFINE": ["P1.3"],
    "03_DESIGN": ["P1.5"],
    "04_ARCHITECT": ["P1.6_PM", "P1.6_ARCH", "P1.9"],
    "06_VERIFY": ["P1.CB"],
  };

  const SURFACE_DISPLAY_LABELS = {
    GEMINI_ENTERPRISE: "Gemini for business",
    ANTIGRAVITY: "Google Antigravity",
    CONTROL_TOWER: "Control Tower",
  };

  function formatSurfaceLabel(raw) {
    const key = String(raw || "").trim().toUpperCase();
    return SURFACE_DISPLAY_LABELS[key] || String(raw || "");
  }

  function detectInitialPresenterMode() {
    try {
      const p = new URLSearchParams(window.location.search).get("presenter");
      return p === "1" || String(p || "").toLowerCase() === "true";
    } catch (_err) {
      return false;
    }
  }

  const state = {
    offline: false,
    presenterMode: detectInitialPresenterMode(),
    fleet: null,
    detailsByPlayId: new Map(),
    expandedWorkflowIds: new Set(),
    expandedStagesByWorkflow: new Map(),
    expandedArtifactBodies: new Set(),
    openSreDrills: new Set(),
    dirtyFields: new Map(),
    sortCol: "created_at",
    sortDir: "desc",
    filters: {
      play_id: "",
      title: "",
      track: "",
      stage: "",
      status: "",
      surface: "",
      originator: "",
    },
    page: 1,
    pageSize: 10,
    sseSource: null,
    lastSseSeq: 0,
    refreshTimer: null,
    flashedPlayIds: new Set(),
    clearedEventsBeforeTs: "",
  };

  let modelToggleSeq = 0;

  // --- Safe DOM & SVG Builders (Strict CSP Compliant) ---

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined && text !== null) {
      node.textContent = String(text);
    }
    return node;
  }

  function svgEl(tag, attrs) {
    const node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v !== undefined && v !== null) {
          node.setAttribute(k, String(v));
        }
      }
    }
    return node;
  }

  function formatShortTs(iso) {
    if (!iso) {
      return "—";
    }
    const s = String(iso);
    if (s.length >= 19) {
      return s.slice(0, 10) + " " + s.slice(11, 19) + "Z";
    }
    return s;
  }

  function statusPillClass(status) {
    const up = String(status || "").toUpperCase();
    if (up === "LIVE_RELEASE" || up === "LIVE") {
      return "pill pill-live-release";
    }
    if (up === "ACTIVE" || up === "COMPLETED" || up === "APPROVED" || up === "AUTO_PASSED" || up === "PASSED") {
      return "pill pill-completed";
    }
    if (up === "IN_PROGRESS" || up === "CANARY") {
      return "pill pill-in-progress";
    }
    if (up === "PAUSED_GATE" || up === "ESCALATED_HUMAN" || up === "PENDING") {
      return "pill pill-warning";
    }
    if (up === "HALTED_GATE" || up === "BLOCKED" || up === "REJECTED" || up === "CHANGES_REQUESTED") {
      return "pill pill-blocked";
    }
    if (up === "P0_HOTFIX" || up === "SKIPPED_P0") {
      return "pill pill-p0";
    }
    return "pill pill-muted";
  }

  let bannerJumpTarget = null;

  function showBanner(message, tone = "success", jumpTarget = null) {
    const banner = document.getElementById("action-banner");
    const textEl = document.getElementById("action-banner-text");
    const jumpBtn = document.getElementById("action-banner-jump");
    if (!banner || !textEl) {
      return;
    }
    textEl.textContent = message;
    banner.className = `action-banner banner-${tone}`;
    bannerJumpTarget = jumpTarget;
    if (jumpBtn) {
      if (jumpTarget && jumpTarget.playId && jumpTarget.stageKey) {
        jumpBtn.textContent = jumpTarget.label || `Jump to ${jumpTarget.stageKey} ↘`;
        jumpBtn.classList.remove("hidden");
      } else {
        jumpBtn.classList.add("hidden");
      }
    }
  }

  function hideBanner() {
    const banner = document.getElementById("action-banner");
    if (banner) {
      banner.classList.add("hidden");
    }
    bannerJumpTarget = null;
  }

  async function jumpToWorkflowStage(playId, stageKey) {
    if (!playId) {
      return;
    }
    state.expandedWorkflowIds.add(playId);
    if (!state.detailsByPlayId.has(playId)) {
      try {
        const detail = await apiGet(`/api/workflows/${encodeURIComponent(playId)}`);
        state.detailsByPlayId.set(playId, detail);
      } catch (_err) {
        // ignore fetch error
      }
    }
    if (stageKey) {
      ensureExpandedStageSet(playId).add(stageKey);
    }
    reconcileWorkflowsTable();
    const acc = document.querySelector(`[data-testid="stage-accordion-${playId}-${stageKey}"]`);
    const row = document.querySelector(`tr.workflow-row[data-play-id="${playId}"]`);
    const targetNode = acc || row;
    if (targetNode) {
      targetNode.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  // --- Reactive Button Wrapper with Live Elapsed Timer ---

  async function runWithButtonTimer(btn, busyPrefix, asyncFn) {
    if (!btn || btn.disabled) {
      return null;
    }
    const originalText = btn.textContent;
    const started = performance.now();
    btn.disabled = true;
    btn.classList.add("btn-loading");
    btn.textContent = `${busyPrefix} (0.0s)`;
    const intervalId = window.setInterval(() => {
      const sec = ((performance.now() - started) / 1000).toFixed(1);
      btn.textContent = `${busyPrefix} (${sec}s)`;
    }, 100);
    try {
      return await asyncFn(() => ((performance.now() - started) / 1000).toFixed(1));
    } finally {
      window.clearInterval(intervalId);
      btn.disabled = false;
      btn.classList.remove("btn-loading");
      btn.textContent = originalText;
    }
  }

  // --- Authenticated / Offline-Aware API Client ---

  function apiHeaders(extra = {}) {
    const h = { "Content-Type": "application/json", ...extra };
    if (state.offline) {
      h["X-Aidlc-Offline"] = "true";
    }
    return h;
  }

  async function apiGet(path) {
    const resp = await fetch(path, { headers: apiHeaders() });
    if (!resp.ok) {
      let detail = `HTTP ${resp.status}`;
      try {
        const body = await resp.json();
        detail = body.detail || detail;
      } catch (_err) {
        // ignore parse error
      }
      throw new Error(detail);
    }
    return resp.json();
  }

  async function apiPost(path, payload = {}) {
    const resp = await fetch(path, {
      method: "POST",
      headers: apiHeaders(),
      body: JSON.stringify(payload),
    });
    let body = {};
    try {
      body = await resp.json();
    } catch (_err) {
      body = {};
    }
    if (!resp.ok) {
      throw new Error(body.detail || `Request failed (HTTP ${resp.status})`);
    }
    return body;
  }

  function resolveBuyflowHref(rawBuyflowUrl, playId) {
    const params = new URLSearchParams(window.location.search);
    const overrideOrigin = (params.get("buyflow_origin") || "").trim();
    let base = overrideOrigin || rawBuyflowUrl || "http://127.0.0.1:8082";
    if (!overrideOrigin && (window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost")) {
      base = `${window.location.protocol}//${window.location.hostname}:8082`;
    }
    const q = new URLSearchParams();
    if (playId) {
      q.set("play_id", playId);
    }
    if (state.presenterMode) {
      q.set("presenter", "1");
    }
    const qs = q.toString();
    return qs ? `${base.replace(/\/$/, "")}/?${qs}` : base;
  }

  // --- 4 Pure-DOM SVG Fleet Operations Mini-Dashboard Renderers ---

  function renderPipelineDonut(pipeline) {
    const slot = document.getElementById("svg-pipeline-donut");
    const legend = document.getElementById("pipeline-legend");
    const totalPill = document.getElementById("metric-total-workflows");
    if (!slot || !legend) {
      return;
    }
    const p = pipeline || { total: 0, live_release: 0, active: 0, paused_gate: 0, halted: 0, p0_hotfix: 0, completed: 0 };
    if (totalPill) {
      totalPill.textContent = `${p.total} Instance${p.total === 1 ? "" : "s"}`;
    }

    const svg = svgEl("svg", { viewBox: "0 0 100 100", class: "svg-chart", role: "img", "aria-label": "Workflow Pipeline Status Donut" });
    const radius = 36;
    const circ = 2 * Math.PI * radius;
    svg.appendChild(svgEl("circle", { cx: 50, cy: 50, r: radius, fill: "none", stroke: "#1d2945", "stroke-width": 12 }));

    const segments = [
      { label: "Live Release", count: p.live_release || 0, color: "#14b8a6", swatch: "swatch-live" },
      { label: "Active", count: p.active || 0, color: "#4f9cff", swatch: "swatch-active" },
      { label: "Gate Paused", count: p.paused_gate || 0, color: "#f59e0b", swatch: "swatch-paused" },
      { label: "Halted", count: p.halted || 0, color: "#ef4444", swatch: "swatch-halted" },
      { label: "P0 Hotfix", count: p.p0_hotfix || 0, color: "#a78bfa", swatch: "swatch-p0" },
      { label: "Done / Sup.", count: p.completed || 0, color: "#22c55e", swatch: "swatch-done" },
    ];

    const denom = Math.max(1, segments.reduce((acc, s) => acc + s.count, 0));
    let offsetAcc = 0;
    for (const seg of segments) {
      if (seg.count <= 0) {
        continue;
      }
      const len = (seg.count / denom) * circ;
      svg.appendChild(
        svgEl("circle", {
          cx: 50,
          cy: 50,
          r: radius,
          fill: "none",
          stroke: seg.color,
          "stroke-width": 12,
          "stroke-dasharray": `${len.toFixed(2)} ${(circ - len).toFixed(2)}`,
          "stroke-dashoffset": (-offsetAcc).toFixed(2),
          transform: "rotate(-90 50 50)",
        })
      );
      offsetAcc += len;
    }

    const centerVal = svgEl("text", { x: 50, y: 49, "text-anchor": "middle", fill: "#e6edf7", "font-size": "18", "font-weight": "700" });
    centerVal.textContent = String(p.total || 0);
    const centerSub = svgEl("text", { x: 50, y: 62, "text-anchor": "middle", fill: "#93a5c4", "font-size": "8.5" });
    centerSub.textContent = "FLEET";
    svg.append(centerVal, centerSub);
    slot.replaceChildren(svg);

    const legendNodes = [];
    for (const seg of segments) {
      if (seg.count === 0 && seg.label === "P0 Hotfix") {
        continue;
      }
      const row = el("div", "legend-item");
      const left = el("span", "legend-left");
      left.append(el("span", `legend-swatch ${seg.swatch}`), el("span", "", seg.label));
      row.append(left, el("span", "legend-val", seg.count));
      legendNodes.push(row);
    }
    legend.replaceChildren(...legendNodes);
  }

  function renderDoraSparkline(dora) {
    const slot = document.getElementById("svg-dora-sparkline");
    const strip = document.getElementById("dora-kpi-strip");
    const leadPill = document.getElementById("metric-avg-lead");
    if (!slot || !strip) {
      return;
    }
    const d = dora || { avg_lead_time_minutes: 22.9, avg_p0_mttr_minutes: 11.8, pending_gates: 0, avg_gate_wait_seconds: 0, points: [] };
    if (leadPill) {
      leadPill.textContent = `${d.avg_lead_time_minutes}m Avg Lead`;
    }

    const pts = (d.points && d.points.length > 0)
      ? d.points
      : [
          { play_id: "WF-1", minutes: 34.0 },
          { play_id: "WF-3", minutes: 11.8 },
          { play_id: "P1", minutes: 24.5 },
        ];

    const w = 240;
    const h = 66;
    const padX = 14;
    const padY = 10;
    const maxMin = Math.max(45, ...pts.map((p) => Number(p.minutes || 0)));

    const coords = pts.map((pt, idx) => {
      const x = pts.length === 1 ? w / 2 : padX + (idx * (w - padX * 2)) / (pts.length - 1);
      const y = h - padY - (Number(pt.minutes || 0) / maxMin) * (h - padY * 2);
      return { x: Number(x.toFixed(1)), y: Number(y.toFixed(1)), pt };
    });

    const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, class: "svg-chart", role: "img", "aria-label": "DORA Lead Time Sparkline" });
    svg.appendChild(svgEl("line", { x1: padX, y1: h - padY, x2: w - padX, y2: h - padY, stroke: "#253456", "stroke-width": 1 }));
    svg.appendChild(svgEl("line", { x1: padX, y1: padY, x2: w - padX, y2: padY, stroke: "#1b2742", "stroke-width": 1, "stroke-dasharray": "3 3" }));

    if (coords.length >= 2) {
      const areaPts = [
        `${coords[0].x},${h - padY}`,
        ...coords.map((c) => `${c.x},${c.y}`),
        `${coords[coords.length - 1].x},${h - padY}`,
      ].join(" ");
      svg.appendChild(svgEl("polygon", { points: areaPts, fill: "rgba(79, 156, 255, 0.16)" }));
      svg.appendChild(
        svgEl("polyline", {
          points: coords.map((c) => `${c.x},${c.y}`).join(" "),
          fill: "none",
          stroke: "#4f9cff",
          "stroke-width": 2.2,
        })
      );
    }

    for (const c of coords) {
      svg.appendChild(
        svgEl("circle", {
          cx: c.x,
          cy: c.y,
          r: 3.6,
          fill: c.pt.p0_fasttrack ? "#a78bfa" : "#22c55e",
          stroke: "#080d1a",
          "stroke-width": 1.2,
        })
      );
    }
    slot.replaceChildren(svg);

    const k1 = el("span", "mini-kpi-item");
    k1.append(el("span", "", "P0 MTTR: "), el("strong", "", `${d.avg_p0_mttr_minutes}m`));
    const k2 = el("span", "mini-kpi-item");
    k2.append(el("span", "", "Open Gates: "), el("strong", "", String(d.pending_gates)));
    const k3 = el("span", "mini-kpi-item");
    k3.append(el("span", "", "SLA Wait: "), el("strong", "", `${d.avg_gate_wait_seconds}s`));
    strip.replaceChildren(k1, k2, k3);
  }

  function renderAutonomyGauge(autonomy) {
    const slot = document.getElementById("svg-autonomy-gauge");
    const legend = document.getElementById("autonomy-legend");
    const pill = document.getElementById("metric-autonomy-idx");
    if (!slot || !legend) {
      return;
    }
    const a = autonomy || { total_agents: 5, shadow: 3, assist: 2, act: 0, fleet_agreement_pct: 86.6, readiness_index_pct: 54.0 };
    if (pill) {
      pill.textContent = `${a.fleet_agreement_pct}% Match`;
    }

    const arcLen = Math.PI * 42;
    const filled = Math.max(0, Math.min(100, Number(a.readiness_index_pct || 0))) * (arcLen / 100);
    const svg = svgEl("svg", { viewBox: "0 0 120 78", class: "svg-chart", role: "img", "aria-label": "Eval Sentinel Fleet Autonomy Gauge" });
    svg.appendChild(
      svgEl("path", {
        d: "M 18 64 A 42 42 0 0 1 102 64",
        fill: "none",
        stroke: "#1d2945",
        "stroke-width": 10,
        "stroke-linecap": "round",
      })
    );
    svg.appendChild(
      svgEl("path", {
        d: "M 18 64 A 42 42 0 0 1 102 64",
        fill: "none",
        stroke: "#a78bfa",
        "stroke-width": 10,
        "stroke-linecap": "round",
        "stroke-dasharray": `${filled.toFixed(2)} ${arcLen.toFixed(2)}`,
      })
    );
    const valTxt = svgEl("text", { x: 60, y: 54, "text-anchor": "middle", fill: "#e6edf7", "font-size": "15", "font-weight": "700" });
    valTxt.textContent = `${a.readiness_index_pct}%`;
    const subTxt = svgEl("text", { x: 60, y: 67, "text-anchor": "middle", fill: "#93a5c4", "font-size": "8" });
    subTxt.textContent = "AUTONOMY";
    svg.append(valTxt, subTxt);
    slot.replaceChildren(svg);

    const items = [
      { label: "ACT Tier", val: a.act, cls: "swatch-done" },
      { label: "ASSIST Tier", val: a.assist, cls: "swatch-active" },
      { label: "SHADOW Tier", val: a.shadow, cls: "swatch-p0" },
    ];
    legend.replaceChildren(
      ...items.map((it) => {
        const r = el("div", "legend-item");
        const l = el("span", "legend-left");
        l.append(el("span", `legend-swatch ${it.cls}`), el("span", "", it.label));
        r.append(l, el("span", "legend-val", it.val));
        return r;
      })
    );
  }

  function renderSecurityAndCommerce(secComm, posture) {
    const slot = document.getElementById("svg-security-bars");
    const strip = document.getElementById("security-posture-strip");
    const summaryPill = document.getElementById("security-posture-summary");
    if (!slot || !strip) {
      return;
    }
    const sc = secComm || { layers_enforced: 4, model_armor_blocks: 0, total_orders: 0, bundle_orders: 0, monthly_revenue_usd: 0 };
    if (summaryPill) {
      summaryPill.textContent = `${sc.layers_enforced}/4 Layers · ${sc.total_orders} Orders`;
    }

    const svg = svgEl("svg", { viewBox: "0 0 240 56", class: "svg-chart", role: "img", "aria-label": "4-Layer Security and Buyflow Conversion Bars" });
    const layers = posture || [];
    const barColors = { success: "#22c55e", info: "#4f9cff", warning: "#f59e0b", danger: "#ef4444", purple: "#a78bfa" };
    layers.slice(0, 4).forEach((layer, idx) => {
      const bx = 6 + idx * 58;
      svg.appendChild(svgEl("rect", { x: bx, y: 6, width: 52, height: 18, rx: 4, fill: "#162039", stroke: barColors[layer.tone] || "#22c55e", "stroke-width": 1.2 }));
      const txt = svgEl("text", { x: bx + 26, y: 18, "text-anchor": "middle", fill: "#e6edf7", "font-size": "8.5", "font-weight": "700" });
      txt.textContent = `${layer.layer}: OK`;
      svg.appendChild(txt);
    });

    // Conversion attach progress bar
    svg.appendChild(svgEl("rect", { x: 6, y: 33, width: 228, height: 14, rx: 4, fill: "#152038" }));
    const ratio = sc.total_orders > 0 ? Math.min(1, sc.bundle_orders / sc.total_orders) : 0.45;
    svg.appendChild(svgEl("rect", { x: 6, y: 33, width: Math.max(24, Math.round(228 * ratio)), height: 14, rx: 4, fill: "#14b8a6" }));
    const convTxt = svgEl("text", { x: 120, y: 43, "text-anchor": "middle", fill: "#ffffff", "font-size": "8.5", "font-weight": "700" });
    convTxt.textContent = `Buyflow: ${sc.total_orders} orders · $${Number(sc.monthly_revenue_usd || 0).toFixed(2)}/mo · Armor Blocks: ${sc.model_armor_blocks}`;
    svg.appendChild(convTxt);
    slot.replaceChildren(svg);

    const chips = layers.map((layer) => {
      const chip = el("span", `sec-mini-chip tone-${layer.tone || "success"}`, `${layer.layer} ${layer.status}`);
      chip.title = layer.detail || "";
      return chip;
    });
    strip.replaceChildren(...chips);

    const secLayersGrid = document.getElementById("security-layers-grid");
    if (secLayersGrid) {
      const layerCards = layers.map((layer) => {
        const card = el("div", "posture-layer-card");
        const head = el("div", "gate-item-head");
        head.append(
          el("strong", "", layer.title || layer.layer),
          el("span", statusPillClass(layer.status === "HARDENED" || layer.status === "ENFORCED" || layer.status === "ARMED" ? "COMPLETED" : "PAUSED_GATE"), layer.status)
        );
        const desc = el("p", "muted-meta", layer.detail || "");
        const badgeRow = el("div", "layer-badges-row");
        for (const b of layer.badges || []) {
          const bp = el("span", "pill pill-muted pill-xs", b.label);
          if (b.id) {
            bp.id = `modal-${b.id}`;
          }
          badgeRow.appendChild(bp);
        }
        card.append(head, desc, badgeRow);
        return card;
      });
      secLayersGrid.replaceChildren(...layerCards);
    }
  }

  function renderPolicyEnforcementMatrix(fleet) {
    const grid = document.getElementById("policy-enforcement-grid");
    if (!grid) {
      return;
    }
    const iap = (fleet && fleet.iap_auth) || {};
    const mcfg = (fleet && fleet.model_config) || {};
    const blocks = (fleet && fleet.model_armor_blocks) || [];
    const sc = (fleet && fleet.fleet_metrics && fleet.fleet_metrics.security_and_commerce) || {};
    const who = iap.email || (iap.iap_verified ? "Verified Principal" : "Local Workstation");
    const iapStatus = iap.iap_verified ? "ENFORCED" : "LOCAL_DEV";
    const blockCount = Number(sc.model_armor_blocks ?? blocks.length ?? 0);

    const matrixItems = [
      {
        title: "Edge Identity & Zero-Trust Ingress",
        status: iapStatus,
        tone: iap.iap_verified ? "COMPLETED" : "IN_PROGRESS",
        detail: `Cloud Run Identity-Aware Proxy (--iap --no-allow-unauthenticated) + cryptographic ES256 X-Goog-IAP-JWT-Assertion verification (${who}).`,
      },
      {
        title: "Agent Registry & OIDC Tool Boundary",
        status: "ENFORCED",
        tone: "COMPLETED",
        detail: `IAM-authenticated FastMCP Streamable HTTP + SPIFFE Agent Identity egress policy across ${mcfg.effective_coding_model || "gemini-4-neon"} and ${mcfg.orchestrator_model || "gemini-4-carbon"}.`,
      },
      {
        title: "Model Armor Pre-Storage Guardrail",
        status: blockCount > 0 ? `${blockCount} BLOCKED` : "ACTIVE",
        tone: blockCount > 0 ? "PAUSED_GATE" : "COMPLETED",
        detail: `Synchronous regional sanitizeUserPrompt inspection (template: aidlc-policy-guard) prior to Cloud Storage Context Steward writes (${blockCount} policy blocks recorded).`,
      },
      {
        title: "Immutable BigQuery Governance Ledger",
        status: "APPEND-ONLY",
        tone: "COMPLETED",
        detail: "Dataset aidlc_telemetry enforcing parameterized append-only audit across stage_events, gate_decisions, eval_scores, and dora_metrics.",
      },
    ];

    grid.replaceChildren(
      ...matrixItems.map((item) => {
        const card = el("div", "enforcement-matrix-card");
        const head = el("div", "gate-item-head");
        head.append(
          el("strong", "", item.title),
          el("span", statusPillClass(item.tone), item.status)
        );
        card.append(head, el("p", "muted-meta", item.detail));
        return card;
      })
    );
  }

  // --- Topbar & Drawer Fleet Controls Rendering ---

  function renderTopbarAndDrawer(fleet) {
    const rel = fleet.active_release || {};
    const activePlayId = rel.active_play_id || "P1-BUYFLOW-001";
    const ticket = rel.change_ticket_id ? ` · ${rel.change_ticket_id}` : "";

    const playIdBadge = document.getElementById("play-id-badge");
    if (playIdBadge) {
      playIdBadge.textContent = `${activePlayId}${ticket}`;
      playIdBadge.title = `Currently Governed Active Buyflow Release: ${activePlayId}${ticket}`;
    }
    const statusBadge = document.getElementById("play-status-badge");
    if (statusBadge) {
      statusBadge.textContent = rel.release_status || "LIVE";
      statusBadge.className = statusPillClass(rel.release_status || "LIVE");
    }
    const trackBadge = document.getElementById("play-track-badge");
    const activeWf = (fleet.workflows || []).find((w) => w.play_id === activePlayId);
    const activeTrack = String((activeWf && activeWf.track) || rel.track || "STANDARD").toUpperCase();
    if (trackBadge) {
      trackBadge.textContent = `Track: ${activeTrack}`;
    }

    const activeBuyflowLink = document.getElementById("open-active-buyflow-link");
    if (activeBuyflowLink) {
      activeBuyflowLink.href = resolveBuyflowHref(fleet.buyflow_url, "");
    }

    const mcfg = fleet.model_config || {};
    const modelBadge = document.getElementById("active-model-badge");
    if (modelBadge) {
      modelBadge.textContent = mcfg.effective_coding_model || "gemini-4-neon";
    }

    const iapBadge = document.getElementById("iap-identity-badge");
    if (iapBadge) {
      const iap = fleet.iap_auth || {};
      if (iap.iap_verified) {
        const who = iap.email || "Verified";
        iapBadge.textContent = `IAP: ${who}`;
        iapBadge.className = "pill pill-completed";
        iapBadge.title = `Verified ES256 X-Goog-IAP-JWT-Assertion (${who})`;
      } else if (iap.email) {
        iapBadge.textContent = `IAP: ${iap.email}`;
        iapBadge.className = "pill pill-info";
        iapBadge.title = `Authenticated Identity (${iap.email})`;
      } else {
        iapBadge.textContent = "IAP: Local Dev";
        iapBadge.className = "pill pill-muted";
        iapBadge.title = "Local Dev Mode (Cloud Run enforces --iap + Signed ES256 JWT)";
      }
    }

    // Drawer Track Buttons
    for (const t of ["FAST", "STANDARD", "DEEP"]) {
      const b = document.getElementById(`track-btn-${t}`);
      if (b) {
        b.classList.toggle("is-selected", t === activeTrack);
      }
    }
    const trackMeta = (fleet.available_tracks || []).find((x) => x.track === activeTrack);
    const trackSummary = document.getElementById("track-summary-text");
    if (trackSummary && trackMeta) {
      trackSummary.textContent = `${trackMeta.label} (${trackMeta.blast_radius} blast radius · ${trackMeta.total_gates} gates · ${trackMeta.sync_gates} sync pauses)`;
    }

    // Drawer Model Garden
    const geminiBtn = document.getElementById("toggle-gemini-btn");
    const claudeBtn = document.getElementById("toggle-claude-btn");
    if (geminiBtn && claudeBtn) {
      geminiBtn.classList.toggle("is-selected", mcfg.active_provider !== "claude");
      claudeBtn.classList.toggle("is-selected", mcfg.active_provider === "claude");
    }
    const fbBadge = document.getElementById("model-fallback-badge");
    if (fbBadge) {
      fbBadge.classList.toggle("hidden", !mcfg.fallback_used);
      if (mcfg.fallback_used) {
        fbBadge.textContent = "Fallback -> gemini-4-neon";
      }
    }
    const mgStatus = document.getElementById("model-garden-status");
    if (mgStatus) {
      const items = [
        ["Effective Coding", mcfg.effective_coding_model || "gemini-4-neon"],
        ["Orchestrator", mcfg.orchestrator_model || "gemini-4-carbon"],
        ["Eval Batch", mcfg.eval_batch_model || "gemini-3.8-flash"],
        ["Fast Router", mcfg.router_model || "gemini-3.5-flash-lite"],
      ];
      mgStatus.replaceChildren(
        ...items.map(([k, v]) => {
          const box = el("div", "model-kv");
          box.append(el("div", "muted-meta", k), el("strong", "", v));
          return box;
        })
      );
    }

    // Drawer Model Armor Feed
    const armorFeed = document.getElementById("model-armor-feed");
    if (armorFeed) {
      const blocks = fleet.model_armor_blocks || [];
      if (blocks.length === 0) {
        armorFeed.replaceChildren(el("div", "muted-meta", "0 policy blocks recorded in current state."));
      } else {
        armorFeed.replaceChildren(
          ...blocks.slice(0, 8).map((blk) => {
            const item = el("div", "feed-item");
            const left = el("div", "");
            left.append(
              el("strong", "", `${blk.play_id} · ${(blk.matched_filters || []).join(", ")}`),
              el("div", "muted-meta", blk.redacted_excerpt || "Redacted payload")
            );
            item.append(left, el("span", "pill pill-blocked pill-xs", "BLOCKED"));
            return item;
          })
        );
      }
    }

    // Drawer Eval Agents Grid
    const evalGrid = document.getElementById("eval-agents-grid");
    if (evalGrid) {
      evalGrid.replaceChildren(
        ...(fleet.eval_agents || []).map((ag) => {
          const row = el("div", "eval-agent-row");
          const left = el("div", "");
          left.append(
            el("strong", "", `${ag.agent_name} (${ag.stage})`),
            el("div", "muted-meta", `${ag.total_runs} runs · ${ag.avg_agreement_pct}% agreement · ${ag.no_rework_pct}% no-rework`)
          );
          const right = el("div", "button-row");
          right.appendChild(el("span", statusPillClass(ag.current_tier === "ACT" ? "LIVE" : ag.current_tier === "ASSIST" ? "IN_PROGRESS" : "PENDING"), ag.current_tier));
          if (ag.current_tier !== "ACT") {
            const promBtn = el("button", "btn btn-secondary btn-xs", "Promote Check");
            promBtn.type = "button";
            promBtn.dataset.testid = `promote-agent-${ag.agent_key}`;
            promBtn.addEventListener("click", () => handlePromoteEvalAgent(ag.agent_name, promBtn));
            right.appendChild(promBtn);
          }
          row.append(left, right);
          return row;
        })
      );
    }

    // Drawer Event Stream
    renderEventFeed(fleet.recent_events || []);
  }

  function renderEventFeed(events) {
    const feed = document.getElementById("event-feed");
    if (!feed) {
      return;
    }
    const filtered = events.filter((ev) => {
      if (!state.clearedEventsBeforeTs) {
        return true;
      }
      return String(ev.event_ts || "") > state.clearedEventsBeforeTs;
    });
    if (filtered.length === 0) {
      feed.replaceChildren(el("div", "muted-meta", "Listening for live Pub/Sub -> SSE workflow events..."));
      return;
    }
    feed.replaceChildren(
      ...filtered.slice(0, 20).map((ev) => {
        const row = el("div", "feed-item");
        const rawLabel = ev.event_type || ev.policy_status || "STAGE_EVENT";
        const label = rawLabel === "DEMO_RESET" ? "BASELINE_RESTORED" : rawLabel;
        const left = el("div", "");
        left.append(
          el("strong", "", `${label} · ${ev.play_id || ""}`),
          el("div", "muted-meta", `${ev.stage || ""} · ${ev.agent_name || formatSurfaceLabel(ev.actor_surface) || ""}`)
        );
        row.append(left, el("span", "muted-meta", formatShortTs(ev.event_ts).slice(11)));
        return row;
      })
    );
  }

  // --- Workflow Filtering, Sorting & Keyed Non-Destructive Table Reconciler ---

  function getFilteredSortedWorkflows() {
    const list = (state.fleet && state.fleet.workflows) ? [...state.fleet.workflows] : [];
    const f = state.filters;
    const filtered = list.filter((w) => {
      if (f.play_id && !w.play_id.toLowerCase().includes(f.play_id.toLowerCase())) {
        return false;
      }
      if (f.title) {
        const hay = `${w.title} ${w.change_ticket_id || ""} ${w.intake_id || ""}`.toLowerCase();
        if (!hay.includes(f.title.toLowerCase())) {
          return false;
        }
      }
      if (f.track && w.track !== f.track) {
        return false;
      }
      if (f.stage && w.current_stage !== f.stage) {
        return false;
      }
      if (f.status && w.status !== f.status) {
        return false;
      }
      if (f.surface && w.actor_surface !== f.surface) {
        return false;
      }
      if (f.originator && !w.originator_name.toLowerCase().includes(f.originator.toLowerCase())) {
        return false;
      }
      return true;
    });

    const dir = state.sortDir === "asc" ? 1 : -1;
    const col = state.sortCol;
    filtered.sort((a, b) => {
      const av = String(a[col] ?? "");
      const bv = String(b[col] ?? "");
      if (av === bv) {
        return b.play_id.localeCompare(a.play_id);
      }
      return av.localeCompare(bv) * dir;
    });
    return filtered;
  }

  function populateWorkflowSummaryRow(tr, wf) {
    const isExpanded = state.expandedWorkflowIds.has(wf.play_id);
    tr.className = `workflow-row${isExpanded ? " is-expanded" : ""}${state.flashedPlayIds.has(wf.play_id) ? " row-stream-flash" : ""}`;
    tr.dataset.playId = wf.play_id;
    tr.dataset.testid = `workflow-row-${wf.play_id}`;
    tr.setAttribute("aria-expanded", isExpanded ? "true" : "false");

    // 1. Workflow ID
    const tdId = el("td", "");
    const idWrap = el("div", "wf-id-cell");
    idWrap.append(
      el("span", "expand-chevron", isExpanded ? "▾" : "▸"),
      el("span", "wf-id-code", wf.play_id)
    );
    if (wf.is_active_release) {
      idWrap.appendChild(el("span", "pill pill-live-release pill-xs", "LIVE"));
    }
    if (wf.p0_fasttrack) {
      idWrap.appendChild(el("span", "pill pill-p0 pill-xs", "P0"));
    }
    tdId.appendChild(idWrap);

    // 2. Initiative Title & Promo Terms
    const tdTitle = el("td", "");
    tdTitle.appendChild(el("div", "wf-title-primary", wf.title));
    const sub = el("div", "wf-title-sub");
    sub.appendChild(el("span", "", `Promo -$${Number(wf.promo_discount_usd || 25).toFixed(2)}/mo · ${wf.promo_term_months} mos`));
    if (wf.change_ticket_id) {
      sub.appendChild(el("code", "", wf.change_ticket_id));
    }
    if (wf.parent_play_id) {
      sub.appendChild(el("span", "pill pill-p0 pill-xs", `Parent: ${wf.parent_play_id}`));
    }
    tdTitle.appendChild(sub);

    // 3. Track
    const tdTrack = el("td", "");
    tdTrack.appendChild(el("span", "pill pill-info pill-xs", wf.track));

    // 4. 10-Stage Progress
    const tdStage = el("td", "");
    tdStage.appendChild(el("div", "", wf.current_stage));
    const dots = el("div", "mini-stage-dots");
    const stMap = wf.stage_statuses || {};
    for (const stMeta of STAGE_ORDER) {
      const stVal = stMap[stMeta.key] || "PENDING";
      const dot = el("span", `stage-dot st-${stVal}`);
      dot.title = `${stMeta.num} ${stMeta.short}: ${stVal}`;
      dots.appendChild(dot);
    }
    tdStage.appendChild(dots);

    // 5. Governance Status
    const tdStatus = el("td", "");
    const statusWrap = el("div", "button-row");
    statusWrap.appendChild(el("span", statusPillClass(wf.status), wf.status));
    if (wf.pending_gates_count > 0) {
      statusWrap.appendChild(el("span", "pill pill-warning pill-xs", `${wf.pending_gates_count} Gate${wf.pending_gates_count === 1 ? "" : "s"}`));
    }
    tdStatus.appendChild(statusWrap);

    // 6. Originator & Surface
    const tdOrig = el("td", "");
    tdOrig.append(
      el("div", "", wf.originator_name),
      el("div", "muted-meta", formatSurfaceLabel(wf.actor_surface))
    );

    // 7. Created
    const tdCreated = el("td", "muted-meta", formatShortTs(wf.created_at));

    // 8. Updated
    const tdUpdated = el("td", "muted-meta", formatShortTs(wf.updated_at));

    tr.replaceChildren(tdId, tdTitle, tdTrack, tdStage, tdStatus, tdOrig, tdCreated, tdUpdated);
  }

  // --- Stage Accordion Evidence & Non-Destructive Controls Rendering ---

  function buildEvidenceColumn(playId, stageObj, detail) {
    const col = el("div", "acc-col");
    col.dataset.role = "evidence-col";
    col.appendChild(el("h4", "acc-col-title", "Viewable Evidence, Artifacts & Live Telemetry"));

    // 1. Stage Artifacts + Viewable Markdown
    const arts = stageObj.stage_artifacts || [];
    if (arts.length > 0) {
      const artBox = el("div", "evidence-box");
      artBox.appendChild(el("strong", "", `Context Steward Artifacts (${arts.length})`));
      arts.forEach((art, idx) => {
        const card = el("div", "artifact-card");
        const head = el("div", "artifact-card-head");
        head.append(
          el("strong", "", `${art.artifact_type} (v${art.version || 1}) · ${art.author_role || ""}`),
          el("span", "pill pill-completed pill-xs", `sha256:${String(art.sha256 || "").slice(0, 12)}`)
        );
        card.appendChild(head);
        card.appendChild(el("div", "artifact-uri", art.artifact_uri || ""));

        if (art.markdown_content) {
          const docKey = art.doc_id || `${playId}_${stageObj.key}_${idx}`;
          if (idx === 0 && stageObj.key === "02_DEFINE") {
            state.expandedArtifactBodies.add(docKey);
          }
          const isOpen = state.expandedArtifactBodies.has(docKey);
          const pre = el("pre", `markdown-viewer${isOpen ? "" : " hidden"}`, art.markdown_content);
          pre.dataset.testid = `markdown-viewer-${docKey}`;
          const toggleBtn = el("button", "btn btn-secondary btn-xs", isOpen ? "Hide Markdown Content" : "View Markdown Content");
          toggleBtn.type = "button";
          toggleBtn.addEventListener("click", () => {
            if (state.expandedArtifactBodies.has(docKey)) {
              state.expandedArtifactBodies.delete(docKey);
              pre.classList.add("hidden");
              toggleBtn.textContent = "View Markdown Content";
            } else {
              state.expandedArtifactBodies.add(docKey);
              pre.classList.remove("hidden");
              toggleBtn.textContent = "Hide Markdown Content";
            }
          });
          card.append(toggleBtn, pre);
        }
        artBox.appendChild(card);
      });
      col.appendChild(artBox);
    } else {
      const emptyBox = el("div", "evidence-box");
      emptyBox.appendChild(el("span", "muted-meta", `No Markdown artifact published to ${stageObj.label} yet.`));
      col.appendChild(emptyBox);
    }

    // 2. Stage-Scoped Governance Gate Audit History
    const relevantCodes = STAGE_GATES_MAP[stageObj.key] || [];
    const stageGates = (detail.gates || []).filter((g) => relevantCodes.includes(g.gate_code));
    if (stageGates.length > 0) {
      const gBox = el("div", "evidence-box");
      gBox.appendChild(el("strong", "", "Governance Gate Decisions"));
      for (const g of stageGates) {
        const gc = el("div", "gate-item-card");
        const gh = el("div", "gate-item-head");
        gh.append(
          el("strong", "", `${g.gate_code} (Tier ${g.gate_tier} · ${g.owner_role})`),
          el("span", statusPillClass(g.decision), g.decision)
        );
        gc.appendChild(gh);
        gc.appendChild(el("div", "muted-meta", g.summary || ""));
        if (g.decided_by) {
          gc.appendChild(el("div", "muted-meta", `Decided by ${g.decided_by} (${g.wait_seconds || 0}s wait) ${g.notes ? "— " + g.notes : ""}`));
        }
        gBox.appendChild(gc);
      }
      col.appendChild(gBox);
    }

    // 3. Stage 06 Verify VDG Goldens & Retry Log
    if (stageObj.key === "06_VERIFY") {
      const vBox = el("div", "evidence-box");
      const cfg = stageObj.config || {};
      vBox.append(
        el("strong", "", "VDG 5-Artifact Grounding & L2 Goldfish PR Audit"),
        el("div", "button-row", ""),
        el("div", "muted-meta", `VDG Golden Cases: ${cfg.vdg_golden_cases_passed || "15/15"} · Goldfish Review: ${cfg.goldfish_review_status || "PASSED"} · Retries: ${detail.play.retry_count || 0}/2`)
      );
      if ((detail.incidents || []).length > 0) {
        for (const inc of detail.incidents.slice(0, 4)) {
          vBox.appendChild(el("div", "muted-meta", `[${inc.mode}] ${inc.reason} (retry ${inc.retry_count})`));
        }
      }
      col.appendChild(vBox);
    }

    // 4. Stage 07 Release Provenance
    if (stageObj.key === "07_RELEASE") {
      const rBox = el("div", "evidence-box");
      const rCfg = stageObj.config || {};
      rBox.append(
        el("strong", "", "Release Governance & Canary Routing"),
        el("div", "muted-meta", `Change Ticket: ${rCfg.change_ticket_id || "Pending CHG-YYYY-NNNN"} · Rollout: ${rCfg.canary_pct || 100}% · Status: ${rCfg.release_status || "UNRELEASED"}`),
        el("div", "muted-meta", detail.is_active_release ? "Currently Governing Live SimpleTelecom Buyflow Traffic" : "Use Canary Deep-Link or Promote to govern default Buyflow traffic.")
      );
      col.appendChild(rBox);
    }

    // 5. Stage 09 Operate: Live Buyflow Checkout Orders Table
    if (stageObj.key === "09_OPERATE") {
      const oBox = el("div", "evidence-box");
      const orders = detail.orders || [];
      oBox.appendChild(el("strong", "", `Live Buyflow Checkout Conversions for ${playId} (${orders.length})`));
      const tbl = el("table", "orders-mini-table");
      tbl.dataset.testid = `stage09-orders-table-${playId}`;
      const thead = el("thead", "");
      const hr = el("tr", "");
      ["Order ID", "Plan", "Bundle +5G", "Auto-Pay", "Monthly", "Saved"].forEach((h) => hr.appendChild(el("th", "", h)));
      thead.appendChild(hr);
      const tbody = el("tbody", "");
      if (orders.length === 0) {
        const er = el("tr", "");
        const ec = el("td", "muted-meta", `No checkout conversions recorded for ${playId} yet. Open Buyflow to submit a live order.`);
        ec.colSpan = 6;
        er.appendChild(ec);
        tbody.appendChild(er);
      } else {
        for (const ord of orders.slice(0, 10)) {
          const r = el("tr", "");
          r.dataset.orderId = ord.order_id;
          r.append(
            el("td", "", ord.order_id),
            el("td", "", ord.plan_name),
            el("td", "", ord.bundle_mobile ? "Yes" : "No"),
            el("td", "", ord.autopay ? "Yes" : "No"),
            el("td", "", `$${Number(ord.monthly_total || 0).toFixed(2)}`),
            el("td", "", `-$${Number(ord.total_discount || 0).toFixed(2)}`)
          );
          tbody.appendChild(r);
        }
      }
      tbl.append(thead, tbody);
      oBox.appendChild(tbl);
      col.appendChild(oBox);
    }

    // 6. Stage 10 Learn: DORA Metrics Summary
    if (stageObj.key === "10_LEARN") {
      const lBox = el("div", "evidence-box");
      const doraList = detail.dora_metrics || [];
      lBox.appendChild(el("strong", "", `DORA Deployment Telemetry (${doraList.length} records)`));
      if (doraList.length === 0) {
        lBox.appendChild(el("div", "muted-meta", "Promote Stage 07 Release to record Idea-to-Live lead time."));
      } else {
        for (const dm of doraList.slice(0, 5)) {
          lBox.appendChild(
            el("div", "muted-meta", `Version ${dm.deploy_version || "v2"} · Lead Time: ${dm.idea_to_live_minutes}m ${dm.mttr_minutes ? "· MTTR: " + dm.mttr_minutes + "m" : ""}`)
          );
        }
      }
      col.appendChild(lBox);
    }

    return col;
  }

  function createStageControlsColumn(playId, stageObj, detail) {
    const col = el("div", "acc-col");
    col.dataset.role = "controls-col";
    col.appendChild(el("h4", "acc-col-title", "Stakeholder Configuration & Governance Controls"));

    // 1. Stakeholder Configuration Form (Dirty-State Protected)
    const cfgBox = el("div", "action-box");
    cfgBox.appendChild(el("strong", "", `${stageObj.label} Stakeholder Parameters`));
    const grid = el("div", "form-grid-2");
    const fieldsMeta = STAGE_CONFIG_META[stageObj.key] || [];
    const cfgValues = stageObj.config || {};

    for (const fm of fieldsMeta) {
      const fKey = `${playId}::${stageObj.key}::${fm.key}`;
      const wrap = el("div", `field${fm.wide ? " field-span-2" : ""}`);
      const inputId = `cfg-${playId}-${stageObj.key}-${fm.key}`;

      if (fm.type === "checkbox") {
        const lbl = el("label", "checkbox-field");
        const cb = el("input", "");
        cb.type = "checkbox";
        cb.id = inputId;
        cb.dataset.testid = inputId;
        cb.dataset.configField = fm.key;
        cb.dataset.dirtyKey = fKey;
        cb.checked = state.dirtyFields.has(fKey) ? Boolean(state.dirtyFields.get(fKey)) : Boolean(cfgValues[fm.key]);
        cb.addEventListener("change", () => {
          cb.dataset.dirty = "true";
          state.dirtyFields.set(fKey, cb.checked);
        });
        lbl.append(cb, el("span", "", fm.label));
        wrap.appendChild(lbl);
      } else if (fm.type === "select") {
        const lbl = el("label", "", fm.label);
        lbl.htmlFor = inputId;
        const sel = el("select", "");
        sel.id = inputId;
        sel.dataset.testid = inputId;
        sel.dataset.configField = fm.key;
        sel.dataset.dirtyKey = fKey;
        for (const optVal of fm.options) {
          const opt = el("option", "", optVal);
          opt.value = optVal;
          sel.appendChild(opt);
        }
        sel.value = state.dirtyFields.has(fKey) ? String(state.dirtyFields.get(fKey)) : String(cfgValues[fm.key] ?? fm.options[0]);
        sel.addEventListener("change", () => {
          sel.dataset.dirty = "true";
          state.dirtyFields.set(fKey, sel.value);
        });
        wrap.append(lbl, sel);
      } else {
        const lbl = el("label", "", fm.label);
        lbl.htmlFor = inputId;
        const inp = el("input", "");
        inp.type = fm.type === "number" ? "number" : "text";
        if (fm.step) {
          inp.step = fm.step;
        }
        inp.id = inputId;
        inp.dataset.testid = inputId;
        inp.dataset.configField = fm.key;
        inp.dataset.dirtyKey = fKey;
        inp.value = state.dirtyFields.has(fKey) ? String(state.dirtyFields.get(fKey)) : String(cfgValues[fm.key] ?? "");
        inp.addEventListener("input", () => {
          inp.dataset.dirty = "true";
          state.dirtyFields.set(fKey, inp.value);
        });
        wrap.append(lbl, inp);
      }
      grid.appendChild(wrap);
    }

    // Actor Name + Status Override + Save Button
    const actorWrap = el("div", "field");
    const actorId = `cfg-actor-${playId}-${stageObj.key}`;
    const actorLbl = el("label", "", "Stakeholder Name");
    actorLbl.htmlFor = actorId;
    const actorInp = el("input", "");
    actorInp.type = "text";
    actorInp.id = actorId;
    const stageRolePresets = {
      "01_DISCOVER": "Maya Chen (Product Manager)",
      "02_DEFINE": "Maya Chen (Product Lead)",
      "03_DESIGN": "Sora Takahashi (UX & CRO Lead)",
      "04_ARCHITECT": "Devon Patel (Staff Architect)",
      "05_BUILD": "Alex Kim (Staff SWE)",
      "06_VERIFY": "Priya Raman (VDG Lead)",
      "07_RELEASE": "Samir Vance (Release Lead)",
      "08_COMMERCIALIZE": "Claire Bennett (GTM Lead)",
      "09_OPERATE": "Jordan Lee (SRE Guardrail Watch)",
      "10_LEARN": "Dr. Aris Thorne (Eval Lead)",
    };
    actorInp.value = stageObj.updated_by || stageRolePresets[stageObj.key] || "Governance Steward";

    const stWrap = el("div", "field");
    const stId = `cfg-status-${playId}-${stageObj.key}`;
    const stLbl = el("label", "", "Stage Status");
    stLbl.htmlFor = stId;
    const stSel = el("select", "");
    stSel.id = stId;
    stSel.dataset.stageStatusSelect = "true";
    ["", "PENDING", "IN_PROGRESS", "COMPLETED", "PAUSED_GATE", "BLOCKED"].forEach((sv) => {
      const o = el("option", "", sv || `Keep (${stageObj.status})`);
      o.value = sv;
      stSel.appendChild(o);
    });
    actorWrap.append(actorLbl, actorInp);
    stWrap.append(stLbl, stSel);
    grid.append(actorWrap, stWrap);

    const saveBtn = el("button", "btn btn-primary btn-sm", "Save Stage Config");
    saveBtn.type = "button";
    saveBtn.dataset.testid = `save-cfg-btn-${playId}-${stageObj.key}`;
    saveBtn.addEventListener("click", () =>
      runWithButtonTimer(saveBtn, "Saving", async (elapsed) => {
        const updates = {};
        cfgBox.querySelectorAll("[data-config-field]").forEach((ctrl) => {
          const k = ctrl.dataset.configField;
          if (ctrl.type === "checkbox") {
            updates[k] = ctrl.checked;
          } else if (ctrl.type === "number") {
            updates[k] = Number(ctrl.value);
          } else {
            updates[k] = ctrl.value;
          }
        });
        try {
          await apiPost(`/api/workflows/${encodeURIComponent(playId)}/stages/${encodeURIComponent(stageObj.key)}/config`, {
            actor_name: actorInp.value || "Governance Steward",
            actor_role: stageObj.default_agent || "Governance Steward",
            actor_surface: "CONTROL_TOWER",
            config_updates: updates,
            status_override: stSel.value,
          });
          cfgBox.querySelectorAll("[data-config-field]").forEach((ctrl) => {
            delete ctrl.dataset.dirty;
            state.dirtyFields.delete(ctrl.dataset.dirtyKey);
          });
          stSel.value = "";
          await refreshFleetAndDetail(playId);
          showBanner(`Saved ${stageObj.label} configuration for ${playId} (${elapsed()}s).`, "success");
        } catch (err) {
          showBanner(err.message, "danger");
        }
      })
    );

    cfgBox.append(grid, saveBtn);
    col.appendChild(cfgBox);

    // 2. Dynamic Stage Action Container (Gates / Release / P0 / Eval)
    const dynSlot = el("div", "stage-dynamic-actions");
    dynSlot.dataset.role = "dynamic-actions";
    populateDynamicStageActions(dynSlot, playId, stageObj, detail);
    col.appendChild(dynSlot);

    return col;
  }

  function syncCleanStageInputs(controlsCol, playId, stageObj, detail) {
    const cfgValues = stageObj.config || {};
    controlsCol.querySelectorAll("[data-config-field]").forEach((ctrl) => {
      const fKey = ctrl.dataset.dirtyKey;
      if (ctrl === document.activeElement || ctrl.dataset.dirty === "true" || state.dirtyFields.has(fKey)) {
        return;
      }
      const k = ctrl.dataset.configField;
      if (cfgValues[k] === undefined) {
        return;
      }
      if (ctrl.type === "checkbox") {
        ctrl.checked = Boolean(cfgValues[k]);
      } else {
        ctrl.value = String(cfgValues[k]);
      }
    });

    const statusSel = controlsCol.querySelector('[data-stage-status-select="true"]');
    if (statusSel && statusSel.options && statusSel.options.length > 0 && statusSel !== document.activeElement) {
      statusSel.options[0].textContent = `Keep (${stageObj.status})`;
    }

    const dynSlot = controlsCol.querySelector('[data-role="dynamic-actions"]');
    if (dynSlot && !dynSlot.contains(document.activeElement)) {
      populateDynamicStageActions(dynSlot, playId, stageObj, detail);
    }
  }

  function approverPresetForRole(ownerRole) {
    const role = String(ownerRole || "").toUpperCase();
    if (role.includes("ARCH")) return "Devon Patel (Staff Architect)";
    if (role.includes("INFOSEC") || role.includes("AVDH") || role.includes("SEC")) return "Elena Vance (InfoSec Lead)";
    if (role.includes("ENG_LEAD") || role.includes("VP")) return "Jordan Rivera (VP Eng)";
    if (role.includes("DESIGN") || role.includes("UX")) return "Sora Takahashi (UX Lead)";
    if (role.includes("RELEASE")) return "Samir Vance (Release Lead)";
    return "Maya Chen (Product Lead)";
  }

  function populateDynamicStageActions(container, playId, stageObj, detail) {
    const nodes = [];

    // Stage 02 Define: 1-Click Grounded PRD Synthesizer & P1.3 Gate Opener
    if (stageObj.key === "02_DEFINE") {
      const stageArts = stageObj.stage_artifacts || stageObj.artifacts || [];
      const hasPrd = stageArts.some((a) => a.artifact_type === "prd");
      const p13Gate = (detail.gates || []).find((g) => g.gate_code === "P1.3");
      const hasP13 = Boolean(p13Gate);
      const p13Rejected = Boolean(p13Gate && p13Gate.decision === "REJECTED");
      const defBox = el("div", "action-box");
      defBox.appendChild(el("strong", "", "Business PM Quick Actions (Context Steward)"));
      const discUsd = Number(detail.play.promo_discount_usd ?? 25);
      const termMos = Number(detail.play.promo_term_months ?? 24);
      const bonusUsd = Math.max(0, discUsd - Math.min(10, discUsd));
      const synthBtn = el(
        "button",
        "btn btn-primary btn-sm",
        p13Rejected
          ? "Publish Revised PRD & Re-Open P1.3"
          : hasPrd
            ? "Publish Next PRD Revision + Ensure P1.3"
            : "Synthesize & Publish Stage 02 PRD (+ Open P1.3)"
      );
      synthBtn.type = "button";
      synthBtn.dataset.testid = `synthesize-prd-btn-${playId}`;
      synthBtn.addEventListener("click", () =>
        runWithButtonTimer(synthBtn, "Synthesizing", async (elapsed) => {
          try {
            const md = [
              `# PRD: ${detail.play.title}`,
              "",
              `- **Workflow ID:** \`${playId}\` · **Track:** \`${detail.play.track}\``,
              `- **Promo Structure:** Save **-$${discUsd.toFixed(2)}/mo** (-$10.00 Auto-Pay + -$${bonusUsd.toFixed(2)} Bundle bonus) for **${termMos} months**`,
              "- **Target Step:** SimpleTelecom Buyflow Step 3 (`simpletelecom-buyflow` v2)",
              "- **Acceptance Criteria:** Dynamic `/api/release-context` governance badge, WCAG 2.1 AA form validation, strict CSP `default-src 'self'`, and Stage 09 `CONVERSION_TELEMETRY`.",
            ].join("\n");
            const pubRes = await apiPost("/api/model-armor/test", {
              play_id: playId,
              stage: "02_DEFINE",
              artifact_type: "prd",
              content: md,
              author_role: "Product Manager",
              actor_surface: "GEMINI_ENTERPRISE",
              agent_name: "Spec Writer",
            });
            if (!hasP13 || p13Rejected) {
              await apiPost("/api/gates/request", {
                play_id: playId,
                gate_code: "P1.3",
                blast_radius: "MEDIUM",
                owner_role: "PRODUCT_LEAD",
                summary: `Approve ${detail.play.title} (-$${discUsd.toFixed(0)}/mo for ${termMos}m) for Architecture & Build`,
              });
            }
            await refreshFleetAndDetail(playId);
            showBanner(
              p13Rejected
                ? `Published revised PRD (sha256:${String(pubRes.sha256 || "").slice(0, 10)}) and re-opened P1.3 for review on ${playId} (${elapsed()}s).`
                : `Published grounded PRD (sha256:${String(pubRes.sha256 || "").slice(0, 10)}) on ${playId} (${elapsed()}s).`,
              "success",
              { playId, stageKey: "02_DEFINE", label: "View 02 Define ↘" }
            );
          } catch (err) {
            showBanner(err.message, "danger");
          }
        })
      );
      defBox.appendChild(synthBtn);
      nodes.push(defBox);
    }

    // Gate Sign-Off Controls for Stages 02, 04, 06
    const gateCodes = STAGE_GATES_MAP[stageObj.key] || [];
    const pendingOrAllGates = (detail.gates || []).filter((g) => gateCodes.includes(g.gate_code));
    if (pendingOrAllGates.length > 0) {
      const gateBox = el("div", "action-box");
      gateBox.appendChild(el("strong", "", "Gate Sign-Off Controls"));

      if (stageObj.key === "04_ARCHITECT") {
        const p16Gates = pendingOrAllGates.filter((g) => g.gate_code === "P1.6_PM" || g.gate_code === "P1.6_ARCH");
        if (p16Gates.length === 2) {
          const approvedCnt = p16Gates.filter((g) => g.decision === "APPROVED").length;
          const anyRejected = p16Gates.some((g) => g.decision === "REJECTED");
          const lockBar = el("div", "dual-lock-bar");
          lockBar.dataset.testid = `dual-lock-banner-${playId}`;
          const lockLabel = anyRejected
            ? "P1.6 Dual Lock: HALTED (Rejected)"
            : approvedCnt === 2
              ? "P1.6 Dual Lock: 2/2 Released"
              : approvedCnt === 1
                ? "P1.6 Dual Lock: 1/2 Approved — Still Paused"
                : "P1.6 Dual Lock: 0/2 Approved";
          const lockTone = anyRejected ? "REJECTED" : approvedCnt === 2 ? "APPROVED" : "PAUSED_GATE";
          lockBar.append(
            el("span", statusPillClass(lockTone), lockLabel),
            el("span", "muted-meta", "Tier 3 Split Sign-Off (PM Lead + Staff Architect)")
          );
          gateBox.appendChild(lockBar);
        }
      }

      for (const gate of pendingOrAllGates) {
        const gCard = el("div", "gate-item-card");
        const gHead = el("div", "gate-item-head");
        gHead.append(
          el("strong", "", `${gate.gate_code} · ${gate.owner_role}`),
          el("span", statusPillClass(gate.decision), gate.decision)
        );
        gCard.appendChild(gHead);

        if (gate.decision === "PENDING") {
          const formRow = el("div", "form-grid-2");
          const whoInp = el("input", "");
          whoInp.type = "text";
          whoInp.placeholder = "Approver name";
          whoInp.value = approverPresetForRole(gate.owner_role);
          whoInp.dataset.testid = `gate-who-${playId}-${gate.gate_code}`;

          const noteInp = el("input", "");
          noteInp.type = "text";
          noteInp.placeholder = "Approval / rejection rationale";
          noteInp.value = `Verified ${gate.gate_code} governance criteria`;
          noteInp.dataset.testid = `gate-note-${playId}-${gate.gate_code}`;
          formRow.append(whoInp, noteInp);

          const btnRow = el("div", "button-row");
          const appBtn = el("button", "btn btn-success btn-xs", `Approve ${gate.gate_code}`);
          appBtn.type = "button";
          appBtn.dataset.testid = `gate-approve-${playId}-${gate.gate_code}`;
          appBtn.addEventListener("click", () =>
            handleGateDecision(playId, gate.gate_code, "APPROVED", whoInp.value, noteInp.value, appBtn)
          );

          const rejBtn = el("button", "btn btn-danger btn-xs", `Reject ${gate.gate_code}`);
          rejBtn.type = "button";
          rejBtn.dataset.testid = `gate-reject-${playId}-${gate.gate_code}`;
          rejBtn.addEventListener("click", () =>
            handleGateDecision(playId, gate.gate_code, "REJECTED", whoInp.value, noteInp.value, rejBtn)
          );
          btnRow.append(appBtn, rejBtn);
          gCard.append(formRow, btnRow);
        } else if (gate.decision === "REJECTED") {
          const rejMeta = el(
            "div",
            "muted-meta",
            `Halted by ${gate.decided_by || "Approver"}${gate.notes ? " — " + gate.notes : ""}`
          );
          const reopenRow = el("div", "button-row");
          const reopenBtn = el("button", "btn btn-secondary btn-xs", `Re-Open ${gate.gate_code} for Review`);
          reopenBtn.type = "button";
          reopenBtn.dataset.testid = `gate-reopen-${playId}-${gate.gate_code}`;
          reopenBtn.addEventListener("click", () =>
            runWithButtonTimer(reopenBtn, "Re-opening", async (elapsed) => {
              try {
                const reqCode = gate.gate_code.startsWith("P1.6_") ? "P1.6" : gate.gate_code;
                const radius = Number(gate.gate_tier || 2) >= 3 ? "HIGH" : Number(gate.gate_tier || 2) === 1 ? "LOW" : "MEDIUM";
                await apiPost("/api/gates/request", {
                  play_id: playId,
                  gate_code: reqCode,
                  blast_radius: radius,
                  owner_role: gate.owner_role || "PRODUCT_LEAD",
                  summary: gate.summary || `Re-opened ${gate.gate_code} after addressing review feedback`,
                });
                await refreshFleetAndDetail(playId);
                showBanner(
                  `Re-opened ${reqCode} for governance review on ${playId} (${elapsed()}s).`,
                  "info",
                  { playId, stageKey: stageObj.key, label: `View ${stageObj.label} ↘` }
                );
              } catch (err) {
                showBanner(err.message, "danger");
              }
            })
          );
          reopenRow.appendChild(reopenBtn);
          gCard.append(rejMeta, reopenRow);
        }
        gateBox.appendChild(gCard);
      }
      nodes.push(gateBox);
    }

    // Stage 06 Verify SRE & Chaos GameDay Drill
    if (stageObj.key === "06_VERIFY") {
      const drillKey = `${playId}:06_VERIFY`;
      const vAct = el("details", "action-box sre-drill-box");
      vAct.dataset.testid = `sre-drill-verify-${playId}`;
      if (state.presenterMode || state.openSreDrills.has(drillKey)) {
        vAct.open = true;
      }
      vAct.addEventListener("toggle", () => {
        if (vAct.open) {
          state.openSreDrills.add(drillKey);
        } else {
          state.openSreDrills.delete(drillKey);
        }
      });
      vAct.appendChild(
        el("summary", "sre-drill-summary", "SRE & Chaos GameDay Drills · Verify -> Build 2-Retry Circuit Breaker")
      );
      const vBody = el("div", "sre-drill-body");
      const vBtn = el("button", "btn btn-warning btn-sm", `Run Verify Failure Drill (Retry ${detail.play.retry_count || 0}/2)`);
      vBtn.type = "button";
      vBtn.dataset.testid = `verify-fail-btn-${playId}`;
      vBtn.addEventListener("click", () =>
        runWithButtonTimer(vBtn, "Routing", async (elapsed) => {
          try {
            const res = await apiPost("/api/incidents/trigger", {
              play_id: playId,
              mode: "VERIFY_FAIL",
              reason: "Automated VDG Step 3 checkout regression detected",
            });
            await refreshFleetAndDetail(playId);
            showBanner(
              res.circuit_breaker_open
                ? `Retry #${res.retry_count} tripped Circuit Breaker on ${playId} -> Escalated to P1.CB (${elapsed()}s).`
                : `Verify retry #${res.retry_count}/2 routed ${playId} back to 05 Build (${elapsed()}s).`,
              res.circuit_breaker_open ? "danger" : "warning"
            );
          } catch (err) {
            showBanner(err.message, "danger");
          }
        })
      );
      vBody.appendChild(vBtn);
      vAct.appendChild(vBody);
      nodes.push(vAct);
    }

    // Stage 07 Release Promotion & Canary Deep-Link
    if (stageObj.key === "07_RELEASE") {
      const relBox = el("div", "action-box");
      const relHead = el("div", "gate-item-head");
      relHead.appendChild(el("strong", "", "Promote Governed Release to SimpleTelecom Buyflow"));
      const autoChgBtn = el("button", "btn btn-secondary btn-xs", "Auto-Fill CHG");
      autoChgBtn.type = "button";
      autoChgBtn.dataset.testid = `autofill-chg-btn-${playId}`;
      relHead.appendChild(autoChgBtn);
      relBox.appendChild(relHead);

      // Gate Readiness Checklist
      const blockingGates = (detail.gates || []).filter(
        (g) => (g.gate_tier === 3 || g.gate_code.startsWith("P1.6") || g.gate_code === "P1.CB") && g.decision !== "APPROVED" && g.decision !== "AUTO_PASSED"
      );
      const readyRow = el("div", "readiness-row");
      if (blockingGates.length === 0) {
        readyRow.appendChild(el("span", "pill pill-completed pill-xs", "Release Pre-Flight: All Tier 3 Gates Cleared"));
      } else {
        readyRow.appendChild(
          el(
            "span",
            "pill pill-warning pill-xs",
            `Awaiting Tier 3 Sign-Off: ${blockingGates.map((g) => g.gate_code).join(", ")}`
          )
        );
      }
      relBox.appendChild(readyRow);

      const rGrid = el("div", "form-grid-2");

      const tField = el("div", "field");
      const tLbl = el("label", "", "Change Ticket (CHG-YYYY-NNNN)");
      const tInp = el("input", "");
      tInp.type = "text";
      tInp.placeholder = "CHG-2026-4410";
      const upperCfgInput = container.parentElement?.querySelector('[data-config-field="change_ticket_id"]');
      const initialTicket =
        (upperCfgInput && upperCfgInput.value) ||
        (stageObj.config && stageObj.config.change_ticket_id) ||
        "CHG-2026-4410";
      tInp.value = initialTicket;
      tInp.dataset.testid = `release-ticket-${playId}`;
      tInp.addEventListener("input", () => {
        const up = container.parentElement?.querySelector('[data-config-field="change_ticket_id"]');
        if (up && up.value !== tInp.value) {
          up.value = tInp.value;
        }
      });
      if (upperCfgInput && !upperCfgInput.dataset.releaseSyncBound) {
        upperCfgInput.dataset.releaseSyncBound = "true";
        upperCfgInput.addEventListener("input", () => {
          const low = container.querySelector(`[data-testid="release-ticket-${playId}"]`);
          if (low && low !== document.activeElement) {
            low.value = upperCfgInput.value;
          }
        });
      }
      autoChgBtn.addEventListener("click", () => {
        const generated = `CHG-2026-${String(4100 + Math.floor(Math.random() * 899)).padStart(4, "0")}`;
        tInp.value = generated;
        const up = container.parentElement?.querySelector('[data-config-field="change_ticket_id"]');
        if (up) {
          up.value = generated;
        }
      });
      tField.append(tLbl, tInp);

      const cField = el("div", "field");
      const cLbl = el("label", "", "Canary Traffic (%)");
      const cSel = el("select", "");
      cSel.dataset.testid = `release-canary-${playId}`;
      ["100", "50", "25", "10"].forEach((pct) => {
        const o = el("option", "", `${pct}%`);
        o.value = pct;
        cSel.appendChild(o);
      });
      cField.append(cLbl, cSel);
      rGrid.append(tField, cField);

      const bRow = el("div", "button-row");
      const promBtn = el("button", "btn btn-success btn-sm", "Promote to Active Buyflow Release");
      promBtn.type = "button";
      promBtn.dataset.testid = `promote-release-btn-${playId}`;
      promBtn.addEventListener("click", () =>
        runWithButtonTimer(promBtn, "Promoting", async (elapsed) => {
          try {
            const res = await apiPost(`/api/workflows/${encodeURIComponent(playId)}/release`, {
              change_ticket_id: tInp.value,
              canary_pct: Number(cSel.value),
              released_by: "Samir Vance, Release Lead",
            });
            await refreshFleetAndDetail(playId);
            showBanner(
              `Promoted ${playId} (${res.active_release.change_ticket_id}) as Active Buyflow Release (${elapsed()}s).`,
              "success"
            );
          } catch (err) {
            showBanner(err.message, "danger");
          }
        })
      );

      const bfLink = el("a", "btn btn-secondary btn-sm", "Open Buyflow for this Instance ↗");
      bfLink.href = resolveBuyflowHref(state.fleet && state.fleet.buyflow_url, playId);
      bfLink.target = "_blank";
      bfLink.rel = "noopener noreferrer";
      bfLink.dataset.testid = `open-buyflow-instance-${playId}`;

      bRow.append(promBtn, bfLink);
      relBox.append(rGrid, bRow);
      nodes.push(relBox);
    }

    // Stage 09 Operate: Live Buyflow Link + Collapsible SRE GameDay P0 Fast-Track Drill
    if (stageObj.key === "09_OPERATE") {
      const opBox = el("div", "action-box");
      opBox.appendChild(el("strong", "", "Production Storefront & Guardrail Watch Operations"));
      const liveRow = el("div", "button-row");
      const bfLink = el("a", "btn btn-secondary btn-sm", "Open Buyflow Checkout ↗");
      bfLink.href = resolveBuyflowHref(state.fleet && state.fleet.buyflow_url, playId);
      bfLink.target = "_blank";
      bfLink.rel = "noopener noreferrer";
      liveRow.appendChild(bfLink);
      opBox.appendChild(liveRow);

      const p0DrillKey = `${playId}:09_OPERATE`;
      const drillDet = el("details", "sre-drill-box");
      drillDet.dataset.testid = `sre-drill-p0-${playId}`;
      if (state.presenterMode || state.openSreDrills.has(p0DrillKey)) {
        drillDet.open = true;
      }
      drillDet.addEventListener("toggle", () => {
        if (drillDet.open) {
          state.openSreDrills.add(p0DrillKey);
        } else {
          state.openSreDrills.delete(p0DrillKey);
        }
      });
      drillDet.appendChild(
        el("summary", "sre-drill-summary", "SRE & Chaos GameDay Drills · Guardrail Watch P0 Fast-Track")
      );
      const drillBody = el("div", "sre-drill-body");
      const spawnLbl = el("label", "checkbox-field");
      const spawnCb = el("input", "");
      spawnCb.type = "checkbox";
      spawnCb.dataset.testid = `p0-spawn-child-${playId}`;
      spawnLbl.append(spawnCb, el("span", "", "Spawn linked child WF-* hotfix row (preserve current row)"));

      const bRow = el("div", "button-row");
      const p0Btn = el("button", "btn btn-danger btn-sm", "Run Guardrail P0 Fast-Track Drill");
      p0Btn.type = "button";
      p0Btn.dataset.testid = `trigger-p0-btn-${playId}`;
      p0Btn.addEventListener("click", () =>
        runWithButtonTimer(p0Btn, "Fast-Tracking", async (elapsed) => {
          try {
            const res = await apiPost("/api/incidents/trigger", {
              play_id: playId,
              mode: "P0_HOTFIX",
              reason: "Guardrail Watch checkout Step 3 conversion drop >15%",
              spawn_child_workflow: spawnCb.checked,
            });
            if (res.play_id && res.play_id !== playId) {
              state.expandedWorkflowIds.add(res.play_id);
            }
            await refreshFleetAndDetail(res.play_id || playId);
            showBanner(
              `P0 Hotfix active on ${res.play_id}: Stages 01-04 SKIPPED_P0 -> 05 Build (${elapsed()}s).`,
              "danger"
            );
          } catch (err) {
            showBanner(err.message, "danger");
          }
        })
      );
      bRow.appendChild(p0Btn);
      drillBody.append(spawnLbl, bRow);
      drillDet.appendChild(drillBody);
      opBox.appendChild(drillDet);
      nodes.push(opBox);
    }

    // Stage 10 Learn: Quick Eval Batch Trigger
    if (stageObj.key === "10_LEARN") {
      const evBox = el("div", "action-box");
      evBox.appendChild(el("strong", "", "Eval Sentinel Quality Flywheel"));
      const evBtn = el("button", "btn btn-primary btn-sm", "Run 3-Run Shadow Eval Batch");
      evBtn.type = "button";
      evBtn.dataset.testid = `stage10-eval-btn-${playId}`;
      evBtn.addEventListener("click", () => {
        const targetAgent = (stageObj.config && stageObj.config.eval_target_agent) || "Spec Writer";
        const drawer = document.getElementById("fleet-controls-drawer");
        if (drawer) {
          drawer.classList.remove("hidden");
        }
        const agSel = document.getElementById("eval-agent-select");
        const runSel = document.getElementById("eval-runs-select");
        if (agSel) {
          agSel.value = targetAgent;
        }
        if (runSel) {
          runSel.value = "3";
        }
        handleRunEvalBatch(playId);
      });
      evBox.appendChild(evBtn);
      nodes.push(evBox);
    }

    container.replaceChildren(...nodes);
  }

  // --- Keyed Inline Detail Panel Reconciler (Preserves Open Accordions & Inputs) ---

  function ensureExpandedStageSet(playId, defaultStageKey) {
    if (!state.expandedStagesByWorkflow.has(playId)) {
      const initial = new Set();
      if (defaultStageKey) {
        initial.add(defaultStageKey);
      }
      state.expandedStagesByWorkflow.set(playId, initial);
    }
    return state.expandedStagesByWorkflow.get(playId);
  }

  function reconcileDetailRow(detailTr, playId, detail) {
    let shell = detailTr.querySelector(".workflow-detail-shell");
    if (!shell) {
      const td = el("td", "");
      td.colSpan = 8;
      shell = el("div", "workflow-detail-shell");
      shell.dataset.testid = `workflow-detail-${playId}`;
      shell.append(
        el("div", "detail-summary-bar"),
        el("div", "stage-tile-strip"),
        el("div", "stage-accordions-list")
      );
      td.appendChild(shell);
      detailTr.replaceChildren(td);
    }

    const openStages = ensureExpandedStageSet(playId, detail.play.current_stage);

    // 1. Summary Bar
    const summaryBar = shell.querySelector(".detail-summary-bar");
    const metaGrp = el("div", "detail-meta-group");
    metaGrp.append(
      el("span", "pill pill-info", `Intake: ${detail.play.intake_id}`),
      el("span", "pill pill-muted", `Originator: ${detail.play.originator_name} (${detail.play.originator_role})`),
      el("span", "pill pill-model", `Promo: -$${Number(detail.play.promo_discount_usd).toFixed(2)}/mo · ${detail.play.promo_term_months}m`)
    );
    const actGrp = el("div", "detail-actions-group");
    const canaryLink = el("a", "btn btn-secondary btn-xs", `Open Buyflow (?play_id=${playId}) ↗`);
    canaryLink.href = resolveBuyflowHref(state.fleet && state.fleet.buyflow_url, playId);
    canaryLink.target = "_blank";
    canaryLink.rel = "noopener noreferrer";
    canaryLink.dataset.testid = `detail-buyflow-link-${playId}`;

    const expAllBtn = el("button", "btn btn-secondary btn-xs", "Expand All 10 Stages");
    expAllBtn.type = "button";
    expAllBtn.dataset.testid = `expand-all-stages-${playId}`;
    expAllBtn.addEventListener("click", () => {
      const sSet = ensureExpandedStageSet(playId);
      STAGE_ORDER.forEach((s) => sSet.add(s.key));
      reconcileDetailRow(detailTr, playId, detail);
    });

    const colAllBtn = el("button", "btn btn-secondary btn-xs", "Collapse Stages");
    colAllBtn.type = "button";
    colAllBtn.addEventListener("click", () => {
      ensureExpandedStageSet(playId).clear();
      reconcileDetailRow(detailTr, playId, detail);
    });

    actGrp.append(canaryLink, expAllBtn, colAllBtn);
    summaryBar.replaceChildren(metaGrp, actGrp);

    // 2. Synchronized 10-Stage Status Tile Strip
    const tileStrip = shell.querySelector(".stage-tile-strip");
    tileStrip.replaceChildren(
      ...(detail.stages || []).map((st) => {
        const isOpen = openStages.has(st.key);
        const btn = el("button", `stage-tile tile-${st.status}${isOpen ? " tile-open" : ""}`);
        btn.type = "button";
        btn.dataset.stageKey = st.key;
        btn.dataset.testid = `stage-tile-${playId}-${st.key}`;
        const shortName = st.label.replace(/^\d+\s+/, "");
        btn.append(
          el("span", "tile-num", `STAGE ${st.order}`),
          el("span", "tile-name", shortName),
          el("span", "tile-status", st.status)
        );
        btn.addEventListener("click", () => {
          if (openStages.has(st.key)) {
            openStages.delete(st.key);
          } else {
            openStages.add(st.key);
          }
          reconcileDetailRow(detailTr, playId, detail);
          const accNode = shell.querySelector(`.stage-accordion[data-stage-key="${st.key}"]`);
          if (accNode && openStages.has(st.key)) {
            accNode.scrollIntoView({ behavior: "smooth", block: "nearest" });
          }
        });
        return btn;
      })
    );

    // 3. 10 Individual Stage Accordions (Keyed Non-Destructive Patching)
    const accList = shell.querySelector(".stage-accordions-list");
    const existingByKey = new Map();
    accList.querySelectorAll(".stage-accordion").forEach((node) => {
      existingByKey.set(node.dataset.stageKey, node);
    });

    for (const st of detail.stages || []) {
      const isOpen = openStages.has(st.key);
      let acc = existingByKey.get(st.key);
      if (!acc) {
        acc = el("div", `stage-accordion acc-${st.status}`);
        acc.dataset.stageKey = st.key;
        acc.dataset.testid = `stage-accordion-${playId}-${st.key}`;

        const headerBtn = el("button", "stage-accordion-header");
        headerBtn.type = "button";
        headerBtn.dataset.testid = `stage-acc-btn-${playId}-${st.key}`;
        headerBtn.addEventListener("click", () => {
          const setRef = ensureExpandedStageSet(playId);
          if (setRef.has(st.key)) {
            setRef.delete(st.key);
          } else {
            setRef.add(st.key);
          }
          const latest = state.detailsByPlayId.get(playId) || detail;
          reconcileDetailRow(detailTr, playId, latest);
        });

        const body = el("div", `stage-accordion-body${isOpen ? "" : " hidden"}`);
        body.dataset.testid = `stage-acc-body-${playId}-${st.key}`;
        body.append(
          buildEvidenceColumn(playId, st, detail),
          createStageControlsColumn(playId, st, detail)
        );

        acc.append(headerBtn, body);
        accList.appendChild(acc);
      } else {
        acc.className = `stage-accordion acc-${st.status}`;
        const body = acc.querySelector(".stage-accordion-body");
        if (body) {
          body.classList.toggle("hidden", !isOpen);
          const oldEv = body.querySelector('[data-role="evidence-col"]');
          const newEv = buildEvidenceColumn(playId, st, detail);
          if (oldEv) {
            body.replaceChild(newEv, oldEv);
          }
          const ctrlCol = body.querySelector('[data-role="controls-col"]');
          if (ctrlCol) {
            syncCleanStageInputs(ctrlCol, playId, st, detail);
          }
        }
      }

      // Always refresh accordion header pills
      const headerBtn = acc.querySelector(".stage-accordion-header");
      if (headerBtn) {
        headerBtn.setAttribute("aria-expanded", isOpen ? "true" : "false");
        const hLeft = el("div", "acc-head-left");
        hLeft.append(
          el("span", "expand-chevron", isOpen ? "▾" : "▸"),
          el("span", "acc-stage-title", st.label),
          el("span", statusPillClass(st.status), st.status),
          el("span", "pill pill-muted pill-xs", formatSurfaceLabel(st.surface))
        );
        const hRight = el("div", "acc-head-right");
        hRight.append(
          el("span", "pill pill-model pill-xs", `${st.default_agent} · ${st.model_id}`)
        );
        if (st.last_artifact_sha256) {
          hRight.appendChild(el("span", "pill pill-completed pill-xs", `sha256:${String(st.last_artifact_sha256).slice(0, 8)}`));
        }
        hRight.appendChild(el("span", "muted-meta", formatShortTs(st.updated_at)));
        headerBtn.replaceChildren(hLeft, hRight);
      }
    }
  }

  function reconcileWorkflowsTable() {
    const tbody = document.getElementById("workflows-tbody");
    const countSummary = document.getElementById("table-count-summary");
    const pageInfo = document.getElementById("page-info-text");
    const prevBtn = document.getElementById("page-prev-btn");
    const nextBtn = document.getElementById("page-next-btn");
    if (!tbody) {
      return;
    }

    const allTotal = (state.fleet && state.fleet.workflows) ? state.fleet.workflows.length : 0;
    const filtered = getFilteredSortedWorkflows();
    const totalPages = Math.max(1, Math.ceil(filtered.length / state.pageSize));
    if (state.page > totalPages) {
      state.page = totalPages;
    }
    const startIdx = (state.page - 1) * state.pageSize;
    const pageSlice = filtered.slice(startIdx, startIdx + state.pageSize);

    if (countSummary) {
      countSummary.textContent = `Showing ${pageSlice.length} of ${filtered.length} filtered (${allTotal} total workflows)`;
    }
    if (pageInfo) {
      pageInfo.textContent = `Page ${state.page} / ${totalPages}`;
    }
    if (prevBtn) {
      prevBtn.disabled = state.page <= 1;
    }
    if (nextBtn) {
      nextBtn.disabled = state.page >= totalPages;
    }

    if (pageSlice.length === 0) {
      const emptyTr = el("tr", "");
      const emptyTd = el("td", "empty-table-cell", "No workflow instances match current column filters.");
      emptyTd.colSpan = 8;
      emptyTr.appendChild(emptyTd);
      tbody.replaceChildren(emptyTr);
      return;
    }

    // Index existing keyed rows so open accordions & focused inputs are preserved!
    const existingMain = new Map();
    const existingDetail = new Map();
    Array.from(tbody.children).forEach((tr) => {
      if (tr.dataset.playId) {
        existingMain.set(tr.dataset.playId, tr);
      } else if (tr.dataset.detailFor) {
        existingDetail.set(tr.dataset.detailFor, tr);
      } else {
        tr.remove();
      }
    });

    const visibleIds = new Set(pageSlice.map((w) => w.play_id));
    for (const [pid, tr] of existingMain.entries()) {
      if (!visibleIds.has(pid)) {
        tr.remove();
      }
    }
    for (const [pid, dtr] of existingDetail.entries()) {
      if (!visibleIds.has(pid) || !state.expandedWorkflowIds.has(pid)) {
        dtr.remove();
      }
    }

    let cursor = tbody.firstElementChild;
    for (const wf of pageSlice) {
      let tr = existingMain.get(wf.play_id);
      if (!tr) {
        tr = el("tr", "workflow-row");
        tr.addEventListener("click", () => toggleWorkflowExpansion(wf.play_id));
      }
      populateWorkflowSummaryRow(tr, wf);

      if (tr !== cursor) {
        tbody.insertBefore(tr, cursor);
      } else {
        cursor = cursor.nextElementSibling;
      }

      if (state.expandedWorkflowIds.has(wf.play_id)) {
        let dtr = existingDetail.get(wf.play_id);
        if (!dtr) {
          dtr = el("tr", "workflow-detail-row");
          dtr.dataset.detailFor = wf.play_id;
          const loadingTd = el("td", "empty-table-cell", `Loading 10-stage governance state for ${wf.play_id}...`);
          loadingTd.colSpan = 8;
          dtr.appendChild(loadingTd);
        }
        if (dtr !== cursor) {
          tbody.insertBefore(dtr, cursor);
        } else {
          cursor = cursor.nextElementSibling;
        }
        const detail = state.detailsByPlayId.get(wf.play_id);
        if (detail) {
          reconcileDetailRow(dtr, wf.play_id, detail);
        }
      }
    }
  }

  async function toggleWorkflowExpansion(playId) {
    if (state.expandedWorkflowIds.has(playId)) {
      state.expandedWorkflowIds.delete(playId);
      reconcileWorkflowsTable();
      return;
    }
    state.expandedWorkflowIds.add(playId);
    reconcileWorkflowsTable();
    try {
      const detail = await apiGet(`/api/workflows/${encodeURIComponent(playId)}`);
      state.detailsByPlayId.set(playId, detail);
      ensureExpandedStageSet(playId, detail.play.current_stage);
      reconcileWorkflowsTable();
    } catch (err) {
      showBanner(`Failed to load workflow ${playId}: ${err.message}`, "danger");
    }
  }

  function renderAllFromFleet(fleet) {
    state.fleet = fleet;
    if (typeof fleet.sse_seq === "number" && fleet.sse_seq > state.lastSseSeq) {
      state.lastSseSeq = fleet.sse_seq;
    }
    const fm = fleet.fleet_metrics || {};
    renderPipelineDonut(fm.pipeline);
    renderDoraSparkline(fm.dora);
    renderAutonomyGauge(fm.autonomy);
    renderSecurityAndCommerce(fm.security_and_commerce, fleet.security_posture);
    renderPolicyEnforcementMatrix(fleet);
    renderTopbarAndDrawer(fleet);
    reconcileWorkflowsTable();
  }

  async function refreshFleetAndDetail(playId) {
    const tasks = [apiGet("/api/fleet")];
    const targetIds = new Set(state.expandedWorkflowIds);
    if (playId && state.expandedWorkflowIds.has(playId)) {
      targetIds.add(playId);
    }
    const detailIds = Array.from(targetIds);
    for (const pid of detailIds) {
      tasks.push(apiGet(`/api/workflows/${encodeURIComponent(pid)}`).catch(() => null));
    }
    const [fleet, ...details] = await Promise.all(tasks);
    detailIds.forEach((pid, idx) => {
      if (details[idx]) {
        state.detailsByPlayId.set(pid, details[idx]);
      }
    });
    renderAllFromFleet(fleet);
  }

  // --- Interactive Governance Actions ---

  async function handleGateDecision(playId, gateCode, decision, approverName, notes, btn) {
    await runWithButtonTimer(btn, decision === "APPROVED" ? "Approving" : "Rejecting", async (elapsed) => {
      try {
        const res = await apiPost("/api/gates/decide", {
          play_id: playId,
          gate_code: gateCode,
          approver_name: approverName || "Control Tower Steward",
          decision,
          notes: notes || "",
        });
        await refreshFleetAndDetail(playId);
        const pending = (res.pending_siblings || []).length > 0 ? ` (awaiting ${res.pending_siblings.join(", ")})` : "";
        showBanner(
          `Gate ${gateCode} on ${playId}: ${res.decision} -> workflow ${res.play_status}${pending} (${elapsed()}s).`,
          decision === "REJECTED" ? "danger" : "success"
        );
      } catch (err) {
        showBanner(err.message, "danger");
      }
    });
  }

  async function handleModelGardenToggle(provider) {
    const seq = ++modelToggleSeq;
    const geminiBtn = document.getElementById("toggle-gemini-btn");
    const claudeBtn = document.getElementById("toggle-claude-btn");
    if (!geminiBtn || !claudeBtn) {
      return;
    }
    geminiBtn.disabled = true;
    claudeBtn.disabled = true;
    const activeBtn = provider === "claude" ? claudeBtn : geminiBtn;
    activeBtn.classList.add("btn-loading");
    try {
      const res = await apiPost("/api/model-garden/toggle", { provider });
      if (seq !== modelToggleSeq) {
        return;
      }
      await refreshFleetAndDetail();
      const cfg = res.model_config || {};
      showBanner(
        cfg.fallback_used
          ? `Claude Sonnet 5.5 fallback -> ${cfg.effective_coding_model}`
          : `Model Garden active coding model set to ${cfg.effective_coding_model}.`,
        cfg.fallback_used ? "warning" : "success"
      );
    } catch (err) {
      if (seq === modelToggleSeq) {
        showBanner(err.message, "danger");
      }
    } finally {
      if (seq === modelToggleSeq) {
        geminiBtn.disabled = false;
        claudeBtn.disabled = false;
        activeBtn.classList.remove("btn-loading");
      }
    }
  }

  async function handleRunEvalBatch(playId = "P1-BUYFLOW-001") {
    const btn = document.getElementById("run-eval-batch-btn");
    const agentSel = document.getElementById("eval-agent-select");
    const runsSel = document.getElementById("eval-runs-select");
    const execInp = document.getElementById("exec-approver-input");
    const panel = document.getElementById("eval-progress-panel");
    const stepLbl = document.getElementById("eval-progress-step");
    const timerLbl = document.getElementById("eval-elapsed-timer");
    const progBar = document.getElementById("eval-progress-bar");
    const logList = document.getElementById("eval-progress-log");

    const agentName = agentSel ? agentSel.value : "Spec Writer";
    const runs = runsSel ? Number(runsSel.value) : 5;
    const execApprover = execInp ? execInp.value : "";

    if (panel) {
      panel.classList.remove("hidden");
    }
    if (progBar) {
      progBar.max = runs;
      progBar.value = 0;
    }
    if (logList) {
      logList.replaceChildren();
    }

    await runWithButtonTimer(btn, "Streaming Eval", async () => {
      try {
        const resp = await fetch("/api/evals/run-batch", {
          method: "POST",
          headers: apiHeaders(),
          body: JSON.stringify({
            agent_name: agentName,
            runs,
            base_agreement: 89.5,
            exec_approver: execApprover,
            play_id: playId,
          }),
        });
        if (!resp.ok || !resp.body) {
          throw new Error(`Eval batch failed (HTTP ${resp.status})`);
        }
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buf = "";
        while (true) {
          const { value, done } = await reader.read();
          if (done) {
            break;
          }
          buf += decoder.decode(value, { stream: true });
          const lines = buf.split("\n");
          buf = lines.pop() || "";
          for (const raw of lines) {
            if (!raw.trim()) {
              continue;
            }
            const msg = JSON.parse(raw);
            if (stepLbl) {
              stepLbl.textContent = msg.message || `Step ${msg.step}/${msg.total}`;
            }
            if (timerLbl && msg.elapsed_ms !== undefined) {
              timerLbl.textContent = `${(msg.elapsed_ms / 1000).toFixed(1)}s`;
            }
            if (progBar && msg.step !== undefined) {
              progBar.value = msg.step;
            }
            if (logList && msg.status === "running") {
              logList.appendChild(el("li", "", msg.message));
            }
            if (msg.status === "completed") {
              showBanner(msg.message, msg.promoted ? "success" : "info");
            }
          }
        }
        await refreshFleetAndDetail(playId);
      } catch (err) {
        showBanner(err.message, "danger");
      }
    });
  }

  async function handlePromoteEvalAgent(agentName, btn) {
    const execInp = document.getElementById("exec-approver-input");
    await runWithButtonTimer(btn, "Checking", async () => {
      try {
        const res = await apiPost("/api/evals/promote", {
          agent_name: agentName,
          exec_approver: execInp ? execInp.value : "",
        });
        await refreshFleetAndDetail();
        if (res.promoted) {
          showBanner(`Promoted ${agentName} from ${res.previous_tier} -> ${res.current_tier}!`, "success");
        } else {
          showBanner(`${agentName} stays in ${res.current_tier}: ${(res.blocking_reasons || []).join("; ")}`, "warning");
        }
      } catch (err) {
        showBanner(err.message, "danger");
      }
    });
  }

  // --- Real-Time SSE Connection with Cursor Catch-Up ---

  function connectSSE() {
    if (state.sseSource) {
      state.sseSource.close();
      state.sseSource = null;
    }
    const badge = document.getElementById("sse-status-badge");
    if (badge) {
      badge.textContent = "SSE: Connecting";
      badge.className = "pill pill-sse-connecting";
    }

    const params = new URLSearchParams();
    if (state.offline) {
      params.set("offline", "true");
    }
    if (state.lastSseSeq > 0) {
      params.set("since_seq", String(state.lastSseSeq));
    }
    const url = `/api/events${params.toString() ? "?" + params.toString() : ""}`;
    const es = new EventSource(url);
    state.sseSource = es;

    es.addEventListener("connected", () => {
      if (badge) {
        badge.textContent = state.offline ? "SSE: Offline Channel" : "SSE: Live Connected";
        badge.className = state.offline ? "pill pill-sse-offline" : "pill pill-sse-live";
      }
    });

    es.addEventListener("aidlc_event", (evt) => {
      try {
        const payload = JSON.parse(evt.data);
        if (typeof payload.seq === "number" && payload.seq > state.lastSseSeq) {
          state.lastSseSeq = payload.seq;
        }
        const pid = payload.play_id;
        if (pid) {
          state.flashedPlayIds.add(pid);
          window.setTimeout(() => state.flashedPlayIds.delete(pid), 1600);
        }

        const et = payload.event_type || "";
        const det = payload.details || {};
        if (et === "WORKFLOW_CREATED") {
          showBanner(
            `Live workflow originated: ${pid} (${det.title || ""}) via ${formatSurfaceLabel(payload.actor_surface || "MCP")}.`,
            "success",
            pid ? { playId: pid, stageKey: "02_DEFINE", label: `Open ${pid} ↘` } : null
          );
        } else if (et === "ARTIFACT_PUBLISHED") {
          showBanner(
            `Live artifact published on ${pid} (${payload.stage}): ${payload.artifact_type || "spec"} verified.`,
            "success",
            pid && payload.stage ? { playId: pid, stageKey: payload.stage, label: `Jump to ${payload.stage} ↘` } : null
          );
        } else if (et === "CONVERSION_TELEMETRY" || det.event_type === "CONVERSION_TELEMETRY") {
          showBanner(
            `Live Buyflow order ${det.order_id || ""} recorded on ${pid} Stage 09 Operate ($${det.monthly_total || ""}/mo).`,
            "success",
            pid ? { playId: pid, stageKey: "09_OPERATE", label: "Jump to 09 Operate ↘" } : null
          );
        } else if (et === "MODEL_ARMOR_BLOCKED") {
          showBanner(`Model Armor blocked payload on ${pid}: ${(payload.matched_filters || []).join(", ")}.`, "danger");
        }

        if (state.refreshTimer) {
          window.clearTimeout(state.refreshTimer);
        }
        state.refreshTimer = window.setTimeout(() => {
          refreshFleetAndDetail(pid).catch(() => {});
        }, 120);
      } catch (_err) {
        // ignore malformed frame
      }
    });

    es.onerror = () => {
      if (badge) {
        badge.textContent = "SSE: Reconnecting";
        badge.className = "pill pill-sse-connecting";
      }
    };
  }

  // --- Event Listeners Wiring ---

  function bindGlobalListeners() {
    document.getElementById("action-banner-dismiss")?.addEventListener("click", hideBanner);
    document.getElementById("action-banner-jump")?.addEventListener("click", () => {
      if (bannerJumpTarget && bannerJumpTarget.playId) {
        jumpToWorkflowStage(bannerJumpTarget.playId, bannerJumpTarget.stageKey);
      }
    });

    // Live Security & Compliance Inspector Modal (L1-L4 Security, VDG Provenance & Enforcement Matrix)
    const secModal = document.getElementById("security-compliance-modal");
    const openSecModal = () => secModal?.showModal();
    document.getElementById("open-security-compliance-btn")?.addEventListener("click", openSecModal);
    document.getElementById("svg-card-security")?.addEventListener("click", openSecModal);
    document.getElementById("close-security-compliance-btn")?.addEventListener("click", () => secModal?.close());
    document.getElementById("done-security-compliance-btn")?.addEventListener("click", () => secModal?.close());

    // Discreet Environment & Presenter Controls Popover (?presenter=1 | Shift+D | Gear Icon)
    const presBtn = document.getElementById("toggle-presenter-menu-btn");
    const presPopover = document.getElementById("presenter-controls-popover");
    const applyPresenterVisibility = (openPopover) => {
      if (presPopover) {
        presPopover.classList.toggle("hidden", !openPopover);
      }
      if (presBtn) {
        presBtn.setAttribute("aria-expanded", openPopover ? "true" : "false");
        presBtn.classList.toggle("is-active", state.presenterMode || openPopover);
      }
      document.querySelectorAll("details.sre-drill-box").forEach((det) => {
        det.open = Boolean(state.presenterMode);
      });
      const activeBuyflowLink = document.getElementById("open-active-buyflow-link");
      if (activeBuyflowLink && state.fleet) {
        activeBuyflowLink.href = resolveBuyflowHref(state.fleet.buyflow_url, "");
      }
      if (state.fleet) {
        reconcileWorkflowsTable();
      }
    };
    if (state.presenterMode) {
      applyPresenterVisibility(true);
    }
    presBtn?.addEventListener("click", (e) => {
      e.stopPropagation();
      const willOpen = Boolean(presPopover && presPopover.classList.contains("hidden"));
      if (willOpen) {
        state.presenterMode = true;
      }
      applyPresenterVisibility(willOpen);
    });
    document.addEventListener("keydown", (e) => {
      if (e.shiftKey && (e.key === "D" || e.key === "d")) {
        const tag = (e.target && e.target.tagName) ? e.target.tagName.toUpperCase() : "";
        if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (e.target && e.target.isContentEditable)) {
          return;
        }
        e.preventDefault();
        state.presenterMode = !state.presenterMode;
        applyPresenterVisibility(state.presenterMode);
      }
    });

    // Offline Fallback Toggle
    const offlineToggle = document.getElementById("offline-toggle");
    offlineToggle?.addEventListener("change", async () => {
      state.offline = Boolean(offlineToggle.checked);
      state.detailsByPlayId.clear();
      state.lastSseSeq = 0;
      connectSSE();
      await refreshFleetAndDetail();
      showBanner(
        state.offline
          ? "Switched UI session to isolated Offline Fallback channel."
          : "Switched UI session back to Live Google Cloud execution.",
        state.offline ? "warning" : "success"
      );
    });

    // Non-Destructive Seed Fleet
    const seedBtn = document.getElementById("seed-fleet-btn");
    seedBtn?.addEventListener("click", () =>
      runWithButtonTimer(seedBtn, "Seeding", async (elapsed) => {
        try {
          const res = await apiPost("/api/demo/seed", {});
          renderAllFromFleet(res.fleet);
          showBanner(
            `Baseline fleet verified (${res.seed.preserved_custom_workflows || 0} custom WF-* instances preserved, ${elapsed()}s).`,
            "success"
          );
        } catch (err) {
          showBanner(err.message, "danger");
        }
      })
    );

    // New Workflow Modal + 1-Click Scenario Presets
    const newModal = document.getElementById("new-workflow-modal");
    const applyNewWfPreset = (title, originator, role, track, discount, term) => {
      const setVal = (id, v) => {
        const n = document.getElementById(id);
        if (n) n.value = String(v);
      };
      setVal("new-wf-title", title);
      setVal("new-wf-originator", originator);
      setVal("new-wf-role", role);
      setVal("new-wf-track", track);
      setVal("new-wf-discount", discount);
      setVal("new-wf-term", term);
    };
    document.getElementById("preset-wf-standard")?.addEventListener("click", () =>
      applyNewWfPreset("SimpleTelecom Q1 Loyalty $30 Fiber + 5G Bundle Promo", "Maya Chen", "Product Manager", "STANDARD", 30, 18)
    );
    document.getElementById("preset-wf-fast")?.addEventListener("click", () =>
      applyNewWfPreset("Step 3 Auto-Pay Disclosure Accessibility Clarification", "Sora Takahashi", "UX & CRO Lead", "FAST", 25, 24)
    );
    document.getElementById("preset-wf-deep")?.addEventListener("click", () =>
      applyNewWfPreset("SimpleTelecom Holiday $40 Uncapped Multi-Line Offer", "Marcus Thorne", "VP Commercial", "DEEP", 40, 36)
    );
    document.getElementById("open-new-workflow-btn")?.addEventListener("click", () => newModal?.showModal());
    document.getElementById("close-new-workflow-btn")?.addEventListener("click", () => newModal?.close());
    document.getElementById("cancel-new-workflow-btn")?.addEventListener("click", () => newModal?.close());
    document.getElementById("new-workflow-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const submitBtn = document.getElementById("submit-new-workflow-btn");
      runWithButtonTimer(submitBtn, "Creating", async (elapsed) => {
        try {
          const res = await apiPost("/api/workflows", {
            title: document.getElementById("new-wf-title").value,
            originator_name: document.getElementById("new-wf-originator").value,
            originator_role: document.getElementById("new-wf-role").value,
            actor_surface: document.getElementById("new-wf-surface").value,
            track: document.getElementById("new-wf-track").value,
            promo_discount_usd: Number(document.getElementById("new-wf-discount").value),
            promo_term_months: Number(document.getElementById("new-wf-term").value),
          });
          newModal?.close();
          state.page = 1;
          state.expandedWorkflowIds.add(res.play_id);
          await refreshFleetAndDetail(res.play_id);
          showBanner(`Created persistent workflow ${res.play_id} (${res.track} track, ${elapsed()}s).`, "success");
        } catch (err) {
          showBanner(err.message, "danger");
        }
      });
    });

    // Confirmation-Gated Hard Reset Modal
    const hardModal = document.getElementById("hard-reset-modal");
    const hardInput = document.getElementById("hard-reset-confirm-input");
    document.getElementById("open-hard-reset-btn")?.addEventListener("click", () => {
      if (hardInput) {
        hardInput.value = "";
      }
      hardModal?.showModal();
    });
    document.getElementById("close-hard-reset-btn")?.addEventListener("click", () => hardModal?.close());
    document.getElementById("cancel-hard-reset-btn")?.addEventListener("click", () => hardModal?.close());
    const confirmHardBtn = document.getElementById("confirm-hard-reset-btn");
    confirmHardBtn?.addEventListener("click", () =>
      runWithButtonTimer(confirmHardBtn, "Resetting", async (elapsed) => {
        try {
          const res = await apiPost("/api/demo/hard-reset", {
            confirm: hardInput ? hardInput.value : "",
          });
          hardModal?.close();
          state.expandedWorkflowIds.clear();
          state.detailsByPlayId.clear();
          state.dirtyFields.clear();
          renderAllFromFleet(res.fleet);
          showBanner(`Clean-slate Hard Reset restored the 4 canonical SimpleTelecom workflows (${elapsed()}s).`, "warning");
        } catch (err) {
          showBanner(err.message, "danger");
        }
      })
    );

    // Slide-Over Fleet Controls Drawer
    const drawer = document.getElementById("fleet-controls-drawer");
    document.getElementById("open-fleet-drawer-btn")?.addEventListener("click", () => drawer?.classList.toggle("hidden"));
    document.getElementById("close-fleet-drawer-btn")?.addEventListener("click", () => drawer?.classList.add("hidden"));

    // Drawer Track Buttons
    ["FAST", "STANDARD", "DEEP"].forEach((t) => {
      const btn = document.getElementById(`track-btn-${t}`);
      btn?.addEventListener("click", () =>
        runWithButtonTimer(btn, t, async () => {
          const activeId = (state.fleet && state.fleet.active_release && state.fleet.active_release.active_play_id) || "P1-BUYFLOW-001";
          await apiPost("/api/play/track", { play_id: activeId, track: t });
          await refreshFleetAndDetail(activeId);
          showBanner(`Updated ${activeId} Right-Sized Track to ${t}.`, "success");
        })
      );
    });

    // Drawer Model Garden & Model Armor
    document.getElementById("toggle-gemini-btn")?.addEventListener("click", () => handleModelGardenToggle("gemini"));
    document.getElementById("toggle-claude-btn")?.addEventListener("click", () => handleModelGardenToggle("claude"));

    const activePlayForDrawer = () =>
      (state.fleet && state.fleet.active_release && state.fleet.active_release.active_play_id) || "P1-BUYFLOW-001";

    const armorBlockBtn = document.getElementById("test-model-armor-block-btn");
    armorBlockBtn?.addEventListener("click", () =>
      runWithButtonTimer(armorBlockBtn, "Scanning", async (elapsed) => {
        const targetPlay = activePlayForDrawer();
        const content = document.getElementById("model-armor-input")?.value || "";
        const res = await apiPost("/api/model-armor/test", {
          play_id: targetPlay,
          stage: "02_DEFINE",
          artifact_type: "adversarial_probe",
          content,
        });
        await refreshFleetAndDetail(targetPlay);
        showBanner(
          res.blocked
            ? `Model Armor BLOCKED payload (${(res.matched_filters || []).join(", ")}, ${elapsed()}s) — GCS write refused.`
            : `Payload passed Model Armor (${elapsed()}s).`,
          res.blocked ? "danger" : "success"
        );
      })
    );

    const armorCleanBtn = document.getElementById("test-model-armor-clean-btn");
    armorCleanBtn?.addEventListener("click", () =>
      runWithButtonTimer(armorCleanBtn, "Publishing", async (elapsed) => {
        const targetPlay = activePlayForDrawer();
        const res = await apiPost("/api/model-armor/test", {
          play_id: targetPlay,
          stage: "02_DEFINE",
          artifact_type: "clean_probe",
          content: "# SimpleTelecom Bundle Auto-Pay Note\n\nVerified governed bundle discount copy.",
        });
        await refreshFleetAndDetail(targetPlay);
        showBanner(`Clean artifact passed Model Armor -> sha256:${String(res.sha256 || "").slice(0, 10)} (${elapsed()}s).`, "success");
      })
    );

    document.getElementById("run-eval-batch-btn")?.addEventListener("click", () => handleRunEvalBatch(activePlayForDrawer()));
    document.getElementById("clear-events-btn")?.addEventListener("click", () => {
      state.clearedEventsBeforeTs = new Date().toISOString();
      renderEventFeed([]);
    });

    // Sortable Column Headers
    document.querySelectorAll("[data-sort-btn]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const col = btn.dataset.sortBtn;
        if (state.sortCol === col) {
          state.sortDir = state.sortDir === "desc" ? "asc" : "desc";
        } else {
          state.sortCol = col;
          state.sortDir = col === "created_at" || col === "updated_at" ? "desc" : "asc";
        }
        document.querySelectorAll("th[data-sort-col]").forEach((th) => {
          const isMatch = th.dataset.sortCol === state.sortCol;
          th.setAttribute("aria-sort", isMatch ? (state.sortDir === "desc" ? "descending" : "ascending") : "none");
          const glyph = th.querySelector(".sort-glyph");
          if (glyph) {
            glyph.textContent = isMatch ? (state.sortDir === "desc" ? "↓" : "↑") : "";
          }
        });
        reconcileWorkflowsTable();
      });
    });

    // Inline Column Filters & Pagination
    const filterBindings = [
      ["filter-play-id", "play_id", "input"],
      ["filter-title", "title", "input"],
      ["filter-track", "track", "change"],
      ["filter-stage", "stage", "change"],
      ["filter-status", "status", "change"],
      ["filter-surface", "surface", "change"],
      ["filter-originator", "originator", "input"],
    ];
    for (const [id, key, evtName] of filterBindings) {
      const node = document.getElementById(id);
      node?.addEventListener(evtName, () => {
        state.filters[key] = node.value.trim();
        state.page = 1;
        reconcileWorkflowsTable();
      });
    }

    document.getElementById("clear-filters-btn")?.addEventListener("click", () => {
      for (const [id, key] of filterBindings) {
        state.filters[key] = "";
        const node = document.getElementById(id);
        if (node) {
          node.value = "";
        }
      }
      state.page = 1;
      reconcileWorkflowsTable();
    });

    const pageSizeSel = document.getElementById("page-size-select");
    pageSizeSel?.addEventListener("change", () => {
      state.pageSize = Number(pageSizeSel.value) || 10;
      state.page = 1;
      reconcileWorkflowsTable();
    });
    document.getElementById("page-prev-btn")?.addEventListener("click", () => {
      if (state.page > 1) {
        state.page -= 1;
        reconcileWorkflowsTable();
      }
    });
    document.getElementById("page-next-btn")?.addEventListener("click", () => {
      state.page += 1;
      reconcileWorkflowsTable();
    });
  }

  async function bootstrap() {
    bindGlobalListeners();
    try {
      const fleet = await apiGet("/api/fleet");
      const offlineToggle = document.getElementById("offline-toggle");
      if (fleet.offline_mode && offlineToggle) {
        state.offline = true;
        offlineToggle.checked = true;
      }
      renderAllFromFleet(fleet);
      connectSSE();
    } catch (err) {
      showBanner(`Initial fleet load failed: ${err.message}`, "danger");
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootstrap);
  } else {
    bootstrap();
  }
})();
