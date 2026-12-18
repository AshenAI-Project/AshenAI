# AshenAI Website

This directory is the authoritative public website and dashboard source, consolidated into the AshenAI application repository.

## Production

Wispbyte is the single production host. The Discord bot, aiohttp API, OAuth callback, dashboard API and static website share one origin: https://ashenai.freesrv.com/.

The app stages public assets from this directory at startup. `core/site_runtime.py` computes a content fingerprint and atomically refreshes the staged site when local assets change. No second Git repository, remote archive download, Pages Function, Worker relay, or separate database is required.

## Layout

- Root HTML pages: landing, commands, status, privacy and terms.
- `dashboard/`: dashboard frontend and browser-side API client.
- `guides/`: provider setup guides.
- `brand/`, `images/`: official brand and design assets.
- `landing-v2-source.html`, `ashenai-website.html` and `revision/` are retained source/reference material and are deliberately excluded from production staging.
- `site-shell.js`, `site-shell.css`: shared site navigation and footer.
- `scripts/check_site.py`: dependency-free local-link and CSS asset validation.
- `ASSET_GUIDE.md`: brand and design asset reference.
- `DASHBOARD_STATUS.md`, `DASHBOARD_RELEASE_CHECKLIST.md`, `DEPLOYMENT.md`: operations and release references.

## Local preview and validation

From the AshenAI repository root:

```bash
python3 -m http.server 8000 --directory website
python3 website/scripts/check_site.py
```

The static preview does not provide the live bot API or Discord OAuth backend.

## Development rules

1. Make website changes directly under this directory.
2. Keep API/auth behavior in the AshenAI backend; do not add Cloudflare Pages Functions or a Worker relay.
3. Keep the footer disclaimer: “Not affiliated with Discord or any AI provider.”
4. Never commit provider keys, Discord tokens, OAuth secrets, database files or encryption keys.
5. Run the site checker and the AshenAI test suite before merging.
6. Do not fabricate dashboard metrics or claim unauthenticated page rendering proves signed-in workflows.
