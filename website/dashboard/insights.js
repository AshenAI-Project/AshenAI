/* Private dashboard usage analytics. Read-only; never calls an AI provider. */
(() => {
  "use strict";
  const status = document.getElementById("insights-status");
  const summary = document.getElementById("month-summary");
  const chart = document.getElementById("daily-chart");
  const empty = document.getElementById("daily-empty");
  const rows = document.getElementById("daily-rows");
  const number = value => Number(value || 0).toLocaleString();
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
      return;
    }
    try {
      const payload = await window.AshenAI.api("/api/v1/dashboard/provider-usage");
      const month = payload.periods?.currentMonth || {};
      const requests = Number(month.requests || 0);
      const successes = Number(month.successes || 0);
      const rate = requests > 0 ? (successes / requests * 100).toFixed(1) + "%" : "—";
      summary.replaceChildren(
        metric("Requests", requests, "Current calendar month, UTC"),
        metric("Success rate", rate, number(month.successes) + " succeeded · " + number(month.failures) + " failed", false),
        metric("Input tokens", month.inputTokens, "Provider-reported only"),
        metric("Output tokens", month.outputTokens, "Provider-reported only")
      );
      const days = Array.isArray(payload.daily) ? payload.daily : [];
      const max = Math.max(1, ...days.map(day => Number(day.requests || 0)));
      chart.replaceChildren();
      rows.replaceChildren();
      empty.hidden = days.some(day => Number(day.requests || 0) > 0);
      for (const day of [...days].reverse()) {
        const count = Number(day.requests || 0);
        const line = document.createElement("div");
        line.className = "insight-day";
        const date = document.createElement("span");
        date.textContent = day.date;
        const track = document.createElement("div");
        track.className = "insight-track";
        track.setAttribute("role", "img");
        track.setAttribute("aria-label", day.date + ": " + count + " requests");
        const bar = document.createElement("div");
        bar.className = "insight-bar";
        bar.style.width = (count / max * 100) + "%";
        track.append(bar);
        const total = document.createElement("span");
        total.textContent = number(count);
        line.append(date, track, total);
        chart.append(line);
        const tr = document.createElement("tr");
        cell(tr, day.date);
        cell(tr, number(day.requests));
        cell(tr, number(day.successes));
        cell(tr, number(day.failures));
        cell(tr, number(Number(day.inputTokens || 0) + Number(day.outputTokens || 0)));
        rows.append(tr);
      }
      if (!days.length) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 5;
        td.textContent = "No daily usage records yet.";
        tr.append(td);
        rows.append(tr);
      }
      status.textContent = "Updated from stored dashboard analytics · " + (payload.timezone || "UTC") + " · " + number(days.length) + " days available.";
    } catch (error) {
      status.textContent = error?.status === 401
        ? "Sign in with Discord to view your private usage analytics."
        : "Usage analytics could not be loaded. Please reload and try again.";
    }
  }
  load();
})();
