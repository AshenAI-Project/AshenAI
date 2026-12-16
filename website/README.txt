AshenAI website
===============

Plain HTML and CSS. No framework, no build step, no external requests —
every page opens straight from disk.

Pages
-----
index.html      Landing page.
commands.html   Full command reference.
status.html     Honest service status. States the pre-release truth; shows no
                uptime or incident numbers that do not exist.
privacy.html    What is stored, where it goes, how to export or delete it.
terms.html      Plain-language terms.

dashboard/      Nine mockup screens sharing css/dashboard.css:
                index, keys, model, insights, characters, personality,
                privacy, servers, owner.
                Every figure on these pages is SAMPLE DATA — the dashboard is
                a design, not a built product.

images/         29 PNG mockups (dashboard screens, Discord previews, brand
                boards, diagrams, social cards). Sample data throughout.

Before publishing
-----------------
The invite and support links are already filled in:

  bot invite    https://discord.com/oauth2/authorize?client_id=1579022649714155532&permissions=8&integration_type=0&scope=applications.commands%20bot
                (scope bot + applications.commands; permissions=8 Administrator)

  support       https://discord.gg/q98Cx96pA

If either changes, edit the href attributes in index.html — there is no build
step, so nothing substitutes values in for you.

1. Check every claim against what the bot really does.
2. The footer line "Not affiliated with Discord or any AI provider." must stay.

Running locally
---------------
  python3 -m http.server 8000

The same files are mirrored in the bot repository under website/.

v2 source additions (from /sdcard/Download/ashenai v2)
------------------------------------------------------
  index.html               The v2 landing page from the Visual Guide
                           revision 1 pack (animated intro + 7-scene tour,
                           47.5 KB). It replaced the original landing page;
                           the three invite buttons point at the real bot
                           invite and the footer links to Commands, Privacy,
                           Terms, Status, the support server, and GitHub.
  landing-v2-source.html   The earlier 45.8 KB reference variant of the v2
                           landing page, kept for comparison; index.html
                           above is the live page.
  brand/                   The 8 official brand assets: hexagon/ember SVG,
                           32px favicon, 512px icons (dark/light/transparent),
                           ember mascot and 1200x630 social preview.
                           Palette: #121212 / #1E1E22 / #E9ECEF / #E8590C.

Starter + share additions (Launch Plan D4/H1/G1)
------------------------------------------------
  privacy.html, terms.html The starter paragraphs from Launch Plan Part H1:
                           starter allowance, limits, what we store for it,
                           fair use. Required before a public launch (D7).
  all pages                og:image / twitter:card meta pointing at
                           brand/ashenai-social-preview-1200x630.png. The
                           paths are relative: switch them to absolute
                           https:// URLs once the site has a domain.
  commands.html            /starter and /mode cards (Setup & Account) and the
                           ash <action> card (Chat).

Archive review — December 16, 2026
----------------------------------

The ZIP files in this folder are source/reference packs, not deployment inputs.

- `ashenai-assets.zip` is the complete original AshenAI artwork export (icons,
  provider badges, Discord emoji, PNG sizes, mappings, previews and generator
  scripts). The live website currently uses the curated `ashen-icons.css` and
  `ashen-sprite.svg`; do not copy every generated PNG into the live site
  without a concrete use, because that would duplicate a large asset set.
- `ashenai-website.zip` is an earlier visual-guide pack. Its bundled landing
  page has placeholder `#invite` links. The maintained pages in this folder
  are authoritative; do not replace `index.html` with the archive version.
- The old `ashenai.zip` bot snapshot is superseded by the repository root
  application and is not a supported deployment source.

The maintained application is the Python bot at the repository root, with
its Cloudflare Worker and website in their current top-level locations.
