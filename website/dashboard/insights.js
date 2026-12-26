/* Private dashboard usage analytics. Read-only; never calls an AI provider. */
(() => {
  "use strict";
  const status = document.getElementById("insights-status");
  const summary = document.getElementById("month-summary");
  const chart = document.getElementById("daily-chart");
  const dailySummary = document.getElementById("daily-summary");
  const empty = document.getElementById("daily-empty");
  const rows = document.getElementById("daily-rows");
  const count = value => {
    const parsed = Number(value);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
  };
  const number = value => count(value).toLocaleString();
  const metric = (label, value, note, formatNumber = true) => {
    const card = document.createElement("div");
    card.className = "insight-stat";
    const strong = document.createElement("strong");
    strong.textContent = formatNumber ? number(value) : String(value);
    const title = document.createElement("span");
    title.textContent = label;
    const detail = document.createElement("p");
    detail.className = "form-hint";
    detail.textContent = note;
    card.append(strong, title, detail);
    return card;
  };
  const cell = (row, value) => {
    const td = document.createElement("td");
    td.textContent = String(value);
    row.append(td);
  };
  async function load() {
    if (!window.AshenAI || typeof window.AshenAI.api !== "function") {
      status.textContent = "Dashboard API is not ready. Reload this page to try again.";
      dailySummary.textContent = "Daily totals are unavailable until the dashboard API is ready.";
      return;
    }
    try {
      const payload = await window.AshenAI.api("/api/v1/dashboard/provider-usage");
      const month = payload.periods?.currentMonth || {};
      const requests = count(month.requests);
      const successes = count(month.successes);
      const failures = count(month.failures);
      const rate = requests > 0 ? (successes / requests * 100).toFixed(1) + "%" : "—";
      summary.replaceChildren(
        metric("Requests", requests, "Current calendar month, UTC"),
        metric("Success rate", rate, number(successes) + " succeeded · " + number(failures) + " failed", false),
        metric("Provider-reported usage", month.reportedUsageRequests, "Provider returned input and output token counts"),
        metric("Estimated usage", month.estimatedUsageRequests, "Text-based estimate where provider usage was missing"),
        metric("Input tokens", month.inputTokens, "Provider-reported + estimated text usage"),
        metric("Output tokens", month.outputTokens, "Provider-reported + estimated text usage")
      );
      const days = Array.isArray(payload.daily) ? payload.daily : [];
      const normalizedDays = days.map(day => ({
        date: String(day.date || "Unknown date"),
        requests: count(day.requests),
        successes: count(day.successes),
        failures: count(day.failures),
        reportedUsageRequests: count(day.reportedUsageRequests),
        estimatedUsageRequests: count(day.estimatedUsageRequests),
        tokens: count(day.inputTokens) + count(day.outputTokens)
      }));
      const totalRequests = normalizedDays.reduce((total, day) => total + day.requests, 0);
      const totalSuccesses = normalizedDays.reduce((total, day) => total + day.successes, 0);
      const totalFailures = normalizedDays.reduce((total, day) => total + day.failures, 0);
      const peakDay = normalizedDays.reduce((peak, day) => day.requests > (peak?.requests ?? 0) ? day : peak, null);
      if (totalRequests > 0) {
        dailySummary.textContent = number(totalRequests) + " requests across " + number(days.length) +
          " available days · " + number(totalSuccesses) + " succeeded · " + number(totalFailures) +
          " failed · " + number(normalizedDays.reduce((total, day) => total + day.reportedUsageRequests, 0)) +
          " provider-reported usage requests · " +
          number(normalizedDays.reduce((total, day) => total + day.estimatedUsageRequests, 0)) +
          " estimated usage requests · busiest day: " + peakDay.date + " (" + number(peakDay.requests) + ").";
      } else if (days.length) {
        dailySummary.textContent = "No dashboard AI requests were recorded across " + number(days.length) + " available days.";
      } else {
        dailySummary.textContent = "No daily usage records are available for this period yet.";
      }
      const max = Math.max(1, ...normalizedDays.map(day => day.requests));
      chart.replaceChildren();
      rows.replaceChildren();
      empty.hidden = totalRequests > 0;
      for (const day of [...normalizedDays].reverse()) {
        const line = document.createElement("div");
        line.className = "insight-day";
        const date = document.createElement("span");
        date.textContent = day.date;
        const track = document.createElement("div");
        track.className = "insight-track";
        track.setAttribute("role", "img");
        track.setAttribute("aria-label", day.date + ": " + number(day.requests) + " requests");
        const bar = document.createElement("div");
        bar.className = "insight-bar";
        bar.style.width = (day.requests / max * 100) + "%";
        track.append(bar);
        const total = document.createElement("span");
        total.textContent = number(day.requests);
        line.append(date, track, total);
        chart.append(line);
        const tr = document.createElement("tr");
        cell(tr, day.date);
        cell(tr, number(day.requests));
        cell(tr, number(day.successes));
        cell(tr, number(day.failures));
        cell(tr, number(day.reportedUsageRequests));
        cell(tr, number(day.estimatedUsageRequests));
        cell(tr, number(day.tokens));
        rows.append(tr);
      }
      if (!days.length) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 7;
        td.textContent = "No daily usage records yet.";
        tr.append(td);
        rows.append(tr);
      }
      status.textContent = "Updated from stored dashboard analytics · " + (payload.timezone || "UTC") +
        " · " + number(days.length) + " days available.";
    } catch (error) {
      const signedOut = error?.status === 401;
      status.textContent = signedOut
        ? "Sign in with Discord to view your private usage analytics."
        : "Usage analytics could not be loaded. Please reload and try again.";
      dailySummary.textContent = signedOut
        ? "Sign in to view your daily usage summary."
        : "Daily totals are temporarily unavailable.";
    }
  }
  load();
})();
