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

(() => {
  "use strict";

  const state = {
    planId: "fiber-500",
    bundleMobile: false,
    autopayEnabled: false,
    version: "v2",
    playId: "P1-BUYFLOW-001",
    promoDiscountUsd: null,
    promoTermMonths: null,
    effectivePromoDiscountUsd: 25,
    effectivePromoTermMonths: 24,
    verifyFailMode: false,
    changeTicketId: "CHG-2026-4100",
    lastQuote: null,
  };

  let quoteRequestSeq = 0;
  let quoteAbortController = null;

  function formatMoney(value) {
    const num = Number(value || 0);
    return "$" + num.toFixed(2);
  }

  function formatDiscount(value) {
    const num = Number(value || 0);
    return "-$" + num.toFixed(2);
  }

  function getEl(id) {
    return document.getElementById(id);
  }

  function updateSelectionVisuals() {
    const cards = document.querySelectorAll(".plan-card");
    cards.forEach((card) => {
      const radio = card.querySelector("input[type='radio']");
      const selected = Boolean(radio && radio.checked);
      card.classList.toggle("is-selected", selected);
    });

    const bundleCard = document.querySelector("[data-testid='bundle-mobile-card']");
    if (bundleCard) {
      bundleCard.classList.toggle("is-active", state.bundleMobile);
    }

    const autopayCard = document.querySelector("[data-testid='autopay-card']");
    if (autopayCard) {
      autopayCard.classList.toggle("is-active", state.autopayEnabled);
    }
  }

  function applyDynamicPromoCopy() {
    const total = Number(state.effectivePromoDiscountUsd ?? 25);
    const term = Number(state.effectivePromoTermMonths ?? 24);
    const autopay = Math.min(10, total);
    const bonus = Math.max(0, total - autopay);
    const totalFmt = Number.isInteger(total) ? String(total) : total.toFixed(2);
    const autopayFmt = autopay.toFixed(2);
    const bonusShort = Number.isInteger(bonus) ? String(bonus) : bonus.toFixed(2);
    const bonusFmt = bonus.toFixed(2);

    const savingsTag = getEl("addons-savings-tag");
    if (savingsTag) {
      savingsTag.textContent = "Save up to $" + totalFmt + "/mo";
    }
    const mobileDesc = getEl("mobile-addon-desc");
    if (mobileDesc) {
      mobileDesc.textContent =
        bonus > 0
          ? "Unlimited 5G talk, text, and nationwide data on SimpleTelecom Mobile. Pair with Auto-Pay to unlock the $" +
            bonusShort +
            "/mo Bundle bonus."
          : "Unlimited 5G talk, text, and nationwide data on SimpleTelecom Mobile. Pair with Paperless Auto-Pay for monthly broadband savings.";
    }
    const autopayPill = getEl("autopay-savings-pill");
    if (autopayPill) {
      autopayPill.textContent =
        bonus > 0
          ? "-$" + autopayFmt + "/mo (+$" + bonusShort + " Bundle bonus)"
          : "-$" + autopayFmt + "/mo Auto-Pay";
    }
    const autopayDesc = getEl("autopay-addon-desc");
    if (autopayDesc) {
      autopayDesc.textContent =
        bonus > 0
          ? "Automatic monthly payment saves $" +
            autopayFmt +
            "/mo on broadband and unlocks an extra $" +
            bonusFmt +
            "/mo when bundled with Unlimited 5G Mobile."
          : "Automatic monthly payment saves $" + autopayFmt + "/mo on your monthly broadband plan.";
    }
    const termFootnote = getEl("quote-term-footnote");
    if (termFootnote) {
      termFootnote.textContent =
        "Taxes & regulatory fees excluded · " + term + "-mo promo lock";
    }
  }

  function renderVerifyHealthUi(failed) {
    state.verifyFailMode = Boolean(failed);
    const verifyBadge = getEl("verify-health-badge");
    if (verifyBadge) {
      verifyBadge.classList.toggle("badge-pass", !state.verifyFailMode);
      verifyBadge.classList.toggle("badge-fail", state.verifyFailMode);
      verifyBadge.textContent = state.verifyFailMode ? "Verify: FAIL" : "Verify: PASS";
    }
    const toggleBtn = getEl("toggle-verify-fail-btn");
    if (toggleBtn) {
      toggleBtn.classList.toggle("is-fail-active", state.verifyFailMode);
      toggleBtn.textContent = state.verifyFailMode
        ? "Restore Verify PASS"
        : "Trigger Verify Probe Failure";
    }
  }

  function renderQuote(quote) {
    state.lastQuote = quote;
    state.version = quote.version || state.version;

    const versionBadge = getEl("buyflow-version-badge");
    if (versionBadge) {
      versionBadge.textContent = "Buyflow " + state.version;
    }

    const planLabel = getEl("quote-plan-label");
    if (planLabel) {
      planLabel.textContent = quote.plan_name;
    }

    getEl("quote-base-price").textContent = formatMoney(quote.base_internet_price);
    getEl("quote-mobile-price").textContent = formatMoney(quote.mobile_addon_price);
    getEl("quote-subtotal").textContent = formatMoney(quote.subtotal);
    getEl("quote-autopay-discount").textContent = formatDiscount(quote.autopay_discount);
    getEl("quote-bundle-discount").textContent = formatDiscount(quote.bundle_promo_discount);
    getEl("quote-total-discount").textContent = formatMoney(quote.total_discount) + "/mo";
    getEl("quote-monthly-total").textContent = formatMoney(quote.monthly_total);

    const promoBadge = getEl("quote-promo-badge");
    if (promoBadge) {
      promoBadge.classList.remove("badge-muted", "badge-savings", "badge-info");
      if (quote.promo_applied && quote.promo_code) {
        promoBadge.textContent = quote.promo_code;
        promoBadge.classList.add("badge-savings");
      } else if (quote.promo_code) {
        promoBadge.textContent = quote.promo_code;
        promoBadge.classList.add("badge-info");
      } else {
        promoBadge.textContent = "Standard Rate";
        promoBadge.classList.add("badge-muted");
      }
    }

    const banner = getEl("eligibility-banner");
    const eligibilityBadge = getEl("eligibility-badge");
    const eligibilityCopy = getEl("eligibility-copy");
    if (banner && eligibilityBadge && eligibilityCopy) {
      banner.classList.toggle("is-eligible", Boolean(quote.promo_applied));
      eligibilityBadge.textContent = quote.promo_applied
        ? "PROMO APPLIED: " + (quote.promo_code || "BUNDLE")
        : "PROMO ELIGIBILITY";
      eligibilityCopy.textContent = quote.eligibility_copy;
    }
  }

  async function refreshQuote() {
    updateSelectionVisuals();
    const reqId = ++quoteRequestSeq;
    if (quoteAbortController) {
      quoteAbortController.abort();
    }
    const controller =
      typeof AbortController !== "undefined" ? new AbortController() : null;
    quoteAbortController = controller;

    try {
      const quoteBody = {
        plan_id: state.planId,
        bundle_mobile: state.bundleMobile,
        autopay_enabled: state.autopayEnabled,
      };
      if (state.promoDiscountUsd !== null) {
        quoteBody.promo_discount_usd = state.promoDiscountUsd;
      }
      if (state.promoTermMonths !== null) {
        quoteBody.promo_term_months = state.promoTermMonths;
      }
      const fetchOptions = {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(quoteBody),
      };
      if (controller) {
        fetchOptions.signal = controller.signal;
      }
      const response = await fetch("/api/quote", fetchOptions);
      if (reqId !== quoteRequestSeq) {
        return;
      }
      if (!response.ok) {
        throw new Error("Quote request failed");
      }
      const data = await response.json();
      if (reqId !== quoteRequestSeq) {
        return;
      }
      renderQuote(data);
    } catch (err) {
      if ((err && err.name === "AbortError") || reqId !== quoteRequestSeq) {
        return;
      }
      const eligibilityCopy = getEl("eligibility-copy");
      if (eligibilityCopy) {
        eligibilityCopy.textContent = "Unable to refresh quote right now. Please retry.";
      }
    } finally {
      if (quoteAbortController === controller) {
        quoteAbortController = null;
      }
    }
  }

  function renderTelemetry(summary) {
    getEl("telemetry-order-count").textContent = String(summary.order_count || 0);
    getEl("telemetry-bundle-rate").textContent =
      Number(summary.bundle_attach_rate || 0).toFixed(1) + "%";
    getEl("telemetry-autopay-rate").textContent =
      Number(summary.autopay_attach_rate || 0).toFixed(1) + "%";
    getEl("telemetry-promo-rate").textContent =
      Number(summary.promo_attach_rate || 0).toFixed(1) + "%";

    const modeBadge = getEl("telemetry-mode-badge");
    if (modeBadge) {
      modeBadge.textContent = String(summary.mode || "live").toUpperCase();
    }

    const listEl = getEl("telemetry-events-list");
    if (!listEl) return;

    const events = Array.isArray(summary.recent_events) ? summary.recent_events : [];
    if (events.length === 0) {
      const emptyLi = document.createElement("li");
      emptyLi.className = "telemetry-empty";
      emptyLi.textContent = "No checkout conversions recorded yet.";
      listEl.replaceChildren(emptyLi);
      return;
    }

    const nodes = events.slice(0, 6).map((evt) => {
      const li = document.createElement("li");
      li.className = "telemetry-item";

      const topRow = document.createElement("div");
      topRow.className = "telemetry-item-top";

      const orderSpan = document.createElement("span");
      orderSpan.className = "mono-val";
      orderSpan.textContent =
        (evt.order_id || "ORDER") +
        " · " +
        (evt.plan_id || "") +
        (evt.play_id ? " · " + evt.play_id : "");

      const totalSpan = document.createElement("span");
      totalSpan.textContent = formatMoney(evt.monthly_total) + "/mo";

      topRow.appendChild(orderSpan);
      topRow.appendChild(totalSpan);

      const metaRow = document.createElement("div");
      metaRow.className = "telemetry-item-meta";
      const promoLabel = evt.promo_applied
        ? "Promo " + (evt.promo_code || "BUNDLE") + " (-" + formatMoney(evt.total_discount) + ")"
        : evt.autopay_enabled
          ? "Auto-Pay (-" + formatMoney(evt.total_discount) + ")"
          : "Standard";
      metaRow.textContent =
        (evt.bundle_mobile ? "Internet + 5G Mobile" : "Internet Only") +
        " · " +
        promoLabel +
        " · " +
        (evt.stage || "09_OPERATE");

      li.appendChild(topRow);
      li.appendChild(metaRow);
      return li;
    });

    listEl.replaceChildren(...nodes);
  }

  async function refreshTelemetry() {
    try {
      const response = await fetch("/api/telemetry");
      if (!response.ok) return;
      const summary = await response.json();
      renderTelemetry(summary);
    } catch (_err) {
      // Non-blocking background telemetry refresh
    }
  }

  async function refreshHealth() {
    try {
      const response = await fetch("/health");
      if (!response.ok) return;
      const health = await response.json();

      const versionBadge = getEl("buyflow-version-badge");
      if (versionBadge && health.version) {
        state.version = health.version;
        versionBadge.textContent = "Buyflow " + health.version;
      }

      renderVerifyHealthUi(Boolean(health.verify_fail_mode));
    } catch (_err) {
      // Non-blocking health badge refresh
    }
  }

  function showFormError(message) {
    const errEl = getEl("checkout-error");
    if (!errEl) return;
    if (message) {
      errEl.textContent = message;
      errEl.classList.remove("is-hidden");
    } else {
      errEl.textContent = "";
      errEl.classList.add("is-hidden");
    }
  }

  function showConfirmation(result) {
    const card = getEl("order-confirmation");
    if (!card) return;

    const quote = result.quote || {};
    getEl("confirmation-customer-name").textContent = result.customer_name || "Customer";
    getEl("confirmation-order-id").textContent = result.order_id || "--";

    const options = [];
    if (quote.bundle_mobile) options.push("Unlimited 5G Mobile");
    if (quote.autopay_enabled) options.push("Auto-Pay");
    const optionSummary =
      (quote.plan_name || quote.plan_id || "Fiber") +
      (options.length ? " + " + options.join(" + ") : "");
    getEl("confirmation-plan-summary").textContent = optionSummary;
    getEl("confirmation-monthly-total").textContent = formatMoney(quote.monthly_total) + "/mo";
    getEl("confirmation-savings").textContent =
      formatMoney(quote.total_discount) +
      "/mo" +
      (quote.promo_code ? " (" + quote.promo_code + ")" : "");

    const telemetryBadge = getEl("confirmation-telemetry-badge");
    if (telemetryBadge) {
      telemetryBadge.textContent =
        "Promotional rate & Paperless Auto-Pay enrollment confirmed";
    }
    const presenterTel = getEl("presenter-last-telemetry");
    if (presenterTel) {
      presenterTel.textContent =
        "Event recorded on " +
        (result.play_id || state.playId) +
        " · 09_OPERATE · ID: " +
        (result.telemetry_event_id || "recorded") +
        " (" +
        String(result.telemetry_mode || "live").toUpperCase() +
        ")";
      presenterTel.classList.remove("is-hidden");
    }

    card.classList.remove("is-hidden");
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function initAccessibleValidation() {
    const supportsUserInvalid =
      typeof CSS !== "undefined" &&
      typeof CSS.supports === "function" &&
      CSS.supports("selector(:user-invalid)");

    const dirtyState = new WeakMap();

    const syncAria = (input) => {
      if (!input || !input.matches || !input.matches("input")) return;
      if (supportsUserInvalid) {
        if (input.matches(":user-invalid")) {
          input.setAttribute("aria-invalid", "true");
        } else {
          input.removeAttribute("aria-invalid");
        }
      } else {
        const isValid = input.checkValidity();
        input.classList.toggle("user-invalid-fallback", !isValid);
        input.classList.toggle("user-valid-fallback", isValid);
        if (!isValid) {
          input.setAttribute("aria-invalid", "true");
        } else {
          input.removeAttribute("aria-invalid");
        }
      }
    };

    document.addEventListener(
      "blur",
      (event) => {
        const target = event.target;
        if (!target || !target.matches || !target.matches("input.text-input")) return;
        const st = dirtyState.get(target) || { interacted: false, blurred: false };
        st.blurred = true;
        dirtyState.set(target, st);
        syncAria(target);
      },
      true
    );

    document.addEventListener(
      "focus",
      (event) => {
        const target = event.target;
        if (!target || !target.matches || !target.matches("input.text-input")) return;
        syncAria(target);
      },
      true
    );

    document.addEventListener("input", (event) => {
      const target = event.target;
      if (!target || !target.matches || !target.matches("input.text-input")) return;
      const st = dirtyState.get(target) || { interacted: false, blurred: false };
      st.interacted = true;
      dirtyState.set(target, st);
      if (target.getAttribute("aria-invalid") === "true" || st.blurred) {
        syncAria(target);
      }
    });
  }

  async function handleCheckoutSubmit(event) {
    event.preventDefault();
    showFormError("");

    const nameInput = getEl("customer-name");
    const emailInput = getEl("customer-email");
    const submitBtn = getEl("submit-checkout-btn");

    const nameValid = nameInput.checkValidity() && nameInput.value.trim().length >= 2;
    const emailValid = emailInput.checkValidity();

    if (!nameValid || !emailValid) {
      if (!nameValid) {
        nameInput.setAttribute("aria-invalid", "true");
        nameInput.classList.add("user-invalid-fallback");
      }
      if (!emailValid) {
        emailInput.setAttribute("aria-invalid", "true");
        emailInput.classList.add("user-invalid-fallback");
      }
      showFormError("Please enter your full name and a valid email address.");
      if (!nameValid) {
        nameInput.focus();
      } else {
        emailInput.focus();
      }
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "Processing Order...";

    try {
      const checkoutBody = {
        customer_name: nameInput.value.trim(),
        customer_email: emailInput.value.trim(),
        plan_id: state.planId,
        bundle_mobile: state.bundleMobile,
        autopay_enabled: state.autopayEnabled,
        play_id: state.playId || "P1-BUYFLOW-001",
      };
      if (state.promoDiscountUsd !== null) {
        checkoutBody.promo_discount_usd = state.promoDiscountUsd;
      }
      if (state.promoTermMonths !== null) {
        checkoutBody.promo_term_months = state.promoTermMonths;
      }
      const response = await fetch("/api/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(checkoutBody),
      });

      const payload = await response.json();
      if (!response.ok) {
        const detail =
          typeof payload.detail === "string"
            ? payload.detail
            : "Checkout failed. Please review your details.";
        showFormError(detail);
        return;
      }

      showConfirmation(payload);
      await refreshTelemetry();
    } catch (_err) {
      showFormError("Network error while submitting checkout. Please try again.");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Complete SimpleTelecom Order";
    }
  }

  function bindEvents() {
    const planRadios = document.querySelectorAll("input[name='plan_id']");
    planRadios.forEach((radio) => {
      radio.addEventListener("change", (event) => {
        if (event.target.checked) {
          state.planId = event.target.value;
          refreshQuote();
        }
      });
    });

    const bundleToggle = getEl("bundle-mobile-toggle");
    if (bundleToggle) {
      bundleToggle.addEventListener("change", (event) => {
        state.bundleMobile = Boolean(event.target.checked);
        refreshQuote();
      });
    }

    const autopayToggle = getEl("autopay-toggle");
    if (autopayToggle) {
      autopayToggle.addEventListener("change", (event) => {
        state.autopayEnabled = Boolean(event.target.checked);
        refreshQuote();
      });
    }

    const checkoutForm = getEl("checkout-form");
    if (checkoutForm) {
      checkoutForm.addEventListener("submit", handleCheckoutSubmit);
    }

    const prefillCustomer = (fullName, emailAddr) => {
      const nameInput = getEl("customer-name");
      const emailInput = getEl("customer-email");
      if (nameInput) {
        nameInput.value = fullName;
        nameInput.removeAttribute("aria-invalid");
        nameInput.classList.remove("user-invalid-fallback");
      }
      if (emailInput) {
        emailInput.value = emailAddr;
        emailInput.removeAttribute("aria-invalid");
        emailInput.classList.remove("user-invalid-fallback");
      }
      showFormError("");
    };

    const prefillAlex = getEl("prefill-alex-btn");
    if (prefillAlex) {
      prefillAlex.addEventListener("click", () => {
        prefillCustomer("Alex Rivera", "alex.rivera@simpletelecom.com");
      });
    }
    const prefillPriya = getEl("prefill-priya-btn");
    if (prefillPriya) {
      prefillPriya.addEventListener("click", () => {
        prefillCustomer("Priya Nair", "priya.nair@simpletelecom.com");
      });
    }

    const toggleVerifyBtn = getEl("toggle-verify-fail-btn");
    if (toggleVerifyBtn) {
      toggleVerifyBtn.addEventListener("click", async () => {
        toggleVerifyBtn.disabled = true;
        try {
          const resp = await fetch("/api/verify/toggle-failure", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ enabled: !state.verifyFailMode }),
          });
          if (resp.ok) {
            const data = await resp.json();
            renderVerifyHealthUi(Boolean(data.verify_fail_mode));
          }
        } catch (_err) {
          // Non-blocking toggle error
        } finally {
          toggleVerifyBtn.disabled = false;
        }
      });
    }

    const newOrderBtn = getEl("new-order-btn");
    if (newOrderBtn) {
      newOrderBtn.addEventListener("click", () => {
        const confirmation = getEl("order-confirmation");
        if (confirmation) {
          confirmation.classList.add("is-hidden");
        }
        const form = getEl("checkout-form");
        if (form) {
          form.reset();
        }
        const nameInput = getEl("customer-name");
        const emailInput = getEl("customer-email");
        [nameInput, emailInput].forEach((input) => {
          if (!input) return;
          input.removeAttribute("aria-invalid");
          input.classList.remove("user-invalid-fallback", "user-valid-fallback");
        });
        showFormError("");
        refreshQuote();
      });
    }

    const presenterDrawer = getEl("buyflow-presenter-drawer");
    const presenterToggleBtn = getEl("toggle-buyflow-presenter-btn");
    const presenterCloseBtn = getEl("close-buyflow-presenter-btn");
    const setPresenterDrawerOpen = (open) => {
      if (!presenterDrawer) return;
      presenterDrawer.classList.toggle("is-hidden", !open);
      if (presenterToggleBtn) {
        presenterToggleBtn.setAttribute("aria-expanded", open ? "true" : "false");
      }
    };
    try {
      const pVal = new URLSearchParams(window.location.search || "").get("presenter");
      if (pVal === "1" || String(pVal || "").toLowerCase() === "true") {
        setPresenterDrawerOpen(true);
      }
    } catch (_err) {
      // ignore query parse errors
    }
    if (presenterToggleBtn) {
      presenterToggleBtn.addEventListener("click", () => {
        const willOpen = Boolean(presenterDrawer && presenterDrawer.classList.contains("is-hidden"));
        setPresenterDrawerOpen(willOpen);
      });
    }
    if (presenterCloseBtn) {
      presenterCloseBtn.addEventListener("click", () => {
        setPresenterDrawerOpen(false);
      });
    }
    document.addEventListener("keydown", (event) => {
      if (event.shiftKey && (event.key === "D" || event.key === "d")) {
        const tag = (event.target && event.target.tagName) ? event.target.tagName.toUpperCase() : "";
        if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (event.target && event.target.isContentEditable)) {
          return;
        }
        event.preventDefault();
        const willOpen = Boolean(presenterDrawer && presenterDrawer.classList.contains("is-hidden"));
        setPresenterDrawerOpen(willOpen);
      }
    });
  }

  async function loadReleaseContext() {
    try {
      const params = new URLSearchParams(window.location.search || "");
      const requestedPlay = (params.get("play_id") || "").trim();
      const url = requestedPlay
        ? "/api/release-context?play_id=" + encodeURIComponent(requestedPlay)
        : "/api/release-context";
      const resp = await fetch(url);
      if (!resp.ok) return;
      const ctx = await resp.json();
      if (ctx.play_id) {
        state.playId = ctx.play_id;
      }
      if (typeof ctx.promo_discount_usd === "number") {
        state.effectivePromoDiscountUsd = ctx.promo_discount_usd;
        state.promoDiscountUsd =
          ctx.promo_discount_usd !== 25 ? ctx.promo_discount_usd : null;
      }
      if (typeof ctx.promo_term_months === "number") {
        state.effectivePromoTermMonths = ctx.promo_term_months;
        state.promoTermMonths =
          ctx.promo_term_months !== 24 ? ctx.promo_term_months : null;
      }
      state.changeTicketId = ctx.change_ticket_id || "CHG-2026-4100";
      applyDynamicPromoCopy();
      const relBadge = getEl("governed-release-badge");
      if (relBadge) {
        const disc = Number(ctx.promo_discount_usd ?? 25).toFixed(0);
        const mos = Number(ctx.promo_term_months ?? 24);
        relBadge.textContent =
          "Governed Release: " +
          state.playId +
          " · " +
          state.changeTicketId +
          " · Promo -$" +
          disc +
          "/mo (" +
          mos +
          "m)";
      }
    } catch (_err) {
      // Non-blocking release context load
    }
  }

  document.addEventListener("DOMContentLoaded", async () => {
    initAccessibleValidation();
    bindEvents();
    refreshHealth();
    await loadReleaseContext();
    refreshQuote();
    refreshTelemetry();
  });
})();
