/* AshenAI dashboard API client. No credentials or API keys are stored in browser storage. */
(() => {
  "use strict";

  const config = window.ASHENAI_CONFIG || {};
  const apiBase = String(config.apiBase || "").replace(/\/+$/, "");
  const main = document.querySelector(".main");
  if (!main) return;

  // Preserve an explicit OpenRouter connection intent across the Discord OAuth
  // round-trip. The marker contains no credentials and is only set by the user
  // when they start the OpenRouter connection flow.
  const connectIntentKey = "ashenai:connect-openrouter";
  if (
    sessionStorage.getItem(connectIntentKey) === "1" &&
    (location.pathname === "/dashboard/" || location.pathname === "/dashboard/index.html")
  ) {
    window.location.replace("/dashboard/providers.html?connect=openrouter");
    return;
  }

  let csrfToken = "";
  const panel = document.createElement("section");
  panel.className = "card";
  panel.id = "ashenai-account-panel";
  panel.setAttribute("aria-live", "polite");
  panel.style.marginBottom = "18px";
  const heading = document.createElement("h2");
  heading.className = "card-title";
  heading.textContent = "Discord account";
  const status = document.createElement("p");
  status.style.color = "var(--muted)";
  status.style.margin = "8px 0";
  const actions = document.createElement("div");
  actions.style.display = "flex";
  actions.style.gap = "10px";
  actions.style.flexWrap = "wrap";
  panel.append(heading, status, actions);
  main.insertBefore(panel, main.firstChild);

  const lockPreviewControls = () => {
    main.querySelectorAll("button, input, select, textarea").forEach((control) => {
      if (panel.contains(control)) return;
      control.disabled = true;
      control.setAttribute("aria-disabled", "true");
    });
  };

  const button = (label, onClick) => {
    const el = document.createElement("button");
    el.type = "button";
    el.className = "btn btn-secondary";
    el.textContent = label;
    el.addEventListener("click", onClick);
    return el;
  };

  const api = async (path, options = {}) => {
    if (!apiBase) throw new Error("API endpoint is not configured");
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 12000);
    try {
      const response = await fetch(apiBase + path, {
        ...options,
        credentials: "include",
        cache: "no-store",
        signal: controller.signal,
        headers: {
          ...(options.headers || {}),
          ...(options.body ? { "Content-Type": "application/json" } : {})
        }
      });
      if (!response.ok) {
        const message = await response.text();
        const error = new Error(message || "Dashboard API request failed");
        error.status = response.status;
        throw error;
      }
      return response.status === 204 ? null : await response.json();
    } catch (error) {
      if (error && error.name === "AbortError") {
        const timeoutError = new Error("Dashboard API request timed out");
        timeoutError.code = "DASHBOARD_TIMEOUT";
        throw timeoutError;
      }
      throw error;
    } finally {
      window.clearTimeout(timeout);
    }
  };

  window.AshenAI = Object.freeze({ api, getApiBase: () => apiBase });

  if (!apiBase) {
    status.textContent = "Live account connection is not configured yet. This page is showing preview content; sign-in and changes are disabled.";
    lockPreviewControls();
    return;
  }

  status.textContent = "Checking Discord session…";
  api("/api/v1/me").then(async (identity) => {
    csrfToken = identity.csrfToken || "";
    // Only pages backed by authenticated write endpoints may expose interactive controls.
    // Legacy model/personality/insights/admin mockups remain read-only until their APIs exist.
    const writablePages = new Set([
      "/dashboard/providers.html",
      "/dashboard/server-settings.html",
      "/dashboard/templates.html",
      "/dashboard/template-studio.html"
    ]);
    if (!writablePages.has(location.pathname)) lockPreviewControls();
    const user = identity.user || {};
    heading.textContent = "Connected Discord account";
    status.textContent = user.globalName || user.username || user.id || "Discord account connected";
    if (user.avatarUrl) {
      const avatar = document.createElement("img");
      avatar.src = user.avatarUrl;
      avatar.alt = "";
      avatar.width = 36;
      avatar.height = 36;
      avatar.style.borderRadius = "50%";
      avatar.style.verticalAlign = "middle";
      actions.append(avatar);
    }
    actions.append(button("Sign out", async () => {
      try {
        await api("/api/v1/logout", {
          method: "POST",
          headers: { "X-CSRF-Token": csrfToken }
        });
        window.location.reload();
      } catch (error) {
        status.textContent = "Could not sign out. Please try again.";
      }
    }));

    if (
      location.pathname.endsWith("/dashboard/model.html") ||
      location.pathname.endsWith("/dashboard/personality.html")
    ) {
      try {
        const payload = await api("/api/v1/dashboard/settings");
        const settings = payload.settings || {};
        if (location.pathname.endsWith("/dashboard/model.html")) {
          const providerBadge = document.querySelector(".provider-badge span:last-child");
          if (providerBadge) {
            providerBadge.textContent = settings.provider && settings.model
              ? settings.provider + "/" + settings.model
              : "No model configured";
          }
          const radios = document.querySelectorAll('input[name="model"]');
          radios.forEach((radio) => {
            const labelText = radio.closest("label")?.textContent || "";
            if (settings.model && labelText.includes(settings.model)) radio.checked = true;
            else if (settings.model) radio.checked = false;
          });
          const sample = document.querySelector(".header-right .badge-warn");
          if (sample) sample.textContent = "Live settings";
        } else {
          const preset = String(settings.personality || "friendly").toLowerCase();
          document.querySelectorAll('input[name="preset"]').forEach((radio) => {
            const labelText = radio.closest("label")?.textContent || "";
            radio.checked = labelText.toLowerCase().includes(preset);
          });
          const prompt = document.querySelector("textarea");
          if (prompt && settings.customPrompt) prompt.value = settings.customPrompt;
          const sample = document.querySelector(".header-right .badge-warn");
          if (sample) sample.textContent = "Live settings";
        }
      } catch (error) {
        status.textContent += " Saved settings could not be loaded.";
      }
    }

    if (location.pathname.endsWith("/dashboard/keys.html")) {
      try {
        const payload = await api("/api/v1/dashboard/keys");
        const tbody = document.querySelector(".table tbody");
        if (tbody) {
          tbody.replaceChildren();
          const keys = Array.isArray(payload.keys) ? payload.keys : [];
          if (!keys.length) {
            const row = document.createElement("tr");
            const cell = document.createElement("td");
            cell.colSpan = 5;
            cell.textContent = "No saved provider keys";
            row.append(cell);
            tbody.append(row);
          } else {
            for (const key of keys) {
              const row = document.createElement("tr");
              const values = [
                key.provider,
                key.createdAt ? new Date(key.createdAt * 1000).toLocaleDateString() : "—",
                key.lastUsed ? new Date(key.lastUsed * 1000).toLocaleString() : "Never",
                key.status === "error" ? "Needs attention" : "Saved",
                "—"
              ];
              for (const value of values) {
                const cell = document.createElement("td");
                cell.textContent = String(value);
                row.append(cell);
              }
              tbody.append(row);
            }
          }
        }
        const sample = document.querySelector(".header-right .badge-warn");
        if (sample) sample.textContent = "Live key metadata";
        status.textContent += " Key values remain hidden; management actions are not enabled yet.";
      } catch (error) {
        status.textContent += " Live key metadata is unavailable.";
      }
    }

    if (location.pathname.endsWith("/dashboard/") || location.pathname.endsWith("/dashboard/index.html")) {
      try {
        const overview = await api("/api/v1/dashboard/overview");
        const usage = overview.usage || {};
        const configuration = overview.configuration || {};
        const account = overview.account || {};
        const providerName = configuration.provider && configuration.model
          ? String(configuration.provider) + "/" + String(configuration.model)
          : "No model configured";
        const providerBadge = document.querySelector("#active-provider");
        if (providerBadge) providerBadge.textContent = providerName;
        const setupTitle = document.querySelector("#setup-title");
        if (setupTitle) setupTitle.textContent = configuration.provider && configuration.model
          ? "Your AI provider is configured"
          : "Add an AI provider to get started";
        const setupDetail = document.querySelector(".content > .card .card-header + div > div:last-child > div:last-child");
        if (setupDetail) setupDetail.textContent = configuration.provider && configuration.model
          ? "Provider: " + String(configuration.provider) + " • Model: " + String(configuration.model)
          : "No default provider or model is configured yet.";
        const dataStatus = document.querySelector("#data-status");
        if (dataStatus) {
          dataStatus.textContent = "Live account data";
          dataStatus.className = "badge badge-ok";
        }
        const cards = document.querySelectorAll(".stats-grid .stat-card");
        if (cards[0]) {
          const value = cards[0].querySelector(".stat-value");
          const sub = cards[0].querySelector(".stat-sub");
          if (value) value.textContent = Number(usage.todayRequests || 0).toLocaleString();
          if (sub) sub.textContent = "of " + Number(usage.dailyRequestLimit || 0).toLocaleString() + " daily limit";
          const fill = cards[0].querySelector(".progress-fill");
          if (fill) {
            const percentage = Math.min(100, Number(usage.dailyRequestLimit) > 0 ? Number(usage.todayRequests || 0) / Number(usage.dailyRequestLimit) * 100 : 0);
            fill.style.width = percentage + "%";
            fill.parentElement?.setAttribute("aria-valuenow", String(Math.round(percentage)));
            fill.parentElement?.setAttribute("aria-valuetext", Number(usage.todayRequests || 0).toLocaleString() + " of " + Number(usage.dailyRequestLimit || 0).toLocaleString() + " Discord bot daily requests used");
          }
        }
        if (cards[1]) {
          const value = cards[1].querySelector(".stat-value");
          const sub = cards[1].querySelector(".stat-sub");
          if (value) value.textContent = Number(usage.todayTokens || 0).toLocaleString();
          if (sub) sub.textContent = "of " + Number(usage.dailyTokenLimit || 0).toLocaleString() + " daily limit";
          const fill = cards[1].querySelector(".progress-fill");
          if (fill) {
            const percentage = Math.min(100, Number(usage.dailyTokenLimit) > 0 ? Number(usage.todayTokens || 0) / Number(usage.dailyTokenLimit) * 100 : 0);
            fill.style.width = percentage + "%";
            fill.parentElement?.setAttribute("aria-valuenow", String(Math.round(percentage)));
            fill.parentElement?.setAttribute("aria-valuetext", Number(usage.todayTokens || 0).toLocaleString() + " of " + Number(usage.dailyTokenLimit || 0).toLocaleString() + " Discord bot daily tokens used");
          }
        }
        if (cards[2]) {
          const value = cards[2].querySelector(".stat-value");
          const sub = cards[2].querySelector(".stat-sub");
          if (value) value.textContent = usage.sevenDaySuccessRate == null ? "—" : Number(usage.sevenDaySuccessRate).toFixed(1) + "%";
          if (sub) sub.textContent = Number(usage.sevenDayRequests || 0).toLocaleString() + " requests in 7 days";
        }
        if (cards[3]) {
          const value = cards[3].querySelector(".stat-value");
          const sub = cards[3].querySelector(".stat-sub");
          if (value) value.textContent = Number(usage.sevenDayRequests || 0).toLocaleString();
          if (sub) sub.textContent = "Discord bot requests in the last 7 days";
        }
        const tbody = document.querySelector(".table tbody");
        if (tbody) {
          tbody.replaceChildren();
          const keys = Array.isArray(overview.keys) ? overview.keys : [];
          if (!keys.length) {
            const row = document.createElement("tr");
            const cell = document.createElement("td");
            cell.colSpan = 4;
            cell.textContent = "No saved provider keys";
            row.append(cell);
            tbody.append(row);
          } else {
            for (const key of keys) {
              const row = document.createElement("tr");
              const values = [
                key.provider,
                key.createdAt ? new Date(key.createdAt * 1000).toLocaleDateString() : "—",
                key.lastUsed ? new Date(key.lastUsed * 1000).toLocaleString() : "Never",
                key.status === "error" ? "Needs attention" : "Saved"
              ];
              for (const value of values) {
                const cell = document.createElement("td");
                cell.textContent = String(value);
                row.append(cell);
              }
              tbody.append(row);
            }
          }
        }
        // Live account/configuration state is rendered above; do not label partial sample data as live.
      } catch (error) {
        status.textContent += " Account connected, but live usage data is unavailable.";
      }
    }
  }).catch((error) => {
    lockPreviewControls();
    const signedOut = error.status === 401;
    const timedOut = error.code === "DASHBOARD_TIMEOUT";
    status.textContent = signedOut
      ? "Sign in with Discord to load live account data. This preview is read-only."
      : timedOut
        ? "The dashboard API did not respond within 12 seconds. Live data is unavailable and this preview is read-only."
        : "The dashboard API could not be reached. Live data is unavailable and this preview is read-only.";
    const dataStatus = document.querySelector("#data-status");
    if (dataStatus) {
      dataStatus.textContent = signedOut ? "Sign-in required" : timedOut ? "API timeout" : "API unavailable";
      dataStatus.className = signedOut || timedOut ? "badge badge-warn" : "badge badge-error";
    }
    const provider = document.querySelector("#active-provider");
    if (provider) provider.textContent = signedOut ? "Sign in to view your provider" : timedOut ? "Provider status timed out" : "Provider status unavailable";
    const setup = document.querySelector("#setup-title");
    if (setup) setup.textContent = signedOut
      ? "Connect your Discord account"
      : timedOut
        ? "Dashboard is taking too long to respond"
        : "Dashboard connection unavailable";
    const setupDetail = document.querySelector(".content > .card .card-header + div > div:last-child > div:last-child");
    if (setupDetail) setupDetail.textContent = signedOut
      ? "Sign in with Discord to view your saved provider and model."
      : timedOut
        ? "The dashboard API did not respond within 12 seconds. Please reload and try again."
        : "The API could not be reached. Please reload and try again.";
    document.querySelectorAll(".stats-grid .stat-card").forEach((card) => {
      const value = card.querySelector(".stat-value");
      const sub = card.querySelector(".stat-sub");
      if (value) value.textContent = "—";
      if (sub) sub.textContent = signedOut ? "Available after Discord sign-in" : timedOut ? "Connection timed out" : "Temporarily unavailable";
      const fill = card.querySelector(".progress-fill");
      if (fill) fill.style.width = "0%";
    });
    const tbody = document.querySelector(".table tbody");
    if (tbody) {
      tbody.replaceChildren();
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 4;
      cell.textContent = signedOut ? "Sign in to view your saved provider connections." : "Provider information is temporarily unavailable.";
      row.append(cell);
      tbody.append(row);
    }
    if (signedOut) {
      const login = document.createElement("a");
      login.className = "btn";
      login.href = apiBase + "/auth/discord";
      login.textContent = "Continue with Discord";
      actions.append(login);
    }
  });
})();
