# Provider and model logo assets

AshenAI uses **LobeHub Mono icons as the default visual identity for AI providers and model families** across the web dashboard. Do not introduce emoji logos, hand-drawn approximations, or unrelated icon packs for a provider that has a LobeHub Mono asset.

## Canonical source

- Mono catalog: https://lobehub.com/icons?type=mono
- Documentation: https://icons.lobehub.com/
- Source repository: https://github.com/lobehub/lobe-icons
- Static SVG package: https://www.npmjs.com/package/@lobehub/icons-static-svg
- Current dashboard asset version: `@lobehub/icons-static-svg@1.107.0`
- Asset URL format: `https://unpkg.com/@lobehub/icons-static-svg@1.107.0/icons/{icon-id}.svg`

The SVG files in `icons/{id}.svg` are the monochrome marks. The dashboard uses the static package directly, so it does not add a React runtime or an npm dependency to AshenAI's small static website.

## Shared implementation

- `website/dashboard/provider-icons.js` is the shared provider/model icon registry and renderer.
- Provider IDs are mapped to exact, verified LobeHub SVG filenames in `PROVIDER_ICONS`.
- Model-family lookup is provided by `modelIconUrl()`.
- Dashboard pages load this shared helper and use it for provider previews and saved-connection rows.
- If a provider is missing from the catalog, show its text label and the explicit “No LobeHub Mono icon yet” fallback. Never guess a filename or fabricate a logo.
- The native Discord select menus remain text-only. Existing Discord application emoji/logo assets are separate from the website's remote Mono SVGs.

## Current verified provider mappings

| AshenAI provider ID | LobeHub Mono icon ID |
| --- | --- |
| `openai` | `openai` |
| `anthropic` | `anthropic` |
| `gemini` | `aistudio` |
| `groq` | `groq` |
| `deepseek` | `deepseek` |
| `mistral` | `mistral` |
| `openrouter` | `openrouter` |
| `together` | `together` |
| `cerebras` | `cerebras` |
| `cohere` | `cohere` |
| `cloudflare` | `workersai` |
| `xai` | `xai` |
| `fireworks` | `fireworks` |
| `deepinfra` | `deepinfra` |
| `sambanova` | `sambanova` |
| `nvidia` | `nvidia` |
| `huggingface` | `huggingface` |
| `chutes` | `chutes` |
| `zai` | `zai` |
| `elevenlabs` (catalog mark only; not the active Great Sage backend) | `elevenlabs` |

`siliconflow` and `llm7` are intentionally not mapped: neither has an exact matching icon filename in the pinned package. They keep the text-label fallback rather than borrowing another provider mark.

Deepgram is the current voice provider and is not present in the verified LobeHub Mono package. The Discord Great Sage Voice setup and speech response therefore use Deepgram's current official assets directly, separate from the dashboard's LobeHub registry:
- Official provider icon (PNG): https://deepgram.com/apple-icon.png?apple-icon.3lzbh04bm-n0p.png
- Official provider brand image (homepage social artwork): https://cdn.sanity.io/images/zf5tfwjf/production/7fda761638aa69f0a1a482d154745816a5278053-1200x630.jpg?w=1200&h=630
- Source homepage: https://deepgram.com/

These URLs are registered in core/provider_branding.py and core/providers/catalog.py. The unified Great Sage Voice setup card displays the icon and brand image; /speak reuses both in its response embed.
## Adding a provider or model

1. Search the Mono catalog at https://lobehub.com/icons?type=mono.
2. Confirm the exact asset exists in the published package metadata at https://unpkg.com/@lobehub/icons-static-svg@latest/?meta.
3. Add the exact slug to `PROVIDER_ICONS` or `MODEL_ICONS` in `website/dashboard/provider-icons.js`.
4. Add the provider to the relevant UI only after its backend support and credential handling are implemented.
5. Add/adjust a registry test and update this document.
6. When upgrading the static package, pin the new version in the helper and verify all mapped asset paths before merging.

## Licensing and attribution

Lobe Icons is MIT-licensed; the repository's license is retained at `bot/assets/provider_logos/LICENSE-lobehub.txt`. Provider marks remain the property and trademarks of their respective owners. Displaying them does not imply endorsement.

## Discord assets

Discord embeds and application emoji uploads continue using the existing local, Discord-compatible PNG pack in `bot/assets/provider_logos/`. Do not replace those binary assets with remote SVGs: Discord's image handling and emoji upload requirements differ from the dashboard. Their source and license are documented in `bot/assets/provider_logos/SOURCE.md`.


## Dashboard provider logo fallback

The dashboard provider setup page loads `provider-icons.js` before `providers.js`. Provider cards should prefer the shared local registry and use an accessible provider label as the image alt text. If a provider has no verified local mark, retain the existing textual brand fallback instead of constructing an untrusted remote image URL. Use the same registry for chat, image and voice service cards; service availability remains independent from branding.
