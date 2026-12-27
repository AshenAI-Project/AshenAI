# Server administration

AshenAI provides a private `/server` center for administrators. The center includes a guided setup button and categorized navigation for server configuration.

## Access

- `/server` is a server-only command and requires Discord's **Manage Server** permission.
- The response and guided setup wizard are private to the administrator who opened them.
- The guided setup button re-checks Manage Server permission before opening the wizard.
- Existing configuration commands remain the source of truth for validation, persistence, and their own permission checks.

## Configuration areas

| Area | Entry point | Purpose |
|---|---|---|
| Guided setup | `/server` → **Guided setup** | Stage server defaults, then save and read back a summary. |
| Channel policy | `/allowhere`, `/allowanywhere` | Restrict bot replies to the current channel or remove the restriction. |
| Chat organization | `/autothread` | Configure automatic threads for `/chat`. |
| Channel style | `/channelpersona set`, `/channelpersona clear` | Set or remove a channel-specific AI style. |
| Shared context | `/lore set`, `/lore clear` | Save or remove shared server context. |
| Daily prompt | `/qotd set`, `/qotd off` | Configure or stop the question-of-the-day post. |
| Credential safety | `/keyguard` | Enable or disable detection/removal of messages that look like pasted API keys. |

## Safety and behavior

The guided wizard stages its choices and only writes them when **Save and show summary** is selected. It reads the saved settings back before showing the confirmation. The wizard is bound to the administrator who opened it. All other configuration commands retain their original Manage Server checks.

## Validation

Run the full offline suite:

```bash
python -m unittest discover -s tests -v
```

A passing offline suite does not replace a live interaction test in an administrator-controlled Discord server.
