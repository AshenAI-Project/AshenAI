AshenAI Website
================

Source assets for the public AshenAI website and dashboard.

PRODUCTION
----------

Wispbyte is the single production host. The Discord bot, aiohttp API,
Discord OAuth callback, dashboard API, and static website bundle are served
from the same origin:

  https://ashenai.freesrv.com/

Bot invite:
  https://discord.com/oauth2/authorize?client_id=1579022649714155532&permissions=8&integration_type=0&scope=applications.commands%20bot

Support:
  https://discord.gg/q98Cx96pA

Dashboard:
  https://ashenai.freesrv.com/dashboard/

Status:
  https://ashenai.freesrv.com/status.html

Health:
  https://ashenai.freesrv.com/healthz
  https://ashenai.freesrv.com/readyz

This repository is not a separately hosted production app. The bot repository
pins a website commit in core/site_runtime.py and stages the public files
during startup. Do not deploy a separate API proxy, Worker relay, website,
or database.

PAGES
-----

index.html       Landing page and illustrative feature tour.
commands.html    Command reference aligned with current bot source.
status.html      Live readiness checks; no invented uptime history.
privacy.html     Stored data, third-party processing, export and deletion.
terms.html       Terms for personal BYOK and optional shared starter.
dashboard/       Dashboard shell and authenticated/read-only pages.
guides/          Selected provider setup guides.
brand/           Official brand assets.
images/          Site artwork and screenshots.

LOCAL PREVIEW
-------------

  python3 -m http.server 8000

A local static preview does not provide the live bot API or Discord OAuth.

RELEASE
-------

1. Run python3 scripts/check_site.py.
2. Merge website source to main.
3. Pin the merged website commit in AshenAI core/site_runtime.py.
4. Merge the AshenAI pin update.
5. Verify the Wispbyte deployment and public routes.

Keep the footer disclaimer:
  Not affiliated with Discord or any AI provider.
