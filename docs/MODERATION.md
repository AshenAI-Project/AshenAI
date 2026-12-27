# Discord moderation

AshenAI's manual moderation commands are permission-gated and record a case in the server's SQLite database before attempting a Discord action. The current feature set is manual moderation only; automatic spam/raid detection, appeals and escalation policies are not implemented.

## Commands and permissions

Open the private moderation center with `/mod panel`. All moderation actions are grouped under `/mod`; each nested action retains its original Discord permission, runtime authorization, role hierarchy and case-recording behavior.

| Command | Moderator permission | AshenAI permission | Purpose |
|---|---|---|---|
| `/mod warn` | Moderate Members | None beyond sending responses/DMs | Record a warning and best-effort DM the member. |
| `/mod timeout` | Moderate Members | Moderate Members | Timeout for 1–40,320 minutes (up to 28 days). |
| `/mod untimeout` | Moderate Members | Moderate Members | Remove an active timeout. |
| `/mod kick` | Kick Members | Kick Members | Remove a member from the server. |
| `/mod ban` | Ban Members | Ban Members | Ban a member. |
| `/mod unban` | Ban Members | Ban Members | Remove a ban by Discord user ID. |
| `/mod purge` | Manage Messages | Manage Messages | Delete up to 100 recent messages in a text channel or thread. |
| `/mod slowmode` | Manage Channels | Manage Channels | Set text-channel slowmode from 0–21,600 seconds. |
| `/mod history` | Moderate Members | None beyond reading server data | View the latest 10 cases for a member. |
| `/mod logs` | Moderate Members | None beyond reading server data | View the latest 15 cases in the server. |

Discord's command-level default permissions hide commands from users who lack the relevant permission. The bot also checks permissions at runtime; command visibility is not treated as authorization.

## Target and role safety

For member-targeting actions, AshenAI rejects:
- The acting moderator as the target.
- The server owner.
- AshenAI itself.
- Members from another guild.
- Targets whose highest role is equal to or above the moderator's highest role (unless the actor is the guild owner).
- Targets whose highest role is equal to or above AshenAI's highest role.

The bot must have the corresponding Discord permission. A permission failure or Discord API rejection is reported without claiming that the action succeeded.

## Case lifecycle and audit trail

- A case is inserted as `pending` before a Discord moderation action is attempted. If the action succeeds, the case becomes `completed`; if Discord rejects it, the case becomes `failed`.
- Each case records the guild, target (when applicable), moderator, action, normalized reason, creation time, optional duration/expiry, status and safe action metadata.
- Discord audit-log reasons include the AshenAI case ID.
- `/mod history` and `/mod logs` only query the current guild. They do not expose another server's records.
- Warnings, timeouts, kicks and bans attempt to DM the affected member. DM delivery is best-effort and does not determine whether the moderation action succeeded.
- Purge and slowmode records include the affected channel and action details.

## Privacy and retention

Moderation cases contain guild IDs, action types, target/moderator IDs and names, bounded reasons, status and timestamps. Cases are automatically deleted after 90 days by default. The operator may configure `MODERATION_CASE_RETENTION_DAYS` from 1 to 3,650 days; the public Privacy Notice must be kept in sync if the configured production value changes.

A confirmed `/deletedata` request removes the user's participant identifier/name from associated cases and clears the reason and action metadata, while retaining the limited anonymized guild/action/time record for server accountability. The user's export includes their own moderation cases and masks the other participant's identity. Do not store message contents, provider credentials, access tokens or unrelated personal data in moderation reasons or metadata.

The default is a privacy-minimizing implementation baseline, not legal certification. The owner must review the actual configured retention period and local legal requirements before launch.

## Validation

Run the offline regression tests:

```bash
python -m unittest discover -s tests -p 'test_moderation_cog.py' -v
python -m unittest discover -s tests -v
```

These tests cover permission checks, role hierarchy, guild isolation, case persistence, action failure handling, command registration and help/documentation consistency. They do not replace a live test in an owner-controlled Discord server.
