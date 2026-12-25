# AshenAI website design system

**Reference:** https://ashenai.freesrv.com/  
**Captured:** 18 December 2026; refreshed during website UX work  
**Scope:** Homepage, public shell, dashboard shell, provider setup, Template Studio, marketplace, insights and server settings.  
**Evidence:** Firecrawl branding extraction, current raw HTML/CSS and page metadata. The screenshot endpoint returned a signed URL but could not be downloaded into the visual-inspection runtime; pixel-level layout claims are therefore intentionally omitted.

## Brand identity

- Brand: AshenAI
- Logo/favicon: https://ashenai.freesrv.com/brand/ashenai-icon-512.svg
- Social preview: https://ashenai.freesrv.com/brand/ashenai-social-preview-1200x630.png
- Primary accent: #E8590C
- Secondary accent: #C2410C
- Brand voice: modern, practical, medium energy
- Primary typeface: Inter, with system UI fallbacks
- Icon style: custom mask-based SVG icons from website/ashen-icons.css; provider logos are handled separately.

## Color tokens

| Token | Dark theme | Light theme | Role |
|---|---|---|---|
| Background | #121212 | #FFF9F4 | Page canvas |
| Card/panel | #1E1E22 | #FFFFFF | Cards, panels and navigation |
| Primary text | #E9ECEF | #212529 | Main content |
| Muted text | #ADB5BD | #495057 | Secondary copy |
| Border | #2B2D31 | #E9ECEF | Dividers and outlines |
| Soft surface | #26262B | #FFF1E6 | Inputs and selected states |
| Accent | #E8590C | #E8590C | Primary action and brand highlight |
| Accent dark | #C2410C | #C2410C | Secondary accent |
| Success | #51CF66 | #237A36 | Positive state |
| Warning | #FFD43B | #8A5A00 | Warning state |
| Error | #FF6B6B | #C92A2A | Error state |
| Info | #74C0FC | #1864AB | Informational state |

The homepage and dashboard define matching color roles, so future changes should update both theme token sets together.

## Typography

- Body: Inter, system-ui, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif.
- Monospace: ui-monospace, SF Mono, Consolas, Menlo, monospace.
- Public body baseline: 16px / 1.5; dashboard baseline: 15px / 1.5.
- Homepage hero heading: clamp(34px, 6vw, 56px), with tight tracking.
- Section headings: clamp(26px, 4vw, 36px).
- Dashboard page headings use semantic h1/h2/h3 elements but inherit layout-specific sizes.

## Layout and spacing

- Public content width: 1080px on the homepage; shared public shell width: 1120px.
- Public page horizontal gutter: 20px.
- Dashboard sidebar: 240px; dashboard content max-width: 1200px.
- Dashboard main content padding: 30px desktop and 20px 16px on mobile.
- Base spacing rhythm: 8px / 10px / 12px / 16px / 20px / 24px / 30px / 40px / 56px.
- Public navigation is sticky with a translucent blurred background.
- Public shell collapses navigation at 820px; homepage grids collapse at 760px; dashboard navigation adapts at 768px.

## Component patterns

- Cards: panel background, 1px border, 12px radius, 18–24px padding.
- Primary buttons: orange fill, dark text, 44px minimum height, 8–10px radius.
- Secondary buttons: transparent/soft fill with visible border.
- Focus: 3px orange outline with 2–3px offset.
- Status badges: semantic success/warning/error/info colors.
- Dashboard navigation: fixed desktop sidebar, sticky horizontal navigation on mobile.
- Discord preview: charcoal surface, Discord blue command text, AshenAI orange bot accents.
- Public footer: muted text, top divider, flexible link group.
- Empty/error/loading states should use concise copy, not raw API errors.

## Accessibility and responsive rules

- Keep semantic headings and navigation landmarks.
- Keep the skip link, visible keyboard focus and 44px primary touch targets.
- Preserve color contrast in both themes; do not use color alone to convey state.
- Respect prefers-reduced-motion for scroll, animation and transitions.
- Test the mobile navigation and dashboard horizontal nav at narrow widths; a desktop screenshot does not establish mobile correctness.

## Implementation guidance

1. Treat the existing CSS variables as the canonical palette. Avoid introducing a second orange, gray or radius scale without a design review.
2. Keep public navigation/footer in website/site-shell.css and dashboard components in website/dashboard/css/dashboard.css.
3. Avoid copying large shared style blocks into every HTML page. Migrate duplicated rules to shared styles only after verifying page-specific overrides and regression screenshots.
4. Keep public and dashboard typography/color tokens synchronized.
5. Keep icons as accessible decorative elements with labels supplied by the surrounding control. Provider marks must use verified brand assets; unknown providers should use the neutral fallback.
6. Use a shared empty/loading/error pattern for API-backed dashboard pages, especially signed-out and quota-limited states.

## Website UX refresh — 18 December 2026

