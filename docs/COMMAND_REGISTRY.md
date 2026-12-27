# Live command registry

AshenAI's command catalog is generated from the commands registered by the running Discord bot. It is not a second hand-maintained list of command names.

## Sources and consumers

- `bot.command_registry.build_command_registry(bot)` reads the active Discord application-command tree, including nested groups and subcommands.
- It also discovers visible, enabled prefix commands from the bot's command walker.
- Discord `/help` uses the same registry for category command pages. Personal notes and recurring reminders are exposed through the single `/memory` center rather than four separate root commands.
- The public website loads `GET /api/v1/commands` and builds its command reference from the same payload.
- If the website API is unavailable, the existing static command reference remains as a fallback.

## API schema

The public endpoint returns schema version 1 with counts, categories, and flattened command records. Records contain the qualified command name, command kind, description, category, guild-only flag, Discord default permission bits and names, additional-check count, owner-only metadata, and prefix aliases where applicable.

The endpoint contains command metadata only. It never returns credentials, user data, guild configuration, or provider secrets.

## Permission interpretation

The catalog reports Discord's declared default permissions and whether a command is guild-only. A command's own runtime checks remain authoritative; a count of additional checks is an indicator, not a complete human-readable authorization policy. Owner-only annotations are explicit metadata for known owner control commands.

## Maintenance and validation

When adding a command:
1. Register it normally with discord.py.
2. Add its category mapping in `bot/command_registry.py` if it does not fit the fallback category.
3. Add explicit owner-only metadata only when the command truly enforces owner authorization.
4. Add or update tests for nested groups, visibility, and permission metadata.

The API and registry tests protect discovery and serialization. Production still requires Discord command sync and a live endpoint check after deployment.
