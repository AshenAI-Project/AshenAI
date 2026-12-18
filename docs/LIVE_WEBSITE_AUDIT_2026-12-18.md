# Live website audit — 18 December 2026

## Scope and method

A read-only Firecrawl scrape was performed against the published AshenAI site on 18 December 2026. Pages inspected:

- `https://ashenai.freesrv.com/`
- `https://ashenai.freesrv.com/commands.html`
- `https://ashenai.freesrv.com/status.html`
- `https://ashenai.freesrv.com/guides/`
- `https://ashenai.freesrv.com/privacy.html`
- `https://ashenai.freesrv.com/dashboard/insights.html`

The sampled public pages returned HTTP 200. The homepage, commands, status, guides and privacy pages exposed page titles, descriptions and canonical URLs in the retrieved HTML. Their heading structures were readable and the shared public navigation linked to Home, Commands, Guides, Status and Dashboard. This is a sampled audit, not a crawl of every URL or a guarantee of search-engine indexing.

## Confirmed finding

### Published dashboard Insights page is stale

The published `/dashboard/insights.html` returned HTTP 200 but rendered the retired placeholder message that usage history was not available. Its sidebar also did not include Usage Insights.

The repository has since been updated with:

- A real authenticated, read-only usage analytics view.
- Monthly totals, a daily request chart and daily table.
- Explicit dashboard-only scope and provider-reported token semantics.
- A shared sidebar link to Usage Insights.
- Updated privacy disclosure and repository documentation.

**Status:** fixed in GitHub source; not yet published. A deployment is a separate action and was not performed during this audit.

## Positive observations

- Public homepage title: `AshenAI: your AI, your key, any model`.
- Homepage description and canonical URL were present.
- Commands page had a descriptive title/description/canonical and grouped command headings.
- Guides index had a descriptive title/description/canonical and linked provider-specific guides.
- Status page clearly stated that historical uptime percentages are not published without continuous monitoring history.
- Privacy page described data categories, provider processing, user controls and costs.

## Limits of this audit

- HTTP 200 and scraped HTML do not prove dashboard API functionality or successful Discord OAuth.
- No Lighthouse or Chrome DevTools performance trace was available in this audit; Core Web Vitals, network waterfalls, caching and real-device performance remain unmeasured.
- The scrape did not test authenticated dashboard actions, provider inference, Discord command execution, or live service health beyond what the status page itself displayed.
- Search ranking, traffic, indexing and backlink measurements were not collected.

## Follow-up verification after deployment

1. Confirm `/dashboard/insights.html` shows the new analytics page, not the placeholder.
2. Confirm Usage Insights appears in the dashboard sidebar.
3. Sign in with Discord and verify the endpoint returns only the signed-in account's aggregates.
4. Verify signed-out users see the authentication gate and no sample metrics.
5. Confirm the privacy page contains the Dashboard usage analytics section.
6. Re-run the website asset/link checker and GitHub Actions tests.

## Repository SEO follow-up

After the live scrape, the repository gained `website/sitemap.xml` for public pages and `website/robots.txt` to exclude authenticated dashboard routes from crawler discovery. The static website checker now validates sitemap XML, canonical host/path targets, duplicate URLs and the robots sitemap/dashboard directives. These files are source changes only; their presence on the published host has not been rechecked and requires a separate deployment.


## Follow-up verification — 2026-12-18

The placeholder finding above reflects the earlier point-in-time scrape. A later read-only verification returned HTTP 200 for the homepage, status page, dashboard Insights page, and dashboard Providers page. The Insights page now renders the analytics interface and the Providers page renders its provider-management view. This verifies public page delivery only; authenticated dashboard journeys and the exact Wispbyte deployed commit still require separate acceptance checks.


## Full public-site recheck — 18 December 2026

A later Firecrawl sample returned HTTP 200 for the homepage, command reference, privacy notice, terms, status page, dashboard overview, Usage Insights, Template Marketplace and Template Studio.

Additional observations:

- The signed-out dashboard overview, Insights, Marketplace and Studio clearly request Discord sign-in.
- The Providers page's signed-out discovery view displayed a backend "Login required" response as a temporary discovery outage. Source changes now load public discovery metadata separately and show a clear sign-in requirement for personalized selectable models, favorites and recent models. This source fix is not live until an approved Wispbyte release.
- The status page's live checks cover the bot, in-process gateway, website and dashboard readiness. They do not probe image generation or Great Sage TTS. Source copy now makes that monitoring boundary explicit.
- The privacy notice and command reference are being aligned with dashboard session records, marketplace deletion/anonymization, shared media credential reset and owner-only shared-key revocation.
- Authenticated browser flows, keyboard/accessibility checks, mobile performance and real provider media delivery remain unverified. Public HTTP 200 is not a substitute for those tests.


## SEO and provider-copy follow-up — 18 December 2026

A source-level SEO review found that some dashboard pages lacked noindex directives while robots.txt disallowed the dashboard path. That combination could prevent crawlers from seeing the noindex metadata. Source changes now add noindex/nofollow to all dashboard HTML pages and allow crawlers to read those directives; API, auth, health and readiness endpoints remain disallowed. The public sitemap contains only public pages.

Additional source changes:
- Updated the homepage description to explain BYOK and Free/Paid mode without implying all provider usage is free.
- Added WebSite structured data and retained canonical/OG metadata.
- Reworded provider guide metadata so API-key setup is not described as a guaranteed free tier.
- Corrected Cerebras, Gemini, Groq, Mistral and OpenRouter billing disclosures using current official documentation.
- Added a website design-system reference based on CSS tokens and Firecrawl branding extraction. A signed screenshot URL was returned but could not be inspected pixel-by-pixel in the visual runtime; desktop/mobile visual regression capture remains a follow-up task.
## Live discovery API spot-check — 18 December 2026

A direct read-only request to `https://ashenai.freesrv.com/api/v1/provider-catalog` returned HTTP 200 and a generated discovery snapshot. The live response reported 27 providers and 81 model records, source timestamps, a six-hour refresh cadence, and explicit `discovery_only` policy: no automatic Free enrollment and no billing authority. This confirms the public discovery metadata endpoint is serving data; it does not prove every provider adapter works or that any listed account/model is free.

The Providers page scrape surfaced a real signed-out UI defect. The deployed `providers.js` batches the public catalog request together with two OAuth-protected endpoints in one `Promise.all`; the expected 401 from a signed-out user rejects the entire batch and hides the otherwise-public catalog behind `Provider/model discovery is temporarily unavailable: Login required.` The repository branch fixes this by loading public discovery metadata first, then fetching personalized selectable models/favorites separately and handling 401 as a sign-in notice. The public API is live; the client-side fix is source-only until an approved Wispbyte release.

## Privacy deletion follow-up

Repository review found that guild installation rollback snapshots could retain the deleted owner's original template JSON even after the marketplace template was anonymized. The current PR now replaces those snapshots with the neutral tombstone payload and marks the tombstone private so it is not listed publicly. This is covered by the in-memory SQLite lifecycle test, but has not been run against production data.
