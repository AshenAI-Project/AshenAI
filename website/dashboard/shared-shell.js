/* Shared AshenAI site navigation for authenticated dashboard pages. */
(() => {
  "use strict";
  // Load the shared authentication gate on every dashboard page, including legacy pages.
  // Pages with a dedicated API client already present keep their existing load order.
  const ensureDashboardApi = () => {
    if (window.AshenAI || document.querySelector('script[src$="api.js"]')) return;
    const loadApi = () => {
      if (window.AshenAI) return;
      const script = document.createElement("script");
      script.src = "/dashboard/api.js";
      script.dataset.ashenaiApi = "";
      document.head.append(script);
    };
    if (window.ASHENAI_CONFIG) {
      loadApi();
      return;
    }
    const config = document.createElement("script");
    config.src = "/dashboard/config.js";
    config.onload = loadApi;
    config.onerror = () => {
      const main = document.querySelector(".main");
      if (main) {
        const notice = document.createElement("p");
        notice.className = "form-hint";
        notice.textContent = "Dashboard authentication could not be initialized. Reload the page to try again.";
        main.insertBefore(notice, main.firstChild);
      }
    };
    document.head.append(config);
  };
  ensureDashboardApi();

  if (document.querySelector("[data-ashenai-site-nav]")) return;

  const path = location.pathname;
  const dashboardRoot = "/dashboard/";
  const current = path.split("/").pop() || "index.html";
  const links = [
    ["Overview", "index.html"],
    ["My Servers", "my-servers.html"],
    ["My AI Providers", "providers.html"],
    ["Template Marketplace", "templates.html"],
    ["Template Studio", "template-studio.html"],
    ["Usage Insights", "insights.html"],
    ["Server Settings", "server-settings.html"]
  ];
  const ownerPage = current === "owner.html" || current === "template-review.html";
  if (ownerPage) links.push(["Owner Tools", "owner.html"], ["Template Review", "template-review.html"]);

  const nav = document.createElement("header");
  nav.className = "site-nav";
  nav.dataset.ashenaiSiteNav = "";
  nav.innerHTML = '<div class="site-nav-inner"><a class="site-brand" href="/" aria-label="AshenAI home"><img src="/brand/ashenai-icon-512.svg" width="30" height="30" alt=""><span>AshenAI</span></a><nav class="site-nav-links" aria-label="Main navigation"><a href="/">Home</a><a href="/commands.html">Commands</a><a href="/guides/">Guides</a><a href="/status.html">Status</a><a href="/dashboard/" aria-current="page">Dashboard</a></nav><a class="site-nav-cta" href="https://discord.com/oauth2/authorize?client_id=1579022649714155532&amp;permissions=8&amp;integration_type=0&amp;scope=applications.commands%20bot">Add to Discord</a></div>';
  document.body.insertBefore(nav, document.body.firstChild);

  const sidebar = document.querySelector(".sidebar");
  if (sidebar) {
    const logo = sidebar.querySelector(".sidebar-logo");
    if (logo) {
      logo.replaceChildren();
      const image = document.createElement("img");
      image.src = "/brand/ashenai-icon-512.svg";
      image.alt = "";
      image.width = 26;
      image.height = 26;
      const name = document.createElement("span");
      name.textContent = "AshenAI";
      logo.append(image, name);
      logo.setAttribute("aria-label", "AshenAI dashboard");
    }
    const oldNav = sidebar.querySelector("nav");
    if (oldNav) {
      const newNav = document.createElement("nav");
      newNav.setAttribute("aria-label", "Dashboard navigation");
      const section = document.createElement("div");
      section.className = "nav-section";
      const heading = document.createElement("div");
      heading.className = "nav-section-title";
      heading.textContent = ownerPage ? "Workspace · Owner" : "Workspace";
      section.append(heading);
      for (const [label, href] of links) {
        const a = document.createElement("a");
        a.className = "nav-item";
        a.href = dashboardRoot + href;
        a.textContent = label;
        if (current === href || (current === "" && href === "index.html")) {
          a.classList.add("active");
          a.setAttribute("aria-current", "page");
        }
        section.append(a);
      }
      newNav.append(section);
      oldNav.replaceWith(newNav);
    }
    const footer = sidebar.querySelector(".sidebar-footer");
    if (footer) footer.textContent = "Not affiliated with Discord or any AI provider.";
  }
})();
