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

(function () {
  const OFFLINE_STORAGE_KEY = "aidlc_offline_fallback";
  const DEFAULT_PLAY_ID = "P1-BUYFLOW-001";

  let currentState = null;
  let eventSource = null;
  let evalTimerHandle = null;
  let modelToggleSeq = 0;
  const seenEventIds = new Set();

  function isOfflineEnabled() {
    try {
      return window.sessionStorage.getItem(OFFLINE_STORAGE_KEY) === "true";
    } catch (_err) {
      return false;
    }
  }

  function setOfflineEnabled(enabled) {
    try {
      window.sessionStorage.setItem(OFFLINE_STORAGE_KEY, enabled ? "true" : "false");
    } catch (_err) {
      // sessionStorage may be restricted in hardened contexts; continue gracefully.
    }
  }

  function buildHeaders(extraHeaders) {
    const headers = Object.assign({ "Content-Type": "application/json" }, extraHeaders || {});
    if (isOfflineEnabled()) {
      headers["X-Aidlc-Offline"] = "true";
    }
    return headers;
  }

  function buildUrl(path) {
    if (!isOfflineEnabled()) {
      return path;
    }
    const sep = path.includes("?") ? "&" : "?";
    return path + sep + "offline=true";
  }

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

  function showBanner(message, tone) {
    const banner = document.getElementById("action-banner");
    if (!banner) {
      return;
    }
    const textNode = document.getElementById("action-banner-text");
    if (textNode) {
      textNode.textContent = message;
    } else {
      banner.textContent = message;
    }
    banner.classList.remove("hidden", "banner-success", "banner-warning", "banner-danger");
    if (tone === "success") {
      banner.classList.add("banner-success");
    } else if (tone === "warning") {
      banner.classList.add("banner-warning");
    } else if (tone === "danger") {
      banner.classList.add("banner-danger");
    }
  }

  function hideBanner() {
    const banner = document.getElementById("action-banner");
    if (banner) {
      banner.classList.add("hidden");
    }
  }

  function statusPillClass(status) {
    const norm = String(status || "").toUpperCase();
    if (norm === "COMPLETED" || norm === "ACTIVE" || norm === "APPROVED" || norm === "AUTO_PASSED" || norm === "ACT") {
      return "pill pill-completed";
    }
    if (norm === "IN_PROGRESS" || norm === "ASSIST") {
      return "pill pill-in-progress";
    }
    if (norm === "PAUSED_GATE" || norm === "PENDING" || norm === "SHADOW") {
      return "pill pill-warning";
    }
    if (norm === "BLOCKED" || norm === "REJECTED" || norm === "HALTED_GATE" || norm === "ESCALATED_HUMAN" || norm === "BLOCKED_MODEL_ARMOR") {
      return "pill pill-danger";
    }
    if (norm === "SKIPPED_P0" || norm === "P0_HOTFIX") {
      return "pill pill-p0";
    }
    return "pill pill-pending";
  }

  function shortSha(sha) {
    if (!sha) {
      return "";
    }
    return String(sha).slice(0, 12);
  }

  async function apiJson(path, options) {
    const opts = Object.assign({ method: "GET" }, options || {});
    opts.headers = buildHeaders(opts.headers);
    const resp = await fetch(buildUrl(path), opts);
    const data = await resp.json().catch(function () {
      return {};
    });
    if (!resp.ok) {
      throw new Error(data.detail || "Request failed (" + resp.status + ")");
    }
    return data;
  }

  async function refreshState() {
    const data = await apiJson("/api/state?play_id=" + encodeURIComponent(DEFAULT_PLAY_ID));
    currentState = data;
    renderDashboard(data);
  }

  function renderDashboard(state) {
    if (!state) {
      return;
    }
    const play = state.play || {};
    const modelCfg = state.model_config || {};

    const playIdBadge = document.getElementById("play-id-badge");
    if (playIdBadge) {
      playIdBadge.textContent = play.play_id || DEFAULT_PLAY_ID;
    }

    const playStatusBadge = document.getElementById("play-status-badge");
    if (playStatusBadge) {
      playStatusBadge.textContent = play.status || "ACTIVE";
      playStatusBadge.className = statusPillClass(play.status || "ACTIVE");
    }

    const playTitle = document.getElementById("play-title-text");
    if (playTitle) {
      playTitle.textContent = play.title || "SimpleTelecom Internet + Mobile Bundle Auto-Pay Promo";
    }

    const modelBadge = document.getElementById("active-model-badge");
    if (modelBadge) {
      const effective = modelCfg.effective_coding_model || "gemini-4-neon";
      modelBadge.textContent = modelCfg.fallback_used
        ? effective + " (fallback)"
        : effective;
    }

    const retryBadge = document.getElementById("retry-counter-badge");
    if (retryBadge) {
      const retryCount = Number(play.retry_count || 0);
      if (play.circuit_breaker_open) {
        retryBadge.textContent = "CIRCUIT BREAKER OPEN (" + retryCount + "/2)";
        retryBadge.className = "pill pill-danger";
      } else {
        retryBadge.textContent = "Retry " + retryCount + "/2";
        retryBadge.className = retryCount > 0 ? "pill pill-warning" : "pill pill-info";
      }
    }

    renderSecurityPosture(state.security_posture || []);
    renderTrackSelector(play, state.track_metadata || null);
    renderStages(state.stages || [], play);
    renderGates(state.gates || []);
    renderEvalAgents(state.eval_agents || []);
    renderModelGarden(modelCfg);
    renderModelArmorFeed(state.model_armor_blocks || []);
    renderIncidents(state.incidents || []);
    renderEvents(state.recent_events || []);
  }

  function toneToPillClass(tone) {
    if (tone === "success") {
      return "pill pill-completed";
    }
    if (tone === "warning") {
      return "pill pill-warning";
    }
    if (tone === "danger") {
      return "pill pill-danger";
    }
    if (tone === "purple") {
      return "pill pill-p0";
    }
    return "pill pill-info";
  }

  function renderSecurityPosture(layers) {
    const strip = document.getElementById("security-posture-strip");
    const summary = document.getElementById("security-posture-summary");
    if (!strip) {
      return;
    }
    if (!layers || layers.length === 0) {
      strip.replaceChildren(el("div", "empty-state", "Loading 4-Layer Security Posture..."));
      return;
    }

    const cards = layers.map(function (layer) {
      const tone = layer.tone || "info";
      const card = el("article", "security-layer-card tone-" + tone);
      card.setAttribute("data-testid", "security-layer-" + layer.layer);

      const head = el("div", "security-layer-head");
      head.appendChild(el("span", "security-layer-title", layer.title || layer.layer));
      head.appendChild(el("span", toneToPillClass(tone), layer.status || "ACTIVE"));
      card.appendChild(head);

      card.appendChild(el("div", "security-layer-detail", layer.detail || ""));

      const badgeRow = el("div", "security-layer-badges");
      (layer.badges || []).forEach(function (badge) {
        const chip = el("span", "mono-chip", badge.label || "");
        if (badge.id) {
          chip.setAttribute("data-testid", badge.id);
        }
        badgeRow.appendChild(chip);
      });
      card.appendChild(badgeRow);
      return card;
    });

    strip.replaceChildren.apply(strip, cards);

    if (summary) {
      const hasAlert = layers.some(function (l) {
        return l.tone === "danger";
      });
      summary.textContent = hasAlert ? "4/4 Layers Active — Action Required" : "4/4 Layers Active";
      summary.className = hasAlert ? "pill pill-danger" : "pill pill-completed";
    }
  }

  function renderTrackSelector(play, trackMeta) {
    const activeTrack = String((play && play.track) || (trackMeta && trackMeta.track) || "STANDARD").toUpperCase();
    const trackBadge = document.getElementById("play-track-badge");
    if (trackBadge) {
      trackBadge.textContent = "Track: " + activeTrack;
      trackBadge.className = activeTrack === "FAST"
        ? "pill pill-completed"
        : activeTrack === "DEEP"
          ? "pill pill-p0"
          : "pill pill-info";
    }

    ["FAST", "STANDARD", "DEEP"].forEach(function (trackKey) {
      const btn = document.getElementById("track-btn-" + trackKey);
      if (btn) {
        btn.classList.toggle("is-selected", trackKey === activeTrack);
      }
    });

    const summaryBar = document.getElementById("track-summary-text");
    if (summaryBar && trackMeta) {
      const syncText = trackMeta.sync_gates === 1 ? "1 sync pause" : trackMeta.sync_gates + " sync pauses";
      summaryBar.textContent =
        trackMeta.label +
        " (" +
        trackMeta.blast_radius +
        " blast radius · " +
        trackMeta.total_gates +
        " total gates · " +
        syncText +
        " vs 41 legacy gates) — " +
        trackMeta.summary;
    }
  }

  function renderStages(stages, play) {
    const container = document.getElementById("stage-graph");
    if (!container) {
      return;
    }
    const nodes = [];
    stages.forEach(function (stage) {
      const card = el("article", "stage-card");
      card.setAttribute("data-testid", "stage-card-" + stage.key);
      if (stage.is_current) {
        card.classList.add("stage-current");
      }
      if (stage.status === "COMPLETED") {
        card.classList.add("stage-completed");
      } else if (stage.status === "IN_PROGRESS") {
        card.classList.add("stage-in-progress");
      } else if (stage.status === "BLOCKED") {
        card.classList.add("stage-blocked");
      } else if (stage.status === "SKIPPED_P0") {
        card.classList.add("stage-skipped");
      }

      const head = el("div", "stage-card-head");
      head.appendChild(el("span", "stage-title", stage.label));
      head.appendChild(el("span", statusPillClass(stage.status), stage.status));
      card.appendChild(head);

      const meta = el("div", "stage-meta");
      meta.appendChild(el("div", "", "Surface: " + stage.surface));
      meta.appendChild(el("div", "", "Agent: " + stage.default_agent));
      meta.appendChild(el("span", "mono-chip", stage.model_id));

      if (stage.last_artifact_sha256) {
        meta.appendChild(el("span", "mono-chip", "SHA-256: " + shortSha(stage.last_artifact_sha256)));
      }
      if (play.p0_fasttrack && stage.key === "05_BUILD") {
        meta.appendChild(el("span", "pill pill-p0", "P0 FAST-TRACK ACTIVE"));
      }
      if (play.retry_count > 0 && stage.key === "05_BUILD") {
        meta.appendChild(el("span", "pill pill-warning", "Back-Loop Retry #" + play.retry_count));
      }
      card.appendChild(meta);
      nodes.push(card);
    });
    container.replaceChildren.apply(container, nodes);
  }

  function renderGates(gates) {
    const container = document.getElementById("gate-queue");
    const lockBadge = document.getElementById("p16-lock-status");
    if (!container) {
      return;
    }

    // Update split P1.6 dual sign-off lock status badge
    const p16Gates = gates.filter(function (g) {
      return g.gate_code === "P1.6_PM" || g.gate_code === "P1.6_ARCH";
    });
    if (lockBadge && p16Gates.length > 0) {
      const approvedCount = p16Gates.filter(function (g) {
        return g.decision === "APPROVED";
      }).length;
      const rejectedCount = p16Gates.filter(function (g) {
        return g.decision === "REJECTED";
      }).length;
      if (rejectedCount > 0) {
        lockBadge.textContent = "P1.6 Dual Lock: HALTED (Rejected)";
        lockBadge.className = "pill pill-danger";
      } else if (approvedCount === 2) {
        lockBadge.textContent = "P1.6 Dual Lock: 2/2 Approved — Released";
        lockBadge.className = "pill pill-completed";
      } else if (approvedCount === 1) {
        lockBadge.textContent = "P1.6 Dual Lock: 1/2 Approved — Still Paused";
        lockBadge.className = "pill pill-warning";
      } else {
        lockBadge.textContent = "P1.6 Dual Lock: 0/2 Approved — Hard Pause";
        lockBadge.className = "pill pill-warning";
      }
    }

    if (gates.length === 0) {
      container.replaceChildren(el("div", "empty-state", "No gates recorded for this play."));
      return;
    }

    const cards = gates.map(function (gate) {
      const card = el("div", "gate-card");
      card.setAttribute("data-testid", "gate-card-" + gate.gate_code);

      const info = el("div", "gate-info");
      const headerRow = el("div", "gate-header-row");
      headerRow.appendChild(el("strong", "", gate.gate_code));
      headerRow.appendChild(
        el("span", "pill pill-info", "Tier " + gate.gate_tier + " " + gate.blast_radius)
      );
      headerRow.appendChild(el("span", statusPillClass(gate.decision), gate.decision));
      info.appendChild(headerRow);

      info.appendChild(el("div", "gate-summary", gate.summary || ""));
      const metaText = gate.decided_by
        ? "Owner: " + gate.owner_role + " | Decided by: " + gate.decided_by + (gate.notes ? " (" + gate.notes + ")" : "")
        : "Owner: " + gate.owner_role + (gate.required_pair && gate.required_pair.length ? " | Dual sign-off pair: " + gate.required_pair.join(" + ") : "");
      info.appendChild(el("div", "gate-submeta", metaText));
      card.appendChild(info);

      if (gate.decision === "PENDING") {
        const actions = el("div", "gate-actions");
        const approveBtn = el("button", "btn btn-success", "Approve");
        approveBtn.type = "button";
        approveBtn.setAttribute("data-testid", "approve-gate-" + gate.gate_code);
        approveBtn.addEventListener("click", function () {
          handleGateDecision(gate.gate_code, "APPROVED");
        });

        const rejectBtn = el("button", "btn btn-danger", "Reject");
        rejectBtn.type = "button";
        rejectBtn.setAttribute("data-testid", "reject-gate-" + gate.gate_code);
        rejectBtn.addEventListener("click", function () {
          handleGateDecision(gate.gate_code, "REJECTED");
        });

        actions.appendChild(approveBtn);
        actions.appendChild(rejectBtn);
        card.appendChild(actions);
      }

      return card;
    });

    container.replaceChildren.apply(container, cards);
  }

  function renderEvalAgents(agents) {
    const grid = document.getElementById("eval-agents-grid");
    if (!grid) {
      return;
    }
    if (agents.length === 0) {
      grid.replaceChildren(el("div", "empty-state", "No Eval Sentinel agents seeded."));
      return;
    }

    const cards = agents.map(function (agent) {
      const card = el("div", "eval-card");
      card.setAttribute("data-testid", "eval-card-" + agent.agent_key);

      const head = el("div", "eval-card-head");
      head.appendChild(el("span", "eval-agent-name", agent.agent_name));
      const tierPill = el("span", statusPillClass(agent.current_tier), agent.current_tier);
      tierPill.setAttribute("data-testid", "eval-tier-" + agent.agent_key);
      head.appendChild(tierPill);
      card.appendChild(head);

      const targetRuns = agent.current_tier === "SHADOW" ? 20 : 50;
      const runsRow = el("div", "eval-metric-row");
      runsRow.appendChild(el("span", "", "Runs (" + agent.stage + ")"));
      runsRow.appendChild(el("span", "", agent.total_runs + " / " + targetRuns));
      card.appendChild(runsRow);

      const runsBar = document.createElement("progress");
      runsBar.className = "eval-progress";
      runsBar.max = targetRuns;
      runsBar.value = Math.min(Number(agent.total_runs || 0), targetRuns);
      card.appendChild(runsBar);

      const scoreRow = el("div", "eval-metric-row");
      const metricLabel = agent.current_tier === "SHADOW"
        ? "Agreement: " + Number(agent.avg_agreement_pct || 0).toFixed(1) + "% (>=85%)"
        : "No-Rework: " + Number(agent.no_rework_pct || 0).toFixed(1) + "% (>=92%)";
      scoreRow.appendChild(el("span", "", metricLabel));
      scoreRow.appendChild(el("span", "", "Policy Blocks: " + Number(agent.critical_policy_blocks || 0)));
      card.appendChild(scoreRow);

      if (agent.blocking_reasons && agent.blocking_reasons.length > 0 && agent.current_tier !== "ACT") {
        card.appendChild(el("div", "eval-reasons", agent.blocking_reasons.join(" • ")));
      } else if (agent.current_tier === "ACT") {
        card.appendChild(
          el("div", "feed-meta", "Graduated to ACT" + (agent.promoted_by ? " by " + agent.promoted_by : ""))
        );
      }

      if (agent.current_tier !== "ACT") {
        const promoteBtn = el(
          "button",
          "btn btn-secondary",
          agent.current_tier === "SHADOW" ? "Check / Promote to ASSIST" : "Promote to ACT (Exec Sign-Off)"
        );
        promoteBtn.type = "button";
        promoteBtn.setAttribute("data-testid", "promote-agent-" + agent.agent_key);
        promoteBtn.addEventListener("click", function () {
          handlePromoteAgent(agent.agent_name);
        });
        card.appendChild(promoteBtn);
      }

      return card;
    });

    grid.replaceChildren.apply(grid, cards);
  }

  function renderModelGarden(cfg) {
    const geminiBtn = document.getElementById("toggle-gemini-btn");
    const claudeBtn = document.getElementById("toggle-claude-btn");
    const fallbackBadge = document.getElementById("model-fallback-badge");
    const statusGrid = document.getElementById("model-garden-status");

    const provider = (cfg.active_provider || "gemini").toLowerCase();
    if (geminiBtn && claudeBtn) {
      geminiBtn.classList.toggle("is-selected", provider === "gemini");
      claudeBtn.classList.toggle("is-selected", provider === "claude");
    }

    if (fallbackBadge) {
      if (cfg.fallback_used) {
        fallbackBadge.textContent = "Fallback -> " + (cfg.effective_coding_model || "gemini-4-neon");
        fallbackBadge.classList.remove("hidden");
        fallbackBadge.className = "pill pill-warning";
      } else {
        fallbackBadge.classList.add("hidden");
      }
    }

    if (!statusGrid) {
      return;
    }

    const pairs = [
      ["Requested Coding Model", cfg.requested_coding_model || "gemini-4-neon"],
      ["Effective Coding Model", cfg.effective_coding_model || "gemini-4-neon"],
      ["Stage 00 Orchestrator", cfg.orchestrator_model || "gemini-4-carbon"],
      ["Batch Eval Sentinel", cfg.eval_batch_model || "gemini-3.8-flash"],
    ];

    const items = pairs.map(function (pair) {
      const box = el("div", "model-kv");
      box.appendChild(el("span", "model-kv-label", pair[0]));
      box.appendChild(el("span", "model-kv-value", pair[1]));
      return box;
    });

    if (cfg.fallback_used && cfg.fallback_reason) {
      const fbBox = el("div", "model-kv");
      fbBox.appendChild(el("span", "model-kv-label", "Fallback Notice"));
      fbBox.appendChild(el("span", "model-kv-value", cfg.fallback_reason));
      items.push(fbBox);
    }

    statusGrid.replaceChildren.apply(statusGrid, items);
  }

  function renderModelArmorFeed(blocks) {
    const feed = document.getElementById("model-armor-feed");
    if (!feed) {
      return;
    }
    if (!blocks || blocks.length === 0) {
      feed.replaceChildren(
        el("div", "empty-state", "No Model Armor blocks yet. Click 'Test Model Armor PII/Injection Block' to trigger live enforcement.")
      );
      return;
    }

    const items = blocks.map(function (blk) {
      const item = el("div", "feed-item feed-item-danger");
      item.setAttribute("data-testid", "model-armor-block-item");

      const head = el("div", "feed-head");
      head.appendChild(el("span", "", "BLOCKED_MODEL_ARMOR (" + (blk.template || "aidlc-policy-guard") + ")"));
      head.appendChild(el("span", "pill pill-danger", (blk.matched_filters || []).join(", ") || "policy_match"));
      item.appendChild(head);

      item.appendChild(el("div", "", blk.redacted_excerpt || "[Redacted payload]"));
      item.appendChild(
        el("div", "feed-meta", (blk.stage || "02_DEFINE") + " • " + (blk.artifact_type || "prd") + " • " + (blk.event_ts || ""))
      );
      return item;
    });
    feed.replaceChildren.apply(feed, items);
  }

  function renderIncidents(incidents) {
    const feed = document.getElementById("incident-feed");
    if (!feed) {
      return;
    }
    if (!incidents || incidents.length === 0) {
      feed.replaceChildren(el("div", "empty-state", "No back-loop retries or P0 incidents recorded."));
      return;
    }

    const items = incidents.map(function (inc) {
      const isSevere = inc.mode === "P0_HOTFIX" || inc.circuit_breaker_open;
      const item = el("div", "feed-item " + (isSevere ? "feed-item-danger" : "feed-item-warning"));
      item.setAttribute("data-testid", "incident-item");

      const head = el("div", "feed-head");
      const label = inc.mode === "P0_HOTFIX"
        ? "P0_HOTFIX -> " + (inc.target_stage || "05_BUILD")
        : inc.circuit_breaker_open
          ? "CIRCUIT BREAKER OPEN -> " + (inc.escalation_gate_code || "P1.CB")
          : "VERIFY_RETRY #" + inc.retry_count + " -> 05_BUILD";
      head.appendChild(el("span", "", label));
      head.appendChild(el("span", isSevere ? "pill pill-danger" : "pill pill-warning", inc.mode));
      item.appendChild(head);

      item.appendChild(el("div", "", inc.reason || ""));
      item.appendChild(el("div", "feed-meta", inc.event_ts || ""));
      return item;
    });
    feed.replaceChildren.apply(feed, items);
  }

  function parseEventDetails(ev) {
    if (ev && typeof ev.details === "object" && ev.details !== null) {
      return ev.details;
    }
    if (ev && typeof ev.details_json === "string" && ev.details_json.trim()) {
      try {
        const parsed = JSON.parse(ev.details_json);
        if (parsed && typeof parsed === "object") {
          return parsed;
        }
      } catch (_err) {
        // ignore malformed JSON
      }
    }
    return {};
  }

  function formatEventClock(isoTs) {
    if (!isoTs) {
      return "";
    }
    try {
      const dt = new Date(isoTs);
      if (!Number.isNaN(dt.getTime())) {
        return dt.toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        });
      }
    } catch (_err) {
      // fall through
    }
    return String(isoTs).slice(11, 19);
  }

  function describeEvent(ev) {
    const details = parseEventDetails(ev);
    const rawType =
      ev.event_type ||
      details.event_type ||
      details.event ||
      (ev.policy_status === "BLOCKED_MODEL_ARMOR"
        ? "BLOCKED_MODEL_ARMOR"
        : ev.artifact_uri
          ? "ARTIFACT_PUBLISHED"
          : "STAGE_EVENT");
    const evType = String(rawType).toUpperCase();
    const stage = ev.stage || ev.gate_code || details.gate_code || "";
    const clock = formatEventClock(ev.event_ts);

    let tone = "feed-item-info";
    if (
      evType.includes("BLOCKED") ||
      evType.includes("P0") ||
      evType.includes("REJECT") ||
      evType.includes("BREAKER") ||
      ev.policy_status === "BLOCKED_MODEL_ARMOR"
    ) {
      tone = "feed-item-danger";
    } else if (evType.includes("VERIFY") || evType.includes("RETRY") || evType.includes("REQUEST")) {
      tone = "feed-item-warning";
    } else if (
      evType === "CONVERSION_TELEMETRY" ||
      evType === "ARTIFACT_PUBLISHED" ||
      evType.includes("APPROVED") ||
      evType.includes("RELEASED") ||
      evType.includes("PROMOTED")
    ) {
      tone = "feed-item-success";
    }

    let detailText = "";
    if (evType === "CONVERSION_TELEMETRY" || details.order_id) {
      const parts = [];
      if (details.order_id) {
        parts.push("Order " + details.order_id);
      }
      if (details.plan_name || details.plan_id) {
        parts.push(details.plan_name || details.plan_id);
      }
      if (typeof details.monthly_total === "number") {
        parts.push("$" + details.monthly_total.toFixed(2) + "/mo");
      }
      if (details.promo_applied && typeof details.total_discount === "number") {
        const code = details.promo_code ? " " + details.promo_code : "";
        parts.push("-$" + details.total_discount.toFixed(2) + code);
      }
      if (details.customer_email_masked) {
        parts.push(details.customer_email_masked);
      }
      detailText = parts.join(" · ");
    } else if (evType === "BLOCKED_MODEL_ARMOR" || ev.policy_status === "BLOCKED_MODEL_ARMOR") {
      const filters = Array.isArray(details.matched_filters)
        ? details.matched_filters.join(", ")
        : "";
      detailText = filters
        ? "Model Armor blocked write (" + filters + ")"
        : "Model Armor blocked unsafe payload before GCS write";
    } else if (evType === "DEMO_RESET") {
      detailText = "Play 1 baseline restored (Stage 01 Discover docs, gates & eval counters)";
    } else if (ev.artifact_uri) {
      const fileName = String(ev.artifact_uri).split("/").pop() || ev.artifact_uri;
      const shaText = ev.artifact_sha256 ? " · SHA-256 " + shortSha(ev.artifact_sha256) : "";
      const surf = ev.actor_surface ? " via " + ev.actor_surface : "";
      detailText = "Published " + fileName + shaText + surf;
    } else if (ev.gate_code || details.gate_code) {
      const gCode = ev.gate_code || details.gate_code;
      const dec = ev.decision || details.decision || evType;
      const who = ev.decided_by || details.decided_by;
      detailText = "Gate " + gCode + " " + dec + (who ? " by " + who : "");
    } else if (ev.reason || details.reason) {
      detailText = String(ev.reason || details.reason);
    } else {
      detailText = String(ev.agent_name || ev.model_id || "Live telemetry event");
    }

    const metaParts = [];
    if (ev.agent_name) {
      metaParts.push(ev.agent_name);
    }
    if (ev.actor_surface) {
      metaParts.push(ev.actor_surface);
    }
    if (ev.model_id) {
      metaParts.push(ev.model_id);
    }
    if (ev.policy_status) {
      metaParts.push(ev.policy_status);
    }
    if (clock) {
      metaParts.push(clock);
    }

    return {
      evType: evType,
      stage: stage,
      tone: tone,
      detailText: detailText,
      metaText: metaParts.join(" · "),
    };
  }

  let latestLiveEventId = null;
  let eventFeedClearedBeforeTs = null;

  function renderEvents(events) {
    const feed = document.getElementById("event-feed");
    if (!feed) {
      return;
    }
    const visibleEvents = (events || []).filter(function (ev) {
      if (!eventFeedClearedBeforeTs) {
        return true;
      }
      if (!ev || !ev.event_ts) {
        return true;
      }
      return String(ev.event_ts) >= eventFeedClearedBeforeTs;
    });
    if (visibleEvents.length === 0) {
      feed.replaceChildren(
        el(
          "div",
          "empty-state",
          eventFeedClearedBeforeTs
            ? "Event stream cleared. Waiting for new live Pub/Sub -> SSE events..."
            : "Waiting for live Pub/Sub -> SSE events..."
        )
      );
      return;
    }

    const items = visibleEvents.slice(0, 15).map(function (ev) {
      const info = describeEvent(ev);
      const isFresh = Boolean(latestLiveEventId && ev.event_id && ev.event_id === latestLiveEventId);
      const item = el("div", "feed-item " + info.tone + (isFresh ? " feed-item-new" : ""));
      item.setAttribute("data-testid", "event-feed-item");

      const head = el("div", "feed-head");
      head.appendChild(el("span", "feed-title", info.evType));
      head.appendChild(el("span", "feed-meta", info.stage));
      item.appendChild(head);

      if (info.detailText) {
        item.appendChild(el("div", "feed-detail", info.detailText));
      }
      if (info.metaText) {
        item.appendChild(el("div", "feed-meta", info.metaText));
      }
      return item;
    });
    feed.replaceChildren.apply(feed, items);
  }

  // --- Interactive Action Handlers ---

  async function handleGateDecision(gateCode, decision) {
    const approverInput = document.getElementById("gate-approver-input");
    const notesInput = document.getElementById("gate-notes-input");
    const approver = (approverInput && approverInput.value.trim()) || "Control Tower Operator";
    const notes = (notesInput && notesInput.value.trim()) || ("Decided via Control Tower UI: " + decision);

    try {
      const res = await apiJson("/api/gates/decide", {
        method: "POST",
        body: JSON.stringify({
          play_id: DEFAULT_PLAY_ID,
          gate_code: gateCode,
          approver_name: approver,
          decision: decision,
          notes: notes,
        }),
      });
      if (res.status === "REJECTED") {
        showBanner("Gate " + gateCode + " REJECTED — Play status: " + res.play_status, "danger");
      } else if (res.pending_siblings && res.pending_siblings.length > 0) {
        showBanner(
          "Gate " + gateCode + " APPROVED — Still paused awaiting: " + res.pending_siblings.join(", "),
          "warning"
        );
      } else {
        showBanner("Gate " + gateCode + " " + res.status + " — Play status: " + res.play_status, "success");
      }
      await refreshState();
    } catch (err) {
      showBanner("Gate decision error: " + err.message, "danger");
    }
  }

  async function handleRunEvalBatch() {
    const agentSelect = document.getElementById("eval-agent-select");
    const runsSelect = document.getElementById("eval-runs-select");
    const execInput = document.getElementById("exec-approver-input");
    const btn = document.getElementById("run-eval-batch-btn");
    const panel = document.getElementById("eval-progress-panel");
    const stepLabel = document.getElementById("eval-progress-step");
    const timerLabel = document.getElementById("eval-elapsed-timer");
    const progressBar = document.getElementById("eval-progress-bar");
    const logList = document.getElementById("eval-progress-log");

    const agentName = (agentSelect && agentSelect.value) || "Spec Writer";
    const runs = Number((runsSelect && runsSelect.value) || 5);
    const execApprover = (execInput && execInput.value.trim()) || "";

    if (btn) {
      btn.disabled = true;
    }
    if (panel) {
      panel.classList.remove("hidden");
    }
    if (progressBar) {
      progressBar.max = runs;
      progressBar.value = 0;
    }
    if (stepLabel) {
      stepLabel.textContent = "Step 0/" + runs + " — Connecting to Eval Sentinel...";
    }
    if (logList) {
      logList.replaceChildren();
    }

    const startMs = Date.now();
    if (evalTimerHandle) {
      window.clearInterval(evalTimerHandle);
    }
    evalTimerHandle = window.setInterval(function () {
      if (timerLabel) {
        timerLabel.textContent = ((Date.now() - startMs) / 1000).toFixed(1) + "s";
      }
    }, 100);

    try {
      const resp = await fetch(buildUrl("/api/evals/run-batch"), {
        method: "POST",
        headers: buildHeaders(),
        body: JSON.stringify({
          agent_name: agentName,
          runs: runs,
          base_agreement: 89.5,
          rework_rate: 0.0,
          policy_violation: false,
          exec_approver: execApprover,
          play_id: DEFAULT_PLAY_ID,
        }),
      });
      if (!resp.ok || !resp.body) {
        throw new Error("Eval batch failed (" + resp.status + ")");
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      let finalPayload = null;

      while (true) {
        const chunk = await reader.read();
        if (chunk.done) {
          break;
        }
        buffer += decoder.decode(chunk.value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        lines.forEach(function (line) {
          const trimmed = line.trim();
          if (!trimmed) {
            return;
          }
          const msg = JSON.parse(trimmed);
          if (progressBar && typeof msg.step === "number") {
            progressBar.max = msg.total || runs;
            progressBar.value = msg.step;
          }
          if (stepLabel) {
            stepLabel.textContent = "Step " + msg.step + "/" + (msg.total || runs) + " — " + (msg.message || msg.status);
          }
          if (timerLabel && typeof msg.elapsed_ms === "number") {
            timerLabel.textContent = (msg.elapsed_ms / 1000).toFixed(1) + "s";
          }
          if (logList && msg.message) {
            logList.appendChild(el("li", "", msg.message));
          }
          if (msg.status === "completed") {
            finalPayload = msg;
          }
        });
      }

      if (finalPayload && finalPayload.promoted) {
        showBanner(
          "Eval Sentinel promoted " + agentName + " to " + finalPayload.promoted_to + "!",
          "success"
        );
      } else {
        showBanner("Shadow Eval Batch completed for " + agentName + ".", "success");
      }
      await refreshState();
    } catch (err) {
      showBanner("Shadow Eval Batch error: " + err.message, "danger");
    } finally {
      if (evalTimerHandle) {
        window.clearInterval(evalTimerHandle);
        evalTimerHandle = null;
      }
      if (btn) {
        btn.disabled = false;
      }
    }
  }

  async function handlePromoteAgent(agentName) {
    const execInput = document.getElementById("exec-approver-input");
    const execApprover = (execInput && execInput.value.trim()) || "";
    try {
      const res = await apiJson("/api/evals/promote", {
        method: "POST",
        body: JSON.stringify({
          agent_name: agentName,
          exec_approver: execApprover,
          play_id: DEFAULT_PLAY_ID,
        }),
      });
      if (res.promoted) {
        showBanner("Promoted " + agentName + " to " + res.promoted_to + "!", "success");
      } else if (res.blocking_reasons && res.blocking_reasons.length > 0) {
        showBanner("Promotion blocked for " + agentName + ": " + res.blocking_reasons.join("; "), "warning");
      } else {
        showBanner(agentName + " status: " + res.status, "info");
      }
      await refreshState();
    } catch (err) {
      showBanner("Promotion check failed: " + err.message, "danger");
    }
  }

  async function handleModelToggle(provider) {
    const geminiBtn = document.getElementById("toggle-gemini-btn");
    const claudeBtn = document.getElementById("toggle-claude-btn");
    const reqSeq = ++modelToggleSeq;

    if (geminiBtn) {
      geminiBtn.disabled = true;
    }
    if (claudeBtn) {
      claudeBtn.disabled = true;
    }

    try {
      const res = await apiJson("/api/model-garden/toggle", {
        method: "POST",
        body: JSON.stringify({ provider: provider, play_id: DEFAULT_PLAY_ID }),
      });
      if (reqSeq !== modelToggleSeq) {
        return;
      }
      const cfg = res.model_config || {};
      if (cfg.fallback_used) {
        showBanner(
          "Requested " + cfg.requested_coding_model + " -> graceful fallback to " + cfg.effective_coding_model,
          "warning"
        );
      } else {
        showBanner("Active coding model switched to " + cfg.effective_coding_model, "success");
      }
      await refreshState();
    } catch (err) {
      if (reqSeq === modelToggleSeq) {
        showBanner("Model Garden toggle failed: " + err.message, "danger");
      }
    } finally {
      if (reqSeq === modelToggleSeq) {
        if (geminiBtn) {
          geminiBtn.disabled = false;
        }
        if (claudeBtn) {
          claudeBtn.disabled = false;
        }
      }
    }
  }

  async function handleModelArmorTest(useCleanPayload) {
    const textarea = document.getElementById("model-armor-input");
    const content = useCleanPayload
      ? "# Clean SimpleTelecom Auto-Pay Promo Check\n\nApproved synthetic promo terms: Save $25/mo with Internet + Mobile Bundle + Auto-Pay."
      : ((textarea && textarea.value.trim()) || "");
    try {
      const res = await apiJson("/api/model-armor/test", {
        method: "POST",
        body: JSON.stringify({
          play_id: DEFAULT_PLAY_ID,
          stage: "02_DEFINE",
          artifact_type: useCleanPayload ? "prd" : "prd_unsafe_test",
          content: content,
          author_role: "Product Manager",
        }),
      });
      if (res.blocked || res.status === "BLOCKED_MODEL_ARMOR") {
        showBanner(
          "Model Armor BLOCKED payload (" + (res.matched_filters || []).join(", ") + ") — GCS write refused!",
          "danger"
        );
      } else {
        showBanner("Model Armor PASS — Published clean artifact SHA-256 " + shortSha(res.sha256), "success");
      }
      await refreshState();
    } catch (err) {
      showBanner("Model Armor test error: " + err.message, "danger");
    }
  }

  async function handleIncidentTrigger(mode) {
    const reason = mode === "P0_HOTFIX"
      ? "Guardrail Watch checkout conversion drop >15% on simpletelecom-buyflow"
      : "Simulated Verify stage automated test regression";
    try {
      const res = await apiJson("/api/incidents/trigger", {
        method: "POST",
        body: JSON.stringify({
          play_id: DEFAULT_PLAY_ID,
          mode: mode,
          reason: reason,
        }),
      });
      if (res.status === "CIRCUIT_BREAKER_OPEN") {
        showBanner(
          "CIRCUIT BREAKER OPEN after retry #" + res.retry_count + " — Escalated to human gate " + res.escalation_gate_code,
          "danger"
        );
      } else if (res.status === "P0_FASTTRACK_ACTIVE") {
        showBanner(
          "P0 Hotfix Fast-Track active — Bypassed stages 01-04 straight to 05 Build with post-hoc audit!",
          "danger"
        );
      } else {
        showBanner(
          "Verify Failure Retry #" + res.retry_count + "/2 routed back to 05 Build.",
          "warning"
        );
      }
      await refreshState();
    } catch (err) {
      showBanner("Incident trigger error: " + err.message, "danger");
    }
  }

  async function handleTrackChange(track) {
    try {
      const res = await apiJson("/api/play/track", {
        method: "POST",
        body: JSON.stringify({
          play_id: DEFAULT_PLAY_ID,
          track: track,
        }),
      });
      const meta = res.track_metadata || {};
      showBanner(
        "Right-Sized Track updated to " +
          res.track +
          " (" +
          (meta.total_gates !== undefined ? meta.total_gates : "") +
          " gates, " +
          (meta.sync_gates !== undefined ? meta.sync_gates : "") +
          " sync pauses).",
        "success"
      );
      await refreshState();
    } catch (err) {
      showBanner("Track update error: " + err.message, "danger");
    }
  }

  function handleClearEvents() {
    eventFeedClearedBeforeTs = new Date().toISOString();
    latestLiveEventId = null;
    renderEvents((currentState && currentState.recent_events) || []);
  }

  async function handleDemoReset() {
    const btn = document.getElementById("reset-demo-btn");
    const startedAt = Date.now();
    let timerHandle = null;
    if (btn) {
      btn.disabled = true;
      btn.classList.add("btn-loading");
      btn.textContent = "Resetting… 0.0s";
      timerHandle = window.setInterval(function () {
        const secs = ((Date.now() - startedAt) / 1000).toFixed(1);
        btn.textContent = "Resetting… " + secs + "s";
      }, 100);
    }
    showBanner("Restoring Play 1 baseline state (Firestore, GCS Stage 01 Discover docs & gates)…", "warning");

    try {
      const res = await apiJson("/api/demo/reset", { method: "POST" });
      const resetTs =
        (res && res.seed && res.seed.event && res.seed.event.event_ts) ||
        new Date(startedAt).toISOString();
      eventFeedClearedBeforeTs = resetTs;
      latestLiveEventId =
        (res && res.seed && res.seed.event && res.seed.event.event_id) || null;
      if (res.state) {
        currentState = res.state;
        renderDashboard(res.state);
      } else {
        await refreshState();
      }
      const elapsed = ((Date.now() - startedAt) / 1000).toFixed(1);
      showBanner("Demo state cleanly restored to Play 1 baseline (" + elapsed + "s).", "success");
    } catch (err) {
      showBanner("Reset Demo State error: " + err.message, "danger");
    } finally {
      if (timerHandle !== null) {
        window.clearInterval(timerHandle);
      }
      if (btn) {
        btn.disabled = false;
        btn.classList.remove("btn-loading");
        btn.textContent = "Reset Demo State";
      }
    }
  }

  // --- SSE Connection (Strict Live vs Offline Channel) ---

  function connectSSE() {
    if (eventSource) {
      eventSource.close();
      eventSource = null;
    }
    const badge = document.getElementById("sse-status-badge");
    const offline = isOfflineEnabled();
    if (badge) {
      badge.textContent = offline ? "SSE: Offline Connecting" : "SSE: Connecting";
      badge.className = "pill pill-sse-connecting";
    }

    const url = buildUrl("/api/events");
    eventSource = new EventSource(url);

    eventSource.addEventListener("connected", function (evt) {
      let info = {};
      try {
        info = JSON.parse(evt.data);
      } catch (_err) {
        // ignore parse errors
      }
      if (badge) {
        if (info.channel === "offline" || offline) {
          badge.textContent = "SSE: Connected (Offline)";
          badge.className = "pill pill-sse-offline";
        } else {
          badge.textContent = "SSE: Live Connected";
          badge.className = "pill pill-sse-live";
        }
      }
    });

    eventSource.addEventListener("aidlc_event", function (evt) {
      try {
        const data = JSON.parse(evt.data);
        if (data.event_id && seenEventIds.has(data.event_id)) {
          return;
        }
        if (data.event_id) {
          seenEventIds.add(data.event_id);
          latestLiveEventId = data.event_id;
          if (seenEventIds.size > 200) {
            seenEventIds.clear();
          }
        }
        const info = describeEvent(data);
        if (
          info.evType === "CONVERSION_TELEMETRY" ||
          info.evType === "ARTIFACT_PUBLISHED" ||
          info.evType === "BLOCKED_MODEL_ARMOR"
        ) {
          const bannerTone =
            info.evType === "BLOCKED_MODEL_ARMOR" ? "danger" : "success";
          showBanner(
            "Live Pub/Sub -> SSE [" + info.evType + " · " + (info.stage || "LIVE") + "]: " + info.detailText,
            bannerTone
          );
        }
      } catch (_err) {
        // refresh regardless
      }
      refreshState().catch(function () {
        // non-fatal background refresh error
      });
    });

    eventSource.onerror = function () {
      if (badge) {
        badge.textContent = "SSE: Reconnecting";
        badge.className = "pill pill-sse-connecting";
      }
    };
  }

  function wireControls() {
    const offlineToggle = document.getElementById("offline-toggle");
    if (offlineToggle) {
      offlineToggle.checked = isOfflineEnabled();
      offlineToggle.addEventListener("change", function () {
        setOfflineEnabled(offlineToggle.checked);
        connectSSE();
        refreshState()
          .then(function () {
            showBanner(
              offlineToggle.checked
                ? "Offline Demo Fallback enabled (isolated local demo store)."
                : "Switched back to Live GCP Execution mode.",
              offlineToggle.checked ? "warning" : "success"
            );
          })
          .catch(function (err) {
            showBanner("Mode switch error: " + err.message, "danger");
          });
      });
    }

    const resetBtn = document.getElementById("reset-demo-btn");
    if (resetBtn) {
      resetBtn.addEventListener("click", handleDemoReset);
    }

    const dismissBtn = document.getElementById("action-banner-dismiss");
    if (dismissBtn) {
      dismissBtn.addEventListener("click", hideBanner);
    }

    const clearEventsBtn = document.getElementById("clear-events-btn");
    if (clearEventsBtn) {
      clearEventsBtn.addEventListener("click", handleClearEvents);
    }

    const evalBtn = document.getElementById("run-eval-batch-btn");
    if (evalBtn) {
      evalBtn.addEventListener("click", handleRunEvalBatch);
    }

    const geminiBtn = document.getElementById("toggle-gemini-btn");
    if (geminiBtn) {
      geminiBtn.addEventListener("click", function () {
        handleModelToggle("gemini");
      });
    }

    const claudeBtn = document.getElementById("toggle-claude-btn");
    if (claudeBtn) {
      claudeBtn.addEventListener("click", function () {
        handleModelToggle("claude");
      });
    }

    const blockBtn = document.getElementById("test-model-armor-block-btn");
    if (blockBtn) {
      blockBtn.addEventListener("click", function () {
        handleModelArmorTest(false);
      });
    }

    const cleanBtn = document.getElementById("test-model-armor-clean-btn");
    if (cleanBtn) {
      cleanBtn.addEventListener("click", function () {
        handleModelArmorTest(true);
      });
    }

    const verifyFailBtn = document.getElementById("trigger-verify-fail-btn");
    if (verifyFailBtn) {
      verifyFailBtn.addEventListener("click", function () {
        handleIncidentTrigger("VERIFY_FAIL");
      });
    }

    const p0Btn = document.getElementById("trigger-p0-hotfix-btn");
    if (p0Btn) {
      p0Btn.addEventListener("click", function () {
        handleIncidentTrigger("P0_HOTFIX");
      });
    }

    ["FAST", "STANDARD", "DEEP"].forEach(function (trackKey) {
      const btn = document.getElementById("track-btn-" + trackKey);
      if (btn) {
        btn.addEventListener("click", function () {
          handleTrackChange(trackKey);
        });
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    wireControls();
    connectSSE();
    refreshState().catch(function (err) {
      showBanner("Initial state load failed: " + err.message, "danger");
    });
  });
})();
