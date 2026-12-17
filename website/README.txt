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
  https://discord.com/oauth2/authorize?client_id=1579022649714155532&permissions=310043077648&integration_type=0&scope=applications.commands%20bot

Support:
  https://discord.gg/q98Cx96pA

Dashboard:
  https://ashenai.freesrv.com/dashboard/

Status:
  https://ashenai.freesrv.com/status.html

Health:
  https://ashenai.freesrv.com/healthz
  https://ashenai.freesrv.com/readyz

This folder is part of the AshenAI application repository and is the authoritative website source.
The application stages public assets locally from this folder at startup using a content fingerprint.
No second website repository, remote archive, API proxy, Worker relay, or database is required.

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

1. Run python3 website/scripts/check_site.py.
2. Merge website and matching backend changes to AshenAI main.
3. Verify the Wispbyte deployment and public routes.

Keep the footer disclaimer:
  Not affiliated with Discord or any AI provider.
