# Live command registry

AshenAI's command catalog is generated from the commands registered by the running Discord bot. It is not a second hand-maintained list of command names.

## Sources and consumers

- `bot.command_registry.build_command_registry(bot)` reads the active Discord application-command tree, including nested groups and subcommands.
- It also discovers visible, enabled prefix commands from the bot's command walker.
- Discord `/help` uses the same registry for category command pages. Personal notes and recurring reminders are exposed through the single `/memory` center rather than four separate root commands. Moderation actions and the private panel are nested under the `/mod` group, with the panel available at `/mod panel`. Connection, model, identity, voice, billing-consent, budget, retention and key-management actions are nested under `/settings`, with the private hub at `/settings panel`, including the identity selector. `/ask` retains its direct one-shot question entry and opens private controls when invoked without a question; reset and model comparison are interactive controls, not separate slash commands. Server configuration is grouped under `/server`, with the private center at `/server panel` and guided setup available from that panel.
- The public website loads `GET /api/v1/commands` and builds its command reference from the same payload.
- If the website API is unavailable, the existing static command reference remains as a fallback.

## API schema

The public endpoint returns schema version 1 with counts, categories, and flattened command records. Records contain the qualified command name, command kind, description, category, guild-only flag, Discord default permission bits and names, additional-check count, owner-only metadata, and prefix aliases where applicable.

The endpoint contains command metadata only. It never returns credentials, user data, guild configuration, or provider secrets. It reflects the runtime tree after Discord extensions are loaded; it is not a hand-maintained planned-command list.

## Permission interpretation

The catalog reports Discord's declared default permissions and whether a command is guild-only. A command's own runtime checks remain authoritative; a count of additional checks is an indicator, not a complete human-readable authorization policy. Owner-only annotations are explicit metadata for known owner control commands.

## Maintenance and validation

When adding a command:
1. Register it normally with discord.py.
2. Add its category mapping in `bot/command_registry.py` if it does not fit the fallback category.
3. Add explicit owner-only metadata only when the command truly enforces owner authorization.
4. Add or update tests for nested groups, visibility, and permission metadata.

## Counting and non-slash features

- Startup logs count top-level global slash-command entries.
- The API flattens nested groups/subcommands into leaf action records and includes registered message context-menu commands; its total is therefore not the same as the startup root-command count.
- The `ash <action>` reaction system is a message/prefix listener, not a Discord application command tree entry. Its 78 actions are not included in the API command total today. Do not add them to slash-command counts or imply they are slash commands. Owner-only shared-character review actions are nested under `/character moderation`; their leaf records must retain `owner_only=true` even though the root group is not owner-only.
- Retired commands must be removed from the active registry mapping and from README, help, website and operational documentation in the same change.

The API and registry tests protect discovery and serialization. Production still requires Discord command sync and a live endpoint check after deployment. The previous production baseline was 37 top-level application-command entries (35 slash roots plus 2 message context menus) and 84 flattened application actions. This change retires `/reset`, `/compare`, and `/voice` as top-level commands; reset and comparison are private `/ask` controls, while voice speed is `/settings voice`. `/settings identity` adds selectable identity configuration. The expected result is 34 top-level application-command entries (32 slash roots plus 2 message context menus) and 83 flattened application actions. Verify the live result after Wispbyte deployment. The root count is derived from the first segment of each flattened command name.
