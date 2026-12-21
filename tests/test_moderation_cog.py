"""Security and persistence tests for the Discord moderation command set."""

import json
import sqlite3
import unittest
from pathlib import Path
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from bot import moderation
from core import db


def make_interaction(*, actor_id=10, actor_role=5, actor_permission=True, bot_role=10, bot_permission=True):
    guild = SimpleNamespace(
        id=123,
        owner_id=999,
        me=SimpleNamespace(
            id=777,
            top_role=bot_role,
            guild_permissions=SimpleNamespace(
                moderate_members=bot_permission,
                kick_members=bot_permission,
                ban_members=bot_permission,
                manage_messages=bot_permission,
                manage_channels=bot_permission,
            ),
        ),
    )
    actor = SimpleNamespace(
        id=actor_id,
        top_role=actor_role,
        guild_permissions=SimpleNamespace(
            moderate_members=actor_permission,
            kick_members=actor_permission,
            ban_members=actor_permission,
            manage_messages=actor_permission,
            manage_channels=actor_permission,
            manage_guild=actor_permission,
        ),
    )
    response = SimpleNamespace(
        send_message=AsyncMock(),
        defer=AsyncMock(),
    )
    followup = SimpleNamespace(send=AsyncMock())
    return SimpleNamespace(guild=guild, user=actor, response=response, followup=followup)


class ModerationGuardTests(unittest.TestCase):
    def test_reason_is_normalized_and_bounded(self):
        self.assertEqual(moderation.clean_reason("  spam\n repeated   links "), "spam repeated links")
        self.assertEqual(moderation.clean_reason("   "), "No reason provided.")
        self.assertEqual(len(moderation.clean_reason("x" * 900)), 500)

    def test_permission_guard_checks_actor_and_bot_permissions(self):
        interaction = make_interaction(actor_permission=False)
        self.assertIn("moderate members", moderation.permission_error(interaction, "moderate_members"))
        interaction = make_interaction(bot_permission=False)
        self.assertIn("AshenAI needs", moderation.permission_error(
            interaction, "moderate_members", bot_permission="moderate_members"
        ))
        self.assertIsNone(moderation.permission_error(make_interaction(), "moderate_members"))

    def test_target_guard_enforces_guild_and_role_hierarchy(self):
        interaction = make_interaction(actor_role=5, bot_role=10)
        member = SimpleNamespace(
            id=20,
            guild=interaction.guild,
            top_role=4,
        )
        self.assertIsNone(moderation.target_error(interaction, member))
        member.top_role = 5
        self.assertIn("below your highest role", moderation.target_error(interaction, member))
        member.top_role = 11
        interaction.user.top_role = 15
        self.assertIn("AshenAI's highest role", moderation.target_error(interaction, member))

    def test_target_guard_rejects_self_owner_bot_and_cross_guild_targets(self):
        interaction = make_interaction()
        for target_id, expected in [
            (interaction.user.id, "yourself"),
            (interaction.guild.owner_id, "server owner"),
            (interaction.guild.me.id, "itself"),
        ]:
            member = SimpleNamespace(id=target_id, guild=interaction.guild, top_role=1)
            self.assertIn(expected, moderation.target_error(interaction, member))
        other_guild = SimpleNamespace(id=456)
        member = SimpleNamespace(id=20, guild=other_guild, top_role=1)
        self.assertIn("does not belong", moderation.target_error(interaction, member))

    def test_guild_owner_can_override_moderator_role_hierarchy_but_not_bot_hierarchy(self):
        interaction = make_interaction(actor_id=999, actor_role=1, bot_role=10)
        member = SimpleNamespace(id=20, guild=interaction.guild, top_role=5)
        self.assertIsNone(moderation.target_error(interaction, member))
        interaction.guild.me.top_role = 4
        self.assertIn("AshenAI's highest role", moderation.target_error(interaction, member))

    def test_database_schema_creates_moderation_case_history(self):
        connection = sqlite3.connect(":memory:")
        try:
            connection.executescript(db.SCHEMA)
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(moderation_cases)")
            }
            self.assertTrue({
                "case_id", "guild_id", "target_user_id", "moderator_user_id",
                "action", "reason", "status", "metadata_json", "created_at",
            }.issubset(columns))
        finally:
            connection.close()


class ModerationCasePersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_case_is_persisted_before_action_and_marked_completed(self):
        order = []
        update_calls = []

        async def insert_id(_query, params):
            order.append("insert")
            self.assertEqual(params[0], 123)
            self.assertEqual(params[5], "timeout")
            return 41

        async def execute(query, params):
            order.append("update")
            update_calls.append((query, params))
            return 1

        async def operation(reason):
            order.append("discord-action")
            self.assertIn("case #41", reason.lower())
            return "done"

        with (
            patch.object(moderation.db, "insert_id", new=AsyncMock(side_effect=insert_id)),
            patch.object(moderation.db, "execute", new=AsyncMock(side_effect=execute)),
        ):
            case_id, result = await moderation.execute_case(
                guild_id=123,
                target=SimpleNamespace(id=20, __str__=lambda self: "target"),
                moderator=SimpleNamespace(id=10, __str__=lambda self: "moderator"),
                action="timeout",
                reason="Repeated spam",
                duration_seconds=300,
                expires_at=123456,
                operation=operation,
                metadata_factory=lambda value: {"result": value},
            )

        self.assertEqual(case_id, 41)
        self.assertEqual(result, "done")
        self.assertEqual(order, ["insert", "discord-action", "update"])
        self.assertIn("status=?", update_calls[0][0])
        self.assertEqual(update_calls[0][1][0], "completed")
        self.assertEqual(json.loads(update_calls[0][1][2]), {"result": "done"})

    async def test_failed_discord_action_is_recorded_as_failed(self):
        async def operation(_reason):
            raise RuntimeError("simulated Discord failure")

        with (
            patch.object(moderation.db, "insert_id", new=AsyncMock(return_value=42)),
            patch.object(moderation.db, "execute", new=AsyncMock()) as execute,
        ):
            with self.assertRaisesRegex(RuntimeError, "simulated Discord failure"):
                await moderation.execute_case(
                    guild_id=123,
                    target=None,
                    moderator=SimpleNamespace(id=10, __str__=lambda self: "moderator"),
                    action="purge",
                    reason="spam",
                    operation=operation,
                )

        self.assertEqual(execute.await_args.args[1][0], "failed")
        self.assertEqual(execute.await_args.args[1][1], "RuntimeError")

    async def test_warn_command_records_case_and_uses_ephemeral_response(self):
        interaction = make_interaction()
        member = SimpleNamespace(
            id=20,
            guild=interaction.guild,
            top_role=1,
            mention="<@20>",
            send=AsyncMock(),
        )
        cog = moderation.ModerationCog(SimpleNamespace())
        with (
            patch.object(moderation.db, "insert_id", new=AsyncMock(return_value=7)),
            patch.object(moderation.db, "execute", new=AsyncMock()),
            patch.object(moderation, "publish_case", new=AsyncMock()),
        ):
            await moderation.ModerationCog.warn.callback(cog, interaction, member, "Repeated spam")

        interaction.response.defer.assert_awaited_once()
        interaction.followup.send.assert_awaited_once()
        self.assertTrue(interaction.followup.send.await_args.kwargs["ephemeral"])
        self.assertIn("case #7", interaction.followup.send.await_args.args[0].lower())
        member.send.assert_awaited_once()

    async def test_timeout_command_uses_bounded_duration_and_audit_case(self):
        interaction = make_interaction()
        member = SimpleNamespace(
            id=20,
            guild=interaction.guild,
            top_role=1,
            mention="<@20>",
            timeout=AsyncMock(),
            send=AsyncMock(),
        )
        cog = moderation.ModerationCog(SimpleNamespace())
        with (
            patch.object(moderation.db, "insert_id", new=AsyncMock(return_value=8)),
            patch.object(moderation.db, "execute", new=AsyncMock()),
            patch.object(moderation, "publish_case", new=AsyncMock()),
        ):
            await moderation.ModerationCog.timeout.callback(cog, interaction, member, 5, "Repeated spam")

        member.timeout.assert_awaited_once()
        duration, = member.timeout.await_args.args
        self.assertEqual(duration, timedelta(minutes=5))
        self.assertIn("case #8", member.timeout.await_args.kwargs["reason"].lower())
        interaction.followup.send.assert_awaited_once()
        self.assertTrue(interaction.followup.send.await_args.kwargs["ephemeral"])

 
    async def test_modhistory_is_scoped_to_the_current_guild_and_member(self):
        interaction = make_interaction()
        member = SimpleNamespace(id=20, guild=interaction.guild)
        row = {
            "case_id": 5,
            "action": "warn",
            "reason": "Repeated spam",
            "moderator_user_id": 10,
            "status": "completed",
            "created_at": 123,
            "duration_seconds": None,
            "expires_at": None,
            "metadata_json": "{}",
        }
        cog = moderation.ModerationCog(SimpleNamespace())
        with patch.object(moderation.db, "fetchall", new=AsyncMock(return_value=[row])) as fetchall:
            await moderation.ModerationCog.modhistory.callback(cog, interaction, member)
        self.assertIn("WHERE guild_id=? AND target_user_id=?", fetchall.await_args.args[0])
        self.assertEqual(fetchall.await_args.args[1], (123, 20))
        interaction.response.defer.assert_awaited_once()
        interaction.followup.send.assert_awaited_once()
        self.assertTrue(interaction.followup.send.await_args.kwargs["ephemeral"])


    async def test_modlogs_is_scoped_to_the_current_guild(self):
        interaction = make_interaction()
        row = {
            "case_id": 6,
            "action": "purge",
            "target_user_id": None,
            "target_name": "",
            "reason": "Spam cleanup",
            "moderator_user_id": 10,
            "status": "completed",
            "created_at": 123,
            "metadata_json": json.dumps({"deleted_count": 4, "channel_id": 456}),
        }
        cog = moderation.ModerationCog(SimpleNamespace())
        with patch.object(moderation.db, "fetchall", new=AsyncMock(return_value=[row])) as fetchall:
            await moderation.ModerationCog.modlogs.callback(cog, interaction)
        self.assertIn("WHERE guild_id=?", fetchall.await_args.args[0])
        self.assertEqual(fetchall.await_args.args[1], (123,))
        self.assertIn("LIMIT 15", fetchall.await_args.args[0])
        interaction.response.defer.assert_awaited_once()
        interaction.followup.send.assert_awaited_once()
        self.assertTrue(interaction.followup.send.await_args.kwargs["ephemeral"])
        embed = interaction.followup.send.await_args.kwargs["embed"]
        self.assertIn("<#456>", embed.fields[0].value)


    async def test_case_finalization_failure_does_not_misreport_successful_discord_action(self):
        async def operation(_reason):
            return "Discord action succeeded"

        with (
            patch.object(moderation.db, "insert_id", new=AsyncMock(return_value=43)),
            patch.object(moderation.db, "execute", new=AsyncMock(side_effect=RuntimeError("database busy"))),
        ):
            with self.assertLogs("ashen.moderation", level="ERROR"):
                case_id, result = await moderation.execute_case(
                    guild_id=123,
                    target=None,
                    moderator=SimpleNamespace(id=10),
                    action="purge",
                    reason="cleanup",
                    operation=operation,
                )
        self.assertEqual(case_id, 43)
        self.assertEqual(result, "Discord action succeeded")

 
    def test_discord_and_website_help_references_include_moderation_commands(self):
        root = Path(__file__).resolve().parents[1]
        website = (root / "website" / "commands.html").read_text(encoding="utf-8")
        readme = (root / "README.md").read_text(encoding="utf-8")
        command_source = (root / "bot" / "commands.py").read_text(encoding="utf-8")
        moderation_guide = (root / "docs" / "MODERATION.md").read_text(encoding="utf-8")
        for command in ("/warn", "/timeout", "/untimeout", "/kick", "/ban", "/unban", "/purge", "/slowmode", "/modhistory", "/modlogs", "/modlogchannel"):
            self.assertIn(command, website)
            self.assertIn(command, readme)
            self.assertIn(command, command_source)
            self.assertIn(command, moderation_guide)
        self.assertIn("retention", moderation_guide.lower())


    def test_moderation_cog_registers_all_public_commands(self):
        names = {command.name for command in moderation.ModerationCog.__cog_app_commands__}
        self.assertTrue({
            "warn", "timeout", "untimeout", "kick", "ban", "unban", "modlogchannel",
            "purge", "slowmode", "modhistory", "modlogs",
        }.issubset(names))


    async def test_publish_case_sends_a_non_ping_audit_embed_to_configured_channel(self):
        channel = MagicMock(spec=moderation.discord.TextChannel)
        channel.permissions_for.return_value = SimpleNamespace(
            view_channel=True,
            send_messages=True,
            embed_links=True,
        )
        channel.send = AsyncMock()
        guild = SimpleNamespace(
            id=123,
            me=SimpleNamespace(id=777),
            get_channel=MagicMock(return_value=channel),
            fetch_channel=AsyncMock(),
        )
        with patch.object(
            moderation.db,
            "fetchone",
            new=AsyncMock(return_value={"log_channel_id": 456}),
        ):
            published = await moderation.publish_case(
                guild,
                case_id=19,
                action="ban",
                target=SimpleNamespace(id=20),
                moderator=SimpleNamespace(id=10),
                reason="@everyone repeated spam",
                status="completed",
            )
        self.assertTrue(published)
        channel.send.assert_awaited_once()
        embed = channel.send.await_args.kwargs["embed"]
        self.assertIn("case #19", embed.title.lower())
        self.assertEqual(channel.send.await_args.kwargs["allowed_mentions"], moderation.discord.AllowedMentions.none())

    async def test_publish_case_skips_when_no_log_channel_or_bot_permissions(self):
        guild = SimpleNamespace(id=123, me=SimpleNamespace(id=777), get_channel=MagicMock())
        with patch.object(moderation.db, "fetchone", new=AsyncMock(return_value=None)):
            published = await moderation.publish_case(
                guild,
                case_id=20,
                action="warn",
                target=None,
                moderator=SimpleNamespace(id=10),
                reason="reason",
                status="completed",
            )
        self.assertFalse(published)
        guild.get_channel.assert_not_called()

        channel = MagicMock(spec=moderation.discord.TextChannel)
        channel.permissions_for.return_value = SimpleNamespace(
            view_channel=True,
            send_messages=False,
            embed_links=True,
        )
        channel.send = AsyncMock()
        guild.get_channel.return_value = channel
        with patch.object(
            moderation.db,
            "fetchone",
            new=AsyncMock(return_value={"log_channel_id": 456}),
        ):
            published = await moderation.publish_case(
                guild,
                case_id=21,
                action="warn",
                target=None,
                moderator=SimpleNamespace(id=10),
                reason="reason",
                status="completed",
            )
        self.assertFalse(published)
        channel.send.assert_not_awaited()

    async def test_modlogchannel_sets_and_disables_guild_configuration(self):
        interaction = make_interaction()
        channel = MagicMock(spec=moderation.discord.TextChannel)
        channel.id = 456
        channel.guild = interaction.guild
        channel.mention = "<#456>"
        channel.permissions_for.return_value = SimpleNamespace(
            view_channel=True,
            send_messages=True,
            embed_links=True,
        )
        cog = moderation.ModerationCog(SimpleNamespace())
        with patch.object(moderation.db, "execute", new=AsyncMock()) as execute:
            await moderation.ModerationCog.modlogchannel.callback(cog, interaction, channel)
        self.assertIn("INSERT INTO moderation_settings", execute.await_args.args[0])
        self.assertEqual(execute.await_args.args[1][:3], (123, 456, 10))
        self.assertTrue(interaction.response.send_message.await_args.kwargs["ephemeral"])

        interaction = make_interaction()
        with patch.object(moderation.db, "execute", new=AsyncMock()) as execute:
            await moderation.ModerationCog.modlogchannel.callback(cog, interaction, None)
        self.assertIn("DELETE FROM moderation_settings", execute.await_args.args[0])
        self.assertEqual(execute.await_args.args[1], (123,))



if __name__ == "__main__":
    unittest.main()
