# Provider and model logo assets

AshenAI's provider and model search/detail embeds use direct, static image assets rather than scraping logos at runtime.

## Sources

- [Lobe Icons](https://github.com/lobehub/lobe-icons) — MIT-licensed collection of AI provider and model-family logos. AshenAI uses its static PNG assets from `packages/static-png/light/` and `packages/static-png/dark/`.
- [Simple Icons](https://simpleicons.org/) — Deepgram logo delivered through `https://cdn.simpleicons.org/deepgram`.
- [AI Horde](https://aihorde.net/) — provider favicon for the community image-generation service.
- Model-family marks: [Flux](https://lobehub.com/icons/flux), [Stability / Stable Diffusion](https://lobehub.com/icons/stability), and [CogView](https://lobehub.com/icons/cogview).

The current direct asset URLs are maintained in `core/provider_branding.py` and `core/providers/catalog.py`. Provider marks remain the property and trademarks of their respective owners; their display does not imply endorsement.

## UI behaviour

Discord select menus cannot render arbitrary remote image URLs inside each option. AshenAI therefore shows provider/model logos in the associated ephemeral search-result and selection embeds, while keeping dropdowns native to discord.py.
