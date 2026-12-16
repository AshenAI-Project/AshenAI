# Custom `ash hug` GIFs

Drop one or more `.gif` files into this directory. `ash hug` randomly selects one local GIF or one URL from `HUG_GIF_URLS` in `bot/nekos.py`.

You can add direct HTTPS GIF URLs to that tuple instead of uploading local files. Keep GIFs under 8 MiB; the bot validates the GIF signature before sending them as native Discord attachments with a large embed image.

**Asset guidance:** crop/frame each GIF tightly around its subject. Aim for roughly 16:9 or 1:1, about 480–540 px wide, and 10–15 FPS so it renders prominently and loads quickly in Discord.

Until custom GIFs are added, the existing nekos.best hug source remains the fallback.