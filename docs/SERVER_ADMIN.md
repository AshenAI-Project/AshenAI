# Server administration

AshenAI provides a private `/server` navigation center for administrators. It groups the existing server configuration commands by task; it does not execute configuration changes itself.

## Access

- `/server` is a server-only command and requires Discord's **Manage Server** permission.
- The response is private to the administrator who invoked it.
- The category selector re-checks Manage Server permission before displaying another section.
- Existing commands remain the source of truth for validation, persistence, and their own permission checks.

## Existing configuration commands

| Area | Command | Purpose |
|---|---|---|
| Guided setup | `/serversetup` | Stage server defaults, then save and read back a summary. |
| Channel policy | `/allowhere`, `/allowanywhere` | Restrict bot replies to the current channel or remove the restriction. |
| Chat organization | `/autothread` | Configure automatic threads for `/chat`. |
| Channel style | `/channelpersona set`, `/channelpersona clear` | Set or remove a channel-specific AI style. |
| Shared context | `/lore set`, `/lore clear` | Save or remove shared server context. |
| Daily prompt | `/qotd set`, `/qotd off` | Configure or stop the question-of-the-day post. |
| Credential safety | `/keyguard` | Enable or disable detection/removal of messages that look like pasted API keys. |

## Safety and behavior

The navigation center is intentionally informational. It does not duplicate the write paths or bypass existing authorization. Use the individual command to make a change; those commands retain their existing Manage Server checks and interaction flow. The `/serversetup` wizard stages its choices and only writes them when its Save action is selected.

## Validation

Run the full offline suite:

```bash
python -m unittest discover -s tests -v
```

A passing offline suite does not replace a live interaction test in an administrator-controlled Discord server.
