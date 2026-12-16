// Copyright 2026 Google LLC
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

(function () {
  "use strict";

  const params = new URLSearchParams(window.location.search);
  const sidecarToken = params.get("token") || "";
  let busy = false;

  function makeEl(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) {
      node.className = cls;
    }
    if (text !== undefined && text !== null) {
      node.textContent = String(text);
    }
    return node;
  }

  async function spawnAction(playId, actionKind) {
    const strip = document.getElementById("watcher-strip");
    if (strip) {
      strip.textContent = "Opening conversation in Google Antigravity for " + playId + "...";
    }
    const headers = { "Content-Type": "application/json" };
    if (sidecarToken) {
      headers["X-Sidecar-Token"] = sidecarToken;
    }
    try {
      const res = await window.fetch("/api/spawn", {
        method: "POST",
        headers: headers,
        body: JSON.stringify({ play_id: playId, action: actionKind }),
      });
      const body = await res.json();
      if (strip) {
        strip.textContent = body.ok
          ? "Opened AGY conversation: " + (body.title || playId)
          : "Spawn error: " + (body.error || "failed");
      }
      await loadInbox();
    } catch (err) {
      if (strip) {
        strip.textContent = "Request failed: " + String(err && err.message ? err.message : err);
      }
    }
  }

  function renderPayload(data) {
    const listWrap = document.getElementById("list-wrap");
    const hdrSub = document.getElementById("hdr-sub");
    const pinBadge = document.getElementById("pin-badge");
    const strip = document.getElementById("watcher-strip");
    if (!listWrap) {
      return;
    }
    listWrap.replaceChildren();

    const activeRel = data.active_release || {};
    if (hdrSub) {
      hdrSub.textContent =
        "Storefront LIVE: " +
        (activeRel.play_id || "P1-BUYFLOW-001") +
        " (-$" +
        (activeRel.promo_discount_usd ?? 25) +
        "/mo · " +
        (activeRel.promo_term_months ?? 24) +
        "m)  ·  Last Poll: " +
        (data.refreshed_at || "now");
    }
    if (pinBadge) {
      const shaShort = (data.local_pinned_sha256 || "").slice(0, 10);
      pinBadge.textContent =
        "Local .sdd/: " + (data.local_pinned_play_id || "P1-BUYFLOW-001") + (shaShort ? " (" + shaShort + "...)" : "");
    }
    if (strip && data.last_spawned_notice) {
      strip.textContent = data.last_spawned_notice;
    }

    const workflows = Array.isArray(data.workflows) ? data.workflows : [];
    if (workflows.length === 0) {
      listWrap.appendChild(makeEl("div", "empty-note", "No Buyflow workflow instances returned."));
      return;
    }

    for (const wf of workflows) {
      const card = makeEl("div", wf.is_new_incoming ? "wf-card wf-card-incoming" : "wf-card");

      const top = makeEl("div", "row-top");
      const idWrap = makeEl("div", "id-wrap");
      idWrap.appendChild(makeEl("span", "wf-id", wf.play_id || ""));
      if (wf.is_new_incoming) {
        idWrap.appendChild(makeEl("span", "pill pill-new", "NEW INCOMING SPEC"));
      }
      if (wf.auto_spawned) {
        idWrap.appendChild(makeEl("span", "pill pill-spawned", "AUTO-OPENED IN AGY"));
      }
      if (wf.is_pinned_locally) {
        idWrap.appendChild(makeEl("span", "pill pill-pinned", "PINNED IN .SDD/"));
      }
      if (wf.is_live_release) {
        idWrap.appendChild(makeEl("span", "pill pill-live", "STOREFRONT LIVE"));
      }
      top.appendChild(idWrap);
      top.appendChild(makeEl("span", "wf-track", (wf.track || "STANDARD") + " · " + (wf.status || "ACTIVE")));
      card.appendChild(top);

      card.appendChild(makeEl("div", "wf-title", wf.title || wf.play_id));
      card.appendChild(
        makeEl(
          "div",
          "wf-meta",
          "Originator: " +
            (wf.originator_name || "Product") +
            " (" +
            (wf.originator_surface_label || "Gemini for business") +
            ")  ·  Promo: -$" +
            (wf.promo_discount_usd ?? 25) +
            "/mo · " +
            (wf.promo_term_months ?? 24) +
            "m"
        )
      );

      const shaText =
        wf.prd_ready && wf.prd_sha256
          ? "Stage 02 PRD Sealed · Model Armor: PASSED · sha256:" + wf.prd_sha256.slice(0, 24) + "..."
          : "Stage 02 PRD: Waiting for upstream publish_artifact";
      card.appendChild(makeEl("div", "wf-sha", shaText));

      const btnRow = makeEl("div", "btn-row");
      const pullBtn = makeEl(
        "button",
        wf.is_new_incoming ? "btn btn-pri" : "btn btn-sec",
        "Pull & Open Conversation (/pull-play-spec)"
      );
      pullBtn.type = "button";
      pullBtn.addEventListener("click", function () {
        spawnAction(wf.play_id, "pull_spec");
      });
      btnRow.appendChild(pullBtn);

      const revBtn = makeEl("button", "btn btn-sec", "Open Clean-Slate Audit (/maker-checker-review)");
      revBtn.type = "button";
      revBtn.addEventListener("click", function () {
        spawnAction(wf.play_id, "review");
      });
      btnRow.appendChild(revBtn);

      card.appendChild(btnRow);
      listWrap.appendChild(card);
    }
  }

  async function loadInbox() {
    if (busy) {
      return;
    }
    busy = true;
    try {
      const res = await window.fetch("/api/inbox", { cache: "no-store" });
      if (res.ok) {
        const data = await res.json();
        renderPayload(data);
      }
    } catch (_err) {
      // Keep previous view during transient poll error
    } finally {
      busy = false;
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    const refreshBtn = document.getElementById("refresh-btn");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", function () {
        loadInbox();
      });
    }
    loadInbox();
    window.setInterval(loadInbox, 5000);
  });
})();
