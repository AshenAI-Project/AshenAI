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
    ["Server Settings", "server-settings.html"],
    ["Privacy center", "privacy.html"]
  ];
  const ownerPage = current === "owner.html" || current === "template-review.html";
  if (ownerPage) links.push(["Owner Tools", "owner.html"], ["Template Review", "template-review.html"]);

  const nav = document.createElement("header");
  nav.className = "site-nav";
  nav.dataset.ashenaiSiteNav = "";
  nav.innerHTML = '<div class="site-nav-inner"><a class="site-brand" href="/" aria-label="AshenAI home"><img src="/brand/ashenai-icon-512.svg" width="30" height="30" alt=""><span>AshenAI</span></a><button class="site-nav-toggle" type="button" aria-expanded="false" aria-controls="site-nav-links" aria-label="Open website navigation">☰ <span>Menu</span></button><nav class="site-nav-links" id="site-nav-links" aria-label="Main navigation"><a href="/">Home</a><a href="/commands.html">Commands</a><a href="/guides/">Guides</a><a href="/status.html">Status</a><a href="/dashboard/" aria-current="page">Dashboard</a></nav><a class="site-nav-cta" href="https://discord.com/oauth2/authorize?client_id=1579022649714155532&amp;permissions=310043077648&amp;integration_type=0&amp;scope=applications.commands%20bot">Add to Discord</a></div>';
  const menuButton = nav.querySelector(".site-nav-toggle");
  const siteLinks = nav.querySelector(".site-nav-links");
  const closeSiteMenu = restoreFocus => {
    siteLinks.classList.remove("is-open");
    menuButton.setAttribute("aria-expanded", "false");
    menuButton.setAttribute("aria-label", "Open website navigation");
    menuButton.querySelector("span").textContent = "Menu";
    menuButton.firstChild.textContent = "☰ ";
    if (restoreFocus) menuButton.focus();
  };
  menuButton.addEventListener("click", () => {
    const open = menuButton.getAttribute("aria-expanded") !== "true";
    menuButton.setAttribute("aria-expanded", String(open));
    menuButton.setAttribute("aria-label", open ? "Close website navigation" : "Open website navigation");
    menuButton.querySelector("span").textContent = open ? "Close" : "Menu";
    menuButton.firstChild.textContent = open ? "× " : "☰ ";
    siteLinks.classList.toggle("is-open", open);
  });
  siteLinks.addEventListener("click", event => {
    if (event.target.closest("a")) closeSiteMenu(false);
  });
  nav.addEventListener("keydown", event => {
    if (event.key === "Escape" && siteLinks.classList.contains("is-open")) {
      event.preventDefault();
      closeSiteMenu(true);
    }
  });
  document.addEventListener("click", event => {
    if (!nav.contains(event.target) && siteLinks.classList.contains("is-open")) closeSiteMenu(false);
  });
  nav.classList.add("has-mobile-menu");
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
