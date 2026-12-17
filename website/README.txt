AshenAI website fallback
========================

This folder is the offline fallback copy used only if the bot cannot fetch
the authoritative website bundle during startup.

The authoritative website source is:
  https://github.com/resheeruu/ashenai-website

The official production site is served by the same Wispbyte host as the
Discord bot and aiohttp API:
  https://ashenai.freesrv.com/

The bot pins the exact website source commit in core/site_runtime.py.
Keep the fallback's public HTML, CSS, JavaScript, guides and dashboard files
aligned with the authoritative website. Do not deploy this folder separately.

Local preview:
  python3 -m http.server 8000

This fallback does not provide the live API or Discord OAuth by itself.