- Dashboard pages now have a dedicated, collapsible global-site navigation menu on narrow screens. The separate workspace navigation remains horizontally scrollable so users can reach dashboard sections without squeezing the global links into the same row.
- The dashboard menu exposes its expanded state, closes after navigation, closes on Escape, restores focus to its trigger on Escape, and closes when the user clicks outside it.
- The public mobile menu now also closes on Escape and outside click, and returns focus to its trigger when dismissed with Escape.
- The homepage feature tour now has an explicit pause/resume control, arrow/Home/End keyboard navigation, selected-tab focus management and hidden-state announcements for inactive panels. It continues to respect reduced-motion preferences.
- The homepage-specific How it works, Features, Privacy and FAQ links are preserved in the shared header instead of being lost when the original homepage header is replaced.
- Public command, provider-guide, status and legal pages now expose matching canonical, Open Graph and Twitter title/description metadata, with absolute social-image URLs. Provider guides also declare their canonical and Open Graph URL; the OpenRouter guide's malformed description tag is corrected.
- The command reference now has a live, accessible search field that filters command cards, hides empty categories and announces result counts. Literal `\\n` text artifacts were removed from the command page and provider-guide navigation.
- Mobile dashboard navigation uses horizontal scroll snapping and explicit keyboard focus styling.
- The new changes preserve the existing orange/dark/light palette and do not introduce a new UI framework or external runtime dependency.

## Dashboard workflow polish — 18 December 2026

- Template Studio starter layouts expose their selected state through `aria-pressed` and a named group, and the live summary announces changes to assistive technology.
- Template Studio includes a live, text-only Discord server preview for channel/category and role structure. Preview nodes are built with DOM APIs and `textContent`, not interpolated HTML, so user-entered names are rendered as text.
- Template Studio save, review and validation actions remain reachable in a compact sticky action rail on mobile, with safe-area padding for devices with gesture navigation.
- Marketplace search, category and visibility/favorites filters now have explicit accessible names instead of relying on placeholders.
- The public production host is `https://ashenai.freesrv.com/`; `ashenai.com` is not the AshenAI production domain and must not be used for future audits or canonical URLs.

## Recommended polish backlog

- [ ] Capture and visually inspect full-page desktop and mobile screenshots for homepage, providers, insights, templates and server settings.
- [ ] Add screenshot regression baselines for the public shell and dashboard shell.
- [ ] Add a prefers-reduced-motion rule to public pages that still use smooth scrolling or intro transitions.
- [x] Audit keyboard dismissal and focus restoration in the public and dashboard mobile navigation.
- [ ] Audit keyboard order and focus restoration in dashboard modals and complex editors.
- [ ] Consolidate repeated public CSS after per-page regression coverage exists.
- [x] Add image dimensions/alt text and lazy loading checks for non-critical imagery.
- [ ] Keep dashboard routes noindex and ensure robots.txt lets crawlers read those noindex directives.

## Provider discovery usability — 18 December 2026

- Provider/model search has an explicit accessible name and a live result summary that distinguishes matching models from the capped number of cards rendered per provider.
- A single Clear search and filters action resets all catalog filters and returns keyboard focus to the search field.
- Empty search states explain how to recover, and the clear action remains usable on narrow mobile screens.


## Usage insights accessibility and summary — 18 December 2026

- The daily trend includes a live text summary with the total request count, successes, failures and busiest day, so the key takeaway is available without interpreting the bar visualization.
- Daily analytics normalize non-finite or negative numeric values to zero before calculating percentages, chart widths or totals, avoiding misleading NaN/Infinity output if stored data is malformed.
- The existing daily table remains the detailed, screen-reader-friendly data alternative to the compact visual trend; chart bars keep date-and-count accessible labels.


## Dashboard overview accessibility — 18 December 2026

- Daily request and token quota indicators expose progressbar semantics, a bounded percentage and a human-readable used-versus-limit value to assistive technology.
- The saved-provider status table is a labelled, keyboard-focusable horizontal scroll region on narrow screens, with explicitly scoped column headers.


## Static image accessibility contracts — 19 December 2026

- Every static HTML image must declare an `alt` attribute (empty only for decorative images) and intrinsic width/height to reduce layout shift.
- Non-decorative content images must opt into lazy loading; decorative brand marks remain eager so the shared navigation does not flash while scrolling.
- A repository-wide HTML regression test enforces these requirements across public pages and dashboard routes.


## Accessibility and responsive acceptance

- Honor `prefers-reduced-motion`; smooth scrolling and decorative motion must not be forced on users who request reduced motion.
- Every form control must have a visible label or accessible name. Dashboard inputs retain a visible `:focus-visible` outline; do not remove keyboard focus styling.
- Maintain WCAG AA contrast for text in both light and dark themes. Brand-filled buttons may retain the brand orange fill, but body/label text uses the theme-specific contrast-safe accent token.
- Validate narrow mobile layouts without horizontal overflow, especially hero grids and fixed-width phone mockups.
- Use one logical main landmark per page and do not skip heading levels.
