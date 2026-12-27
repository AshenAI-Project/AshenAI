# Discord bot reference

## 1. Discord application setup

Create/manage the bot application in the [Discord Developer Portal](https://discord.com/developers/applications). Configure the bot token as a Wispbyte environment secret, not a committed file. Enable the Message Content Intent because AshenAI supports message-based behavior such as mentions, replies and prefix-style reactions. The application also uses the normal guild/message/reaction/interaction capabilities required by its loaded cogs. Request only the OAuth/bot permissions actually needed by enabled features.

Invite permissions must account for sending messages, embedding links, attaching files, using application commands, reading message history, managing threads where enabled, and managing webhooks where character/persona delivery uses webhooks. Emoji upload/synchronization may require Manage Expressions. Server administrators should review permissions before granting broad management privileges.

## 2. Command and feature map

The repository loads extensions from `main.py`; the authoritative command registration is the decorated command definitions in each cog. This is a feature-domain map, not a promise that every optional command is enabled in every deployment.

| Domain | Commands / examples | Purpose |
|---|---|---|
| Core chat | `/ask`, `/chat`, mention/reply/DM | Ask AshenAI, continue channel-scoped conversations and stream responses. |
| Provider setup | `/settings panel`, `/settings provider`, `/settings model`, `/settings keys` | `/settings panel` opens the private AI, image and Great Sage voice hub; provider, model and key actions are nested under the same settings group. |
| Chat controls | `/ask` → Controls / Options, `/settings identity`, `/settings personality set`, `/settings style`, `/settings language` | Reset conversation context, compare models, choose or customize the AI identity, and personalize output. |
| Community | `/character`, `/character moderation list`, `/character moderation approve`, `/character moderation remove` | Character creation/sharing and owner-only moderation of shared characters. |
| Server controls | `/server panel`, `/server allowhere`, `/server allowanywhere`, `/server autothread`, `/server lore`, `/server channelpersona`, `/server qotd`, `/server keyguard` | Private server configuration center, guided setup, channel policy, chat organization, shared context, daily prompts and credential protection. |
| Games | `/quiz`, `/arena`, `/leaderboard`, `/toolbox` | Quizzes, model battles, scoring and prompts. |
| Reactions | `ash <action> [@target / text]` | GIF reaction action; use `ash help` in Discord for the current action list. |
| Media | `/imagine`, `/speak`, `/settings voice` | Image generation with optional art direction, Great Sage-default speech and private speed settings; configure or remove provider connections in `/settings panel`. |
| Memory & productivity | `/memory` | Save and review personal notes and recurring reminders in one private command center. |
| Code assistance | `/explain-error`, `/review`, `/regex`, `/sql` | Coder-focused help workflows. |
| Moderation | `/mod panel`, `/mod warn`, `/mod timeout`, `/mod untimeout`, `/mod kick`, `/mod ban`, `/mod unban`, `/mod purge`, `/mod slowmode`, `/mod history`, `/mod logs` | Permission-gated moderation actions and server-scoped audit history. |
| Usage/privacy | `/usage`, `/insights`, `/settings budget`, `/settings retention`, `/settings consent`, `/privacy`, `/settings revoke`, `/deletedata`, `/export` | Limits, metrics, retention, credential and personal-data controls. |

Run the bot's help command and inspect the deployed command tree for the exact live registration. Command descriptions, options and choices can change between releases.

## 3. Personal provider setup

1. Run `/settings panel` in Discord to open the category-driven hub for AI chat, image, and Great Sage voice connections.
2. Choose an AI provider and model.
3. Obtain an API key from the provider's official console.
4. Paste it only into the private modal/ephemeral flow. Never post a key in a public channel or DM to another person.
5. AshenAI tests the connection before saving. A failed test should not save the new credential.
6. The credential is encrypted with AES-256-GCM and associated with the user's identity/provider.
7. Use `/settings provider` and `/settings model` to inspect/change the selected route.

The owner may have a Set Shared Default workflow for selected media services. Shared credentials must remain encrypted and have explicit usage caps. A shared default is not a license to silently substitute the operator's key when a user's personal key fails.

## 4. Message and interaction behavior

- Streaming responses are split to fit Discord limits while preserving code fences where possible.
- Response controls may include regenerate, shorter, continue, delete and rating actions.
- Slash-command errors should return a safe ephemeral response; cooldowns tell the user when to retry.
- Discord permissions are enforced at the operation boundary. Dashboard server actions must re-check live Manage Server permission and bot membership.
- Character delivery may use a webhook with channel-send fallback. The bot needs the corresponding channel/webhook permissions.

## 5. Privacy and retention

Use the privacy/export/delete/revoke commands available in the deployed command tree. Retention settings affect retained conversation context; they do not imply that provider-side logs or Discord's own message retention are controlled by AshenAI. Deleting AshenAI's local record cannot delete a message already sent to Discord or data independently retained by an AI provider. Explain these boundaries to users.

## 6. Operational troubleshooting

| Problem | Checks |
|---|---|
| Slash command missing | Confirm extension loaded, command sync succeeded, bot invited with application-command scope and correct guild/global registration. |
| Message mention ignored | Check Message Content Intent in portal and runtime intents, channel permissions and channel allow-list settings. |
| Cannot send/embed/upload | Review channel-specific Send Messages, Embed Links, Attach Files, Read History and thread permissions. |
| Character avatar/name not shown | Check Manage Webhooks, webhook support in channel, valid HTTPS avatar URL and fallback behavior. |
| GIF action returns no media | Check the GIF provider/network response, timeout, Discord attachment/embed permissions and safe fallback; do not treat provider HTTP success as proof of message delivery. |
| Provider fails | Check personal key, provider/model compatibility, account quota, HTTP status and gateway safe error. |
| Bot online but dashboard offline | Test same-origin `/healthz` and `/readyz`; distinguish bot gateway readiness from web/API process health. |

## 7. Developer workflow

Each extension should expose an async setup function and be loaded by `main.py`. Keep shared logic in `core/` or the relevant feature module rather than duplicating it across cogs. Update wiring tests whenever commands/extensions are added or removed. Add offline tests for permission gates, cooldowns, failure paths, interaction responses and credential isolation.
