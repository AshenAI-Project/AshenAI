(() => {
  "use strict";

  const root = document.getElementById("servers");
  const message = document.getElementById("message");
  const badge = document.getElementById("state");

  const trustedIconUrl = value => {
    if (typeof value !== "string" || !value.trim()) return "";
    try {
      const url = new URL(value);
      if (url.protocol !== "https:") return "";
      if (!["cdn.discordapp.com", "media.discordapp.net"].includes(url.hostname)) return "";
      return url.href;
    } catch {
      return "";
    }
  };

  const memberLabel = value => {
    if (value === null || value === undefined || value === "") return "Member count unavailable";
    const count = Number(value);
    return Number.isSafeInteger(count) && count >= 0
      ? count.toLocaleString() + " members"
      : "Member count unavailable";
  };

  const renderServer = server => {
    const card = document.createElement("article");
    card.className = "server-card";
    card.setAttribute("role", "listitem");

    const icon = document.createElement("div");
    icon.className = "server-icon";
    const imageUrl = trustedIconUrl(server.iconUrl);
    if (imageUrl) {
      const image = document.createElement("img");
      image.src = imageUrl;
      image.alt = "";
      image.width = 52;
      image.height = 52;
      image.loading = "lazy";
      image.decoding = "async";
      icon.append(image);
    } else {
      icon.textContent = String(server.name || "?").trim().slice(0, 1).toUpperCase() || "?";
    }

    const details = document.createElement("div");
    const title = document.createElement("h2");
    title.textContent = String(server.name || "Unnamed Discord server");
    const members = document.createElement("p");
    members.textContent = memberLabel(server.memberCount);
    const permission = document.createElement("span");
    permission.className = "server-state";
    permission.textContent = "Manage Server permission verified";
    details.append(title, members, permission);

    if (typeof server.id === "string" && server.id.trim()) {
      const actions = document.createElement("div");
      actions.className = "server-card-actions";
      const configure = document.createElement("a");
      configure.className = "btn btn-secondary btn-sm";
      configure.href = "server-settings.html?guild=" + encodeURIComponent(server.id);
      configure.textContent = "Configure";
      actions.append(configure);
      details.append(actions);
    }

    card.append(icon, details);
    return card;
  };

  async function load() {
    try {
      if (!window.AshenAI?.api) throw new Error("api-unavailable");
      const result = await window.AshenAI.api("/api/v1/servers");
      const servers = Array.isArray(result?.servers) ? result.servers : [];
      badge.textContent = "Live Discord permissions";
      badge.className = "badge badge-ok";
      message.textContent = servers.length
        ? servers.length + " manageable server" + (servers.length === 1 ? "" : "s") + " with AshenAI installed."
        : "No manageable servers with AshenAI installed were found.";
      root.replaceChildren(...servers.map(renderServer));
    } catch (error) {
      badge.textContent = "Unavailable";
      badge.className = "badge badge-warn";
      if (error?.status === 401) {
        message.textContent = "Your Discord session has expired. Sign in again to load your servers.";
      } else if (error?.status === 403) {
        message.textContent = "Discord server-list access is unavailable. Reconnect Discord and grant the requested server access.";
      } else {
        message.textContent = "Could not load your servers right now. Please reload and try again.";
      }
      root.replaceChildren();
    }
  }

  load();
})();
