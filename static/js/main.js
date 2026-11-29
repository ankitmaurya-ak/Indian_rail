/* ══════════════════════════════════════════════════════════════════════════
   RailEase – Main JavaScript (Splash Intro, Autocomplete, Toasts, AI, UPI)
   ══════════════════════════════════════════════════════════════════════════ */

document.addEventListener("DOMContentLoaded", function () {

  // ── Global Styled Toast Helper (replaces native alert()) ───────────────
  function showToast(message, type = "warning") {
    const container = document.getElementById("railease-toast-container");
    if (!container || typeof bootstrap === "undefined") return;
    const bgMap = {
      success: "text-bg-success",
      danger: "text-bg-danger",
      warning: "text-bg-warning",
      info: "text-bg-primary",
    };
    const toastEl = document.createElement("div");
    toastEl.className = `toast align-items-center ${bgMap[type] || "text-bg-dark"} border-0 shadow-lg`;
    toastEl.setAttribute("role", "alert");
    toastEl.innerHTML = `
      <div class="d-flex">
        <div class="toast-body fw-600">${message}</div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
      </div>`;
    container.appendChild(toastEl);
    const toast = new bootstrap.Toast(toastEl, { delay: 4000 });
    toast.show();
    toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
  }

  // ── Global Styled Confirm Modal (replaces native confirm()) ────────────
  const confirmModalEl = document.getElementById("raileaseConfirmModal");
  const confirmMsgEl = document.getElementById("railease-confirm-message");
  const confirmAcceptBtn = document.getElementById("railease-confirm-accept");
  let pendingFormToSubmit = null;

  if (confirmModalEl && confirmAcceptBtn && typeof bootstrap !== "undefined") {
    const bsConfirmModal = new bootstrap.Modal(confirmModalEl);
    document.addEventListener("click", function (e) {
      const trigger = e.target.closest(".confirm-submit-btn");
      if (trigger) {
        e.preventDefault();
        pendingFormToSubmit = trigger.closest("form");
        if (confirmMsgEl) {
          confirmMsgEl.textContent = trigger.dataset.confirmMsg || "Are you sure you want to continue?";
        }
        bsConfirmModal.show();
      }
    });
    confirmAcceptBtn.addEventListener("click", function () {
      if (pendingFormToSubmit) {
        bsConfirmModal.hide();
        pendingFormToSubmit.submit();
        pendingFormToSubmit = null;
      }
    });
  }

  // ── Cinematic Logo Splash Intro ────────────────────────────────────────
  const preloader = document.getElementById("railease-preloader");
  if (preloader) {
    const durationMs = parseInt(preloader.dataset.duration || "1750", 10);
    const dismissPreloader = () => {
      preloader.classList.add("preloader-hide");
      setTimeout(() => {
        if (preloader.parentNode) preloader.remove();
      }, 750);
    };
    const timer = setTimeout(dismissPreloader, durationMs);
    preloader.addEventListener("click", function () {
      clearTimeout(timer);
      dismissPreloader();
    });
    document.addEventListener("keydown", function escHandler(e) {
      if (e.key === "Escape") {
        clearTimeout(timer);
        dismissPreloader();
        document.removeEventListener("keydown", escHandler);
      }
    });
  }

  // ── Password Visibility Toggle ─────────────────────────────────────────
  document.querySelectorAll(".toggle-password-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const target = document.getElementById(this.dataset.target);
      if (!target) return;
      const isPwd = target.type === "password";
      target.type = isPwd ? "text" : "password";
      this.innerHTML = isPwd ? '<i class="bi bi-eye-slash"></i>' : '<i class="bi bi-eye"></i>';
    });
  });

  // ── Quick Date Selector Pills ──────────────────────────────────────────
  document.querySelectorAll(".date-quick-pill").forEach(function (pill) {
    pill.addEventListener("click", function () {
      const dateInput = document.getElementById("home-travel-date");
      if (dateInput && this.dataset.date) {
        dateInput.value = this.dataset.date;
        document.querySelectorAll(".date-quick-pill").forEach((p) => p.classList.remove("active"));
        this.classList.add("active");
      }
    });
  });

  // ── Coach Class Experience Tabs ────────────────────────────────────────
  document.querySelectorAll(".coach-tab-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const target = this.dataset.coachTarget;
      document.querySelectorAll(".coach-tab-btn").forEach((b) => b.classList.remove("active"));
      this.classList.add("active");
      document.querySelectorAll(".coach-detail-pane").forEach(function (pane) {
        pane.style.display = pane.id === target ? "flex" : "none";
      });
    });
  });

  // ── Train Search Filters & Route Toggle ────────────────────────────────
  document.querySelectorAll(".search-filter-pill").forEach(function (pill) {
    pill.addEventListener("click", function () {
      document.querySelectorAll(".search-filter-pill").forEach((p) => p.classList.remove("active"));
      this.classList.add("active");
      const filter = this.dataset.filter;
      document.querySelectorAll(".train-card").forEach(function (card) {
        const type = (card.dataset.trainType || "").toLowerCase();
        const hasAvail = card.dataset.hasAvail === "true";
        const hasAc = card.dataset.hasAc === "true";
        let show = true;
        if (filter === "premium") show = type === "rajdhani" || type === "shatabdi";
        else if (filter === "superfast") show = type === "superfast";
        else if (filter === "ac") show = hasAc;
        else if (filter === "avail") show = hasAvail;
        card.style.display = show ? "" : "none";
      });
    });
  });

  document.querySelectorAll(".toggle-route-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const panel = document.getElementById(this.dataset.target);
      if (panel) {
        const isHidden = panel.style.display === "none" || !panel.style.display;
        panel.style.display = isHidden ? "block" : "none";
        this.innerHTML = isHidden
          ? '<i class="bi bi-chevron-up me-1"></i>Hide Route'
          : '<i class="bi bi-signpost-split me-1"></i>View Route';
      }
    });
  });

  // ── Live Station Typeahead Autocomplete ────────────────────────────────
  const stationsDataEl = document.getElementById("stations-data");
  let stationsList = [];
  if (stationsDataEl) {
    const seedNodes = stationsDataEl.querySelectorAll("[data-code]");
    if (seedNodes.length) {
      stationsList = Array.from(seedNodes).map((el) => ({
        code: el.dataset.code || "",
        name: el.dataset.name || "",
        zone: el.dataset.zone || "",
      }));
    } else {
      try {
        stationsList = JSON.parse(stationsDataEl.textContent || "[]");
      } catch (e) {
        stationsList = [];
      }
    }
  }

  function findStationMatch(query) {
    const q = (query || "").trim().toLowerCase();
    if (!q) return stationsList;
    return stationsList
      .filter((s) =>
        s.name.toLowerCase().includes(q) ||
        s.code.toLowerCase().includes(q) ||
        `${s.name} (${s.code})`.toLowerCase().includes(q)
      )
      .sort((a, b) => {
        const aExact = a.code.toLowerCase().startsWith(q) || a.name.toLowerCase().startsWith(q) ? 0 : 1;
        const bExact = b.code.toLowerCase().startsWith(q) || b.name.toLowerCase().startsWith(q) ? 0 : 1;
        return aExact - bExact || a.name.localeCompare(b.name);
      });
  }

  document.querySelectorAll(".station-autocomplete").forEach(function (wrapper) {
    const hiddenInput = wrapper.querySelector('input[type="hidden"]');
    const textInput = wrapper.querySelector(".station-search-input");
    const dropdown = wrapper.querySelector(".station-dropdown");
    if (!hiddenInput || !textInput || !dropdown || !stationsList.length) return;

    let activeIndex = -1;
    let lastMatches = [];
    let debounceTimer = null;

    function selectStation(stn) {
      hiddenInput.value = stn.code;
      textInput.value = `${stn.name} (${stn.code})`;
      dropdown.classList.remove("show");
      activeIndex = -1;
    }

    function paintMatches(matches) {
      lastMatches = matches;
      activeIndex = -1;
      if (!matches.length) {
        dropdown.innerHTML = '<div class="station-empty">No matching station found</div>';
        dropdown.classList.add("show");
        return;
      }
      dropdown.innerHTML = matches
        .map(
          (s, idx) => `
          <div class="station-option" data-code="${s.code}" data-name="${s.name}" data-index="${idx}" role="option">
            <div>
              <div class="station-opt-name">${s.name}</div>
              <div class="station-opt-zone">${s.zone} Railway Zone${s.state ? " • " + s.state : ""}</div>
            </div>
            <span class="station-opt-code">${s.code}</span>
          </div>`
        )
        .join("");
      dropdown.classList.add("show");
    }

    function renderDropdown(query) {
      const q = (query || "").trim();
      if (q.length < 2) {
        paintMatches(findStationMatch(q));
        return;
      }
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(function () {
        fetch(`/api/stations?q=${encodeURIComponent(q)}`)
          .then((res) => (res.ok ? res.json() : Promise.reject()))
          .then((rows) => {
            if (Array.isArray(rows)) {
              paintMatches(rows);
            } else {
              paintMatches(findStationMatch(q));
            }
          })
          .catch(() => {
            paintMatches(findStationMatch(q));
          });
      }, 150);
    }

    textInput.addEventListener("focus", function () {
      renderDropdown(hiddenInput.value ? "" : this.value);
    });
    textInput.addEventListener("click", function () {
      if (!dropdown.classList.contains("show")) {
        renderDropdown(hiddenInput.value ? "" : this.value);
      }
    });
    textInput.addEventListener("input", function () {
      hiddenInput.value = "";
      renderDropdown(this.value);
    });
    dropdown.addEventListener("mousedown", function (e) {
      const opt = e.target.closest(".station-option");
      if (opt) {
        e.preventDefault();
        selectStation({ code: opt.dataset.code, name: opt.dataset.name });
      }
    });
    textInput.addEventListener("keydown", function (e) {
      const options = dropdown.querySelectorAll(".station-option");
      if (!options.length) return;
      if (e.key === "ArrowDown") {
        e.preventDefault();
        activeIndex = Math.min(activeIndex + 1, options.length - 1);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        activeIndex = Math.max(activeIndex - 1, 0);
      } else if (e.key === "Enter" && dropdown.classList.contains("show")) {
        const targetOpt = activeIndex >= 0 ? options[activeIndex] : options[0];
        if (targetOpt) {
          e.preventDefault();
          selectStation({ code: targetOpt.dataset.code, name: targetOpt.dataset.name });
        }
        return;
      } else if (e.key === "Escape") {
        dropdown.classList.remove("show");
        return;
      } else {
        return;
      }
      options.forEach((el, idx) => el.classList.toggle("active", idx === activeIndex));
      if (options[activeIndex]) options[activeIndex].scrollIntoView({ block: "nearest" });
    });
    textInput.addEventListener("blur", function () {
      setTimeout(() => {
        dropdown.classList.remove("show");
        if (!hiddenInput.value && textInput.value.trim()) {
          const matches = lastMatches.length ? lastMatches : findStationMatch(textInput.value);
          if (matches.length) selectStation(matches[0]);
        }
      }, 150);
    });
    const form = wrapper.closest("form");
    if (form) {
      form.addEventListener("submit", function () {
        if (!hiddenInput.value && textInput.value.trim()) {
          const matches = lastMatches.length ? lastMatches : findStationMatch(textInput.value);
          if (matches.length) {
            hiddenInput.value = matches[0].code;
            textInput.value = `${matches[0].name} (${matches[0].code})`;
          }
        }
      });
    }
  });

  // ── Popular Route Quick Chips ──────────────────────────────────────────
  document.querySelectorAll(".route-chip").forEach(function (chip) {
    chip.addEventListener("click", function () {
      const fromEl = document.getElementById("from_station");
      const toEl = document.getElementById("to_station");
      const fromText = document.getElementById("from_station_input");
      const toText = document.getElementById("to_station_input");
      const dateEl = document.querySelector('input[name="travel_date"]');

      if (fromEl && this.dataset.from) {
        fromEl.value = this.dataset.from;
        const stn = stationsList.find((s) => s.code === this.dataset.from);
        if (fromText) fromText.value = stn ? `${stn.name} (${stn.code})` : this.dataset.from;
      }
      if (toEl && this.dataset.to) {
        toEl.value = this.dataset.to;
        const stn = stationsList.find((s) => s.code === this.dataset.to);
        if (toText) toText.value = stn ? `${stn.name} (${stn.code})` : this.dataset.to;
      }
      if (dateEl && !dateEl.value) {
        dateEl.value = new Date(Date.now() + 86400000).toISOString().split("T")[0];
      }
    });
  });

  // ── Copy Promo Coupon Code ─────────────────────────────────────────────
  document.querySelectorAll(".copy-promo-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const code = this.dataset.code;
      if (navigator.clipboard) navigator.clipboard.writeText(code).catch(() => {});
      showToast(`Promo code <strong>${code}</strong> copied to clipboard!`, "success");
    });
  });

  // ── Math Captcha Refresh ───────────────────────────────────────────────
  const captchaQ = document.getElementById("captcha-question");
  const captchaA = document.getElementById("captcha-answer");
  const refreshCaptchaBtn = document.getElementById("refresh-captcha-btn");
  if (refreshCaptchaBtn && captchaQ) {
    refreshCaptchaBtn.addEventListener("click", function () {
      fetch("/refresh-captcha")
        .then((res) => res.json())
        .then((data) => {
          if (data.question) {
            captchaQ.textContent = data.question;
            if (captchaA) captchaA.value = "";
          }
        })
        .catch(() => {});
    });
  }

  // ── Add / Remove Passenger Rows + Live Fare Total Preview ──────────────
  const addPaxBtn = document.getElementById("add-passenger-btn");
  const paxContainer = document.getElementById("passenger-container");
  const bookingFormEl = document.getElementById("booking-pax-form");
  const liveFarePreview = document.getElementById("live-fare-preview");
  const liveBtnTotal = document.getElementById("live-btn-total");

  function getPaxCount() {
    return paxContainer ? paxContainer.querySelectorAll(".passenger-form-row").length : 0;
  }

  function updateLiveFareDisplay() {
    if (!bookingFormEl) return;
    const perPax = parseFloat(bookingFormEl.dataset.farePerPerson || "0");
    const count = getPaxCount();
    const total = (perPax * count).toFixed(2);
    if (liveFarePreview) liveFarePreview.textContent = `${count} Pax × ₹${perPax} = ₹${total}`;
    if (liveBtnTotal) liveBtnTotal.textContent = `₹${total}`;
  }

  if (addPaxBtn && paxContainer) {
    const maxAllowed = parseInt(paxContainer.dataset.maxPassengers || "6", 10);

    addPaxBtn.addEventListener("click", function () {
      const current = getPaxCount();
      if (current >= maxAllowed) {
        showToast(`Maximum ${maxAllowed} passenger(s) allowed for this booking.`, "warning");
        return;
      }
      const nextNum = current + 1;
      paxContainer.insertAdjacentHTML("beforeend", createPassengerRow(nextNum));
      updateLiveFareDisplay();
    });

    paxContainer.addEventListener("click", function (e) {
      if (e.target.classList.contains("remove-pax-btn") || e.target.closest(".remove-pax-btn")) {
        const row = e.target.closest(".passenger-form-row");
        if (row && getPaxCount() > 1) {
          row.remove();
          renumberPassengers();
          updateLiveFareDisplay();
        }
      }
    });
  }

  function createPassengerRow(num) {
    return `
    <div class="passenger-form-row fade-up">
      <div class="d-flex justify-content-between align-items-center mb-2">
        <span><span class="pax-num">${num}</span> <strong class="ms-1">Passenger ${num}</strong></span>
        <button type="button" class="btn btn-sm btn-danger-rail remove-pax-btn">✕ Remove</button>
      </div>
      <div class="row g-2">
        <div class="col-md-4">
          <input type="text" class="form-control" name="pax_name_${num}" placeholder="Full Name (as per ID)" aria-label="Passenger ${num} full name" required>
        </div>
        <div class="col-md-2">
          <input type="number" class="form-control" name="pax_age_${num}" placeholder="Age" aria-label="Passenger ${num} age" min="1" max="120" required>
        </div>
        <div class="col-md-2">
          <select class="form-select" name="pax_gender_${num}" aria-label="Passenger ${num} gender" required>
            <option value="">Gender</option>
            <option value="Male">Male</option>
            <option value="Female">Female</option>
            <option value="Other">Other</option>
          </select>
        </div>
        <div class="col-md-4">
          <select class="form-select" name="pax_berth_${num}" aria-label="Passenger ${num} berth preference">
            <option value="No Preference">No Preference (Auto / Senior LB)</option>
            <option value="Lower">Lower</option>
            <option value="Middle">Middle</option>
            <option value="Upper">Upper</option>
            <option value="Side Lower">Side Lower</option>
            <option value="Side Upper">Side Upper</option>
          </select>
        </div>
      </div>
    </div>`;
  }

  function renumberPassengers() {
    const rows = paxContainer.querySelectorAll(".passenger-form-row");
    rows.forEach((row, idx) => {
      const num = idx + 1;
      const numEl = row.querySelector(".pax-num");
      if (numEl) numEl.textContent = num;
      const strong = row.querySelector("strong");
      if (strong) strong.textContent = `Passenger ${num}`;
      row.querySelectorAll("input, select").forEach((inp) => {
        const name = inp.getAttribute("name");
        if (name) inp.setAttribute("name", name.replace(/_\d+$/, `_${num}`));
      });
    });
  }

  // ── Coupon Quick Chips ─────────────────────────────────────────────────
  document.querySelectorAll(".coupon-chip").forEach(function (chip) {
    chip.addEventListener("click", function () {
      const input = document.getElementById("coupon-code");
      if (input) input.value = this.dataset.code;
    });
  });

  // ── Auto-dismiss flash alerts ──────────────────────────────────────────
  document.querySelectorAll(".alert-rail").forEach(function (alert) {
    setTimeout(function () {
      alert.style.transition = "opacity 0.5s";
      alert.style.opacity = "0";
      setTimeout(() => alert.remove(), 500);
    }, 6000);
  });

  // ── Payment Mode Switcher & Verification ───────────────────────────────
  const modeQrRadio = document.getElementById("mode-qr");
  const modeVpaRadio = document.getElementById("mode-vpa");
  const qrSection = document.getElementById("qr-payment-section");
  const vpaSection = document.getElementById("vpa-payment-section");
  const paymentMethodInput = document.getElementById("payment-method-input");
  const vpaInput = document.getElementById("upi-vpa-input");
  const vpaHiddenInput = document.getElementById("upi-vpa-hidden");
  const payBtn = document.getElementById("confirm-payment-btn");

  if (modeQrRadio && modeVpaRadio) {
    modeQrRadio.addEventListener("change", function () {
      if (this.checked) {
        qrSection.style.display = "block";
        vpaSection.style.display = "none";
        if (paymentMethodInput) paymentMethodInput.value = "UPI QR";
      }
    });
    modeVpaRadio.addEventListener("change", function () {
      if (this.checked) {
        qrSection.style.display = "none";
        vpaSection.style.display = "block";
        if (paymentMethodInput) paymentMethodInput.value = "UPI VPA";
      }
    });
  }

  if (payBtn) {
    payBtn.addEventListener("click", function () {
      if (modeVpaRadio && modeVpaRadio.checked) {
        const vpaVal = vpaInput ? vpaInput.value.trim() : "";
        const vpaRegex = /^[a-zA-Z0-9.\-_]{2,}@[a-zA-Z]{2,}$/;
        if (!vpaRegex.test(vpaVal)) {
          showToast("Please enter a valid UPI ID / VPA (e.g. name@okicici or 9876543210@ybl).", "danger");
          if (vpaInput) vpaInput.focus();
          return;
        }
        if (vpaHiddenInput) vpaHiddenInput.value = vpaVal;
        if (paymentMethodInput) paymentMethodInput.value = `UPI VPA (${vpaVal})`;
      }

      payBtn.disabled = true;
      payBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Verifying UPI Payment & Locking Seats...';
      setTimeout(function () {
        document.getElementById("payment-form").submit();
      }, 900);
    });
  }

  // ── Swap Stations ──────────────────────────────────────────────────────
  const swapBtn = document.getElementById("swap-stations-btn");
  if (swapBtn) {
    swapBtn.addEventListener("click", function () {
      const from = document.getElementById("from_station");
      const to = document.getElementById("to_station");
      const fromText = document.getElementById("from_station_input");
      const toText = document.getElementById("to_station_input");
      if (from && to) {
        const tmp = from.value;
        from.value = to.value;
        to.value = tmp;
        if (fromText && toText) {
          const tmpTxt = fromText.value;
          fromText.value = toText.value;
          toText.value = tmpTxt;
        }
        swapBtn.classList.toggle("rotated");
      }
    });
  }

  // ── Admin Reservations Live Filter ─────────────────────────────────────
  const resSearch = document.getElementById("reservation-filter-input");
  if (resSearch) {
    resSearch.addEventListener("input", function () {
      const query = this.value.trim().toLowerCase();
      document.querySelectorAll(".reservation-row").forEach(function (row) {
        const text = row.textContent.toLowerCase();
        row.style.display = text.includes(query) ? "" : "none";
      });
    });
  }

  // ── Admin AI Draft Reply Button ────────────────────────────────────────
  document.querySelectorAll(".use-ai-reply-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const target = document.getElementById(this.dataset.target);
      if (target) {
        target.value = this.dataset.reply || "";
        showToast("AI draft reply inserted — review & click Update.", "info");
      }
    });
  });

  // ── 7-Minute Checkout Seat Hold Countdown ──────────────────────────────
  const holdCountdown = document.getElementById("seat-hold-countdown");
  if (holdCountdown) {
    let remaining = parseInt(holdCountdown.dataset.seconds || "420", 10);
    if (isNaN(remaining) || remaining < 0) remaining = 0;

    function formatHoldTime(sec) {
      const m = Math.floor(sec / 60);
      const s = sec % 60;
      return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    }

    function applyExpiredState() {
      holdCountdown.textContent = "EXPIRED";
      holdCountdown.classList.remove("text-navy");
      holdCountdown.classList.add("text-danger");
      const banner = document.getElementById("seat-hold-banner");
      if (banner) {
        banner.classList.remove("alert-warning");
        banner.classList.add("alert-danger");
      }
      if (payBtn) {
        payBtn.disabled = true;
        payBtn.innerHTML = '<i class="bi bi-x-circle me-1"></i>Seat Hold Expired — Search Again';
      }
      const couponBtn = document.getElementById("apply-coupon-btn");
      if (couponBtn) couponBtn.disabled = true;
    }

    if (remaining <= 0) {
      applyExpiredState();
    } else {
      holdCountdown.textContent = formatHoldTime(remaining);
      const holdTimer = setInterval(function () {
        remaining -= 1;
        if (remaining <= 0) {
          clearInterval(holdTimer);
          applyExpiredState();
          showToast("Your 7-minute seat hold expired. Please search again.", "danger");
          return;
        }
        holdCountdown.textContent = formatHoldTime(remaining);
        if (remaining <= 60) {
          holdCountdown.classList.remove("text-navy");
          holdCountdown.classList.add("text-danger");
        }
      }, 1000);
    }
  }

  // ── Apply Dynamic Data-Driven Widths Without Inline Style Attributes ───
  document.querySelectorAll(".js-dynamic-width[data-width]").forEach(function (el) {
    const pct = parseFloat(el.dataset.width || "0");
    if (!isNaN(pct)) {
      el.style.width = `${Math.max(0, Math.min(100, pct))}%`;
    }
  });

  // ── Saved Passenger Master List Quick-Fill ───────────────────────────────
  document.addEventListener("click", function (e) {
    const btn = e.target.closest(".saved-pax-fill-btn");
    if (!btn || !paxContainer) return;

    const rows = paxContainer.querySelectorAll(".passenger-form-row");
    const maxAllowed = parseInt(paxContainer.dataset.maxPassengers || "6", 10);

    // Find first empty row or add a new one
    let targetRow = null;
    for (const row of rows) {
      const nameInput = row.querySelector("input[name^='pax_name_']");
      if (nameInput && !nameInput.value.trim()) {
        targetRow = row;
        break;
      }
    }
    if (!targetRow) {
      if (rows.length >= maxAllowed) {
        showToast(`Maximum ${maxAllowed} passenger(s) allowed.`, "warning");
        return;
      }
      const nextNum = rows.length + 1;
      paxContainer.insertAdjacentHTML("beforeend", createPassengerRow(nextNum));
      targetRow = paxContainer.querySelector(".passenger-form-row:last-child");
      updateLiveFareDisplay();
    }

    // Fill in the data
    const nameInput = targetRow.querySelector("input[name^='pax_name_']");
    const ageInput = targetRow.querySelector("input[name^='pax_age_']");
    const genderSelect = targetRow.querySelector("select[name^='pax_gender_']");
    const berthSelect = targetRow.querySelector("select[name^='pax_berth_']");
    if (nameInput) nameInput.value = btn.dataset.name || "";
    if (ageInput) ageInput.value = btn.dataset.age || "";
    if (genderSelect) genderSelect.value = btn.dataset.gender || "";
    if (berthSelect) berthSelect.value = btn.dataset.berth || "No Preference";

    showToast(`Filled passenger: ${btn.dataset.name}`, "success");
  });

  // ── Floating Multi-Turn RailEase AI Concierge Chatbot ──────────────────
  const chatPanel = document.getElementById("rail-chat-panel");
  const chatToggle = document.getElementById("rail-chat-toggle");
  const chatClose = document.getElementById("rail-chat-close");
  const chatClear = document.getElementById("rail-chat-clear");
  const chatMessages = document.getElementById("rail-chat-messages");
  const chatChips = document.getElementById("rail-chat-chips");
  const chatForm = document.getElementById("rail-chat-form");
  const chatInput = document.getElementById("rail-chat-input");

  if (chatPanel && chatToggle && chatMessages && chatForm && chatInput) {
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";
    let chatLoaded = false;

    function escapeHtml(str) {
      return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function formatBotText(str) {
      return escapeHtml(str)
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\n+/g, "<br>");
    }

    function appendBubble(role, text, cards = [], links = []) {
      const bubble = document.createElement("div");
      bubble.className = `rail-chat-bubble ${role === "user" ? "rail-chat-bubble-user" : "rail-chat-bubble-bot"}`;
      const renderedText = role === "user" ? escapeHtml(text) : formatBotText(text);
      let html = `<div>${renderedText}</div>`;
      if (role !== "user" && Array.isArray(cards) && cards.length) {
        html += cards
          .map((c) => {
            if (c.kind === "pnr") {
              return `<div class="rail-chat-card"><strong>PNR ${escapeHtml(c.pnr)}</strong> — ${escapeHtml(c.train)}<div class="text-muted">${escapeHtml(c.route)} • ${escapeHtml(c.date)} • <strong>${escapeHtml(c.status)}</strong></div><div>${escapeHtml(c.detail)}</div></div>`;
            }
            if (c.kind === "connecting") {
              return `<div class="rail-chat-card"><strong>Via ${escapeHtml(c.hub)}</strong><div>${escapeHtml(c.train1)} → ${escapeHtml(c.train2)} (${escapeHtml(c.dep)}–${escapeHtml(c.arr)})</div></div>`;
            }
            return `<div class="rail-chat-card"><strong class="mono text-navy">${escapeHtml(c.number)}</strong> ${escapeHtml(c.name)} <span class="text-muted">(${escapeHtml(c.dep)}→${escapeHtml(c.arr)})</span><div><span class="badge bg-secondary">${escapeHtml(c.class_type)}</span> <strong class="text-orange">₹${escapeHtml(c.fare)}</strong> <span class="text-success">${escapeHtml(c.availability)}</span></div></div>`;
          })
          .join("");
      }
      if (role !== "user" && Array.isArray(links) && links.length) {
        html += `<div class="mt-2 d-flex flex-wrap gap-1">${links
          .map((lk) => `<a href="${escapeHtml(lk.url)}" class="btn btn-sm btn-orange py-0 px-2">${escapeHtml(lk.label)} →</a>`)
          .join("")}</div>`;
      }
      bubble.innerHTML = html;
      chatMessages.appendChild(bubble);
      chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    function updateChips(suggestions) {
      if (!chatChips || !Array.isArray(suggestions) || !suggestions.length) return;
      chatChips.innerHTML = suggestions
        .map((s) => `<button type="button" class="rail-chat-chip" data-msg="${escapeHtml(s)}">${escapeHtml(s)}</button>`)
        .join("");
    }

    function loadChatHistory() {
      if (chatLoaded) return;
      chatLoaded = true;
      fetch("/api/chat")
        .then((res) => res.json())
        .then((data) => {
          chatMessages.innerHTML = "";
          const hist = Array.isArray(data.history) ? data.history : [];
          if (!hist.length) {
            appendBubble(
              "bot",
              "Namaste! I'm RailEase AI Concierge. Ask me for trains, 10-digit PNRs, Tatkal/Senior quotas, cancellation charges, or promo coupons."
            );
          } else {
            hist.forEach((turn) => appendBubble(turn.role, turn.text, turn.cards || [], turn.links || []));
          }
          if (data.suggestions) updateChips(data.suggestions);
        })
        .catch(() => {
          appendBubble("bot", "Namaste! Ask me about train routes, PNRs, quotas, or refund rules.");
        });
    }

    function openChatPanel() {
      chatPanel.classList.remove("initial-hidden");
      chatToggle.classList.add("initial-hidden");
      try { sessionStorage.setItem("railease_chat_open", "1"); } catch (e) {}
      loadChatHistory();
      chatInput.focus();
    }

    function closeChatPanel() {
      chatPanel.classList.add("initial-hidden");
      chatToggle.classList.remove("initial-hidden");
      try { sessionStorage.setItem("railease_chat_open", "0"); } catch (e) {}
    }

    function sendChatMessage(msgText) {
      const msg = (msgText || "").trim();
      if (!msg) return;
      appendBubble("user", msg);
      chatInput.value = "";
      const typingEl = document.createElement("div");
      typingEl.className = "rail-chat-bubble rail-chat-bubble-bot text-muted";
      typingEl.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Thinking...';
      chatMessages.appendChild(typingEl);
      chatMessages.scrollTop = chatMessages.scrollHeight;

      fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
        body: JSON.stringify({ message: msg }),
      })
        .then((res) => res.json())
        .then((data) => {
          typingEl.remove();
          if (data.error) {
            appendBubble("bot", data.error);
            return;
          }
          appendBubble("bot", data.reply || "How else can I assist with your journey?", data.cards || [], data.links || []);
          updateChips(data.suggestions);
        })
        .catch(() => {
          typingEl.remove();
          appendBubble("bot", "Unable to reach RailEase AI Concierge right now. Please try again.");
        });
    }

    chatToggle.addEventListener("click", openChatPanel);
    document.querySelectorAll(".js-open-rail-chat").forEach(function (btn) {
      btn.addEventListener("click", openChatPanel);
    });
    if (chatClose) chatClose.addEventListener("click", closeChatPanel);
    if (chatClear) {
      chatClear.addEventListener("click", function () {
        fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
          body: JSON.stringify({ reset: true }),
        })
          .then((res) => res.json())
          .then((data) => {
            chatMessages.innerHTML = "";
            appendBubble("bot", data.reply || "Conversation cleared. Ask me anything about trains, PNRs, quotas, or refunds!");
            updateChips(data.suggestions);
          })
          .catch(() => {});
      });
    }
    if (chatChips) {
      chatChips.addEventListener("click", function (e) {
        const chip = e.target.closest(".rail-chat-chip");
        if (chip && chip.dataset.msg) sendChatMessage(chip.dataset.msg);
      });
    }
    chatForm.addEventListener("submit", function (e) {
      e.preventDefault();
      sendChatMessage(chatInput.value);
    });

    try {
      if (sessionStorage.getItem("railease_chat_open") === "1") openChatPanel();
    } catch (e) {}
  }

});
