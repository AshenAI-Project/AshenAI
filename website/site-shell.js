/* Shared navigation and footer for all public AshenAI pages. */
(() => {
  "use strict";
  const invite = "https://discord.gg/q98Cx96pA";
  const addBot = "https://discord.com/oauth2/authorize?client_id=1579022649714155532&permissions=310043077648&integration_type=0&scope=applications.commands%20bot";
  const path = location.pathname.endsWith("/") ? location.pathname.slice(0, -1) : location.pathname;
  const routes = [
    ["Home", "/", path === "" || path === "/"],
    ["Commands", "/commands.html", path === "/commands" || path === "/commands.html"],
    ["Guides", "/guides/", path === "/guides" || path.indexOf("/guides/") === 0],
    ["Status", "/status.html", path === "/status" || path === "/status.html"],
    ["Dashboard", "/dashboard/", path === "/dashboard" || path.indexOf("/dashboard/") === 0]
  ];
  // Preserve the homepage's in-page discovery links when its original header is replaced.
  const homeRoutes = [
    ["How it works", "#how", false],
    ["Features", "#features", false],
    ["Privacy", "#privacy", false],
    ["FAQ", "#faq", false],
    ["Commands", "/commands.html", false],
    ["Guides", "/guides/", false],
    ["Status", "/status.html", false],
    ["Dashboard", "/dashboard/", false]
  ];
  const visibleRoutes = path === "" || path === "/" ? homeRoutes : routes;
  const oldHeader = document.querySelector("body > header, body > nav");
  const header = document.createElement("header");
  header.className = "site-shell-header";
  header.innerHTML = '<div class="site-shell-inner"><a class="site-shell-brand" href="/" aria-label="AshenAI home"><img src="/brand/ashenai-icon-512.svg" width="32" height="32" alt=""><span>AshenAI</span></a><button class="site-shell-toggle" type="button" aria-expanded="false" aria-controls="site-shell-nav" aria-label="Open navigation">☰</button><nav class="site-shell-nav" id="site-shell-nav" aria-label="Main navigation"></nav><a class="site-shell-cta" href="' + addBot + '">Add to Discord</a></div>';
  const nav = header.querySelector("nav");
  visibleRoutes.forEach(([label, href, active]) => {
    const link = document.createElement("a");
    link.href = href;
    link.textContent = label;
    if (active) link.setAttribute("aria-current", "page");
    nav.append(link);
  });
  if (oldHeader) oldHeader.replaceWith(header);
  else document.body.insertBefore(header, document.body.firstChild);
  const toggle = header.querySelector("button");
  const closeMenu = restoreFocus => {
    nav.classList.remove("is-open");
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-label", "Open navigation");
    toggle.textContent = "☰";
    if (restoreFocus) toggle.focus();
  };
  toggle.addEventListener("click", () => {
    const open = toggle.getAttribute("aria-expanded") !== "true";
    toggle.setAttribute("aria-expanded", String(open));
    toggle.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
    toggle.textContent = open ? "×" : "☰";
    nav.classList.toggle("is-open", open);
  });
  nav.addEventListener("click", event => {
    if (event.target.closest("a")) closeMenu(false);
  });
  header.addEventListener("keydown", event => {
    if (event.key === "Escape" && nav.classList.contains("is-open")) {
      event.preventDefault();
      closeMenu(true);
    }
  });
  document.addEventListener("click", event => {
    if (!header.contains(event.target) && nav.classList.contains("is-open")) closeMenu(false);
  });
  const oldFooter = document.querySelector("body > footer");
  const footer = document.createElement("footer");
  footer.className = "site-shell-footer";
  footer.innerHTML = '<div class="site-shell-footer-inner"><p>© ' + new Date().getFullYear() + ' AshenAI. Not affiliated with Discord or any AI provider.</p><nav class="site-shell-footer-links" aria-label="Footer navigation"><a href="/commands.html">Commands</a><a href="/guides/">Guides</a><a href="/privacy.html">Privacy</a><a href="/terms.html">Terms</a><a href="/status.html">Status</a><a href="' + invite + '" target="_blank" rel="noopener noreferrer">Support</a><a href="https://github.com/AshenAI-Project/AshenAI" target="_blank" rel="noopener noreferrer">GitHub</a></nav></div>';
  if (oldFooter) oldFooter.replaceWith(footer);
  else document.body.append(footer);
  const skip = document.createElement("a");
  skip.className = "site-shell-skip";
  skip.href = "#main";
  skip.textContent = "Skip to content";
  document.body.insertBefore(skip, document.body.firstChild);
  const main = document.querySelector("main, #main, .container, .wrap");
  if (main && !main.id) main.id = "main";
})();
