"""Slash registration, prompt deferral, error replies, shutdown."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import discord

from bot.commands import AshenCog


class ProviderReliabilityTests(unittest.TestCase):
    def test_provider_defers_before_database_and_oauth_work(self):
        events = []
        send = AsyncMock()

        async def defer(**kwargs):
            events.append(("defer", kwargs))

        async def fetchone(sql, params=None):
            events.append(("db", sql))

        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=defer, send_message=AsyncMock()),
            followup=SimpleNamespace(send=send),
        )
        cog = object.__new__(AshenCog)
        cog.bot = object()
        with (
            patch("bot.commands.db.execute", AsyncMock()) as execute,
            patch("bot.commands.db.fetchone", AsyncMock(side_effect=fetchone)),
        ):
            asyncio.run(
                AshenCog.provider_cmd.callback(
                    cog, interaction, SimpleNamespace(value="openai")
                )
            )

        self.assertEqual(events[0][0], "defer")
        self.assertEqual(events[0][1], {"ephemeral": True})
        self.assertTrue(any(kind == "db" for kind, _ in events))
        self.assertTrue(execute.await_count >= 1)
        send.assert_awaited_once()
        self.assertTrue(send.await_args.kwargs["ephemeral"])


class UsageReliabilityTests(unittest.TestCase):
    def test_usage_defers_before_database_and_uses_followup(self):
        events = []
        send = AsyncMock()

        async def defer(**kwargs):
            events.append(("defer", kwargs))

        async def today(uid):
            events.append(("today", uid))
            return 0, 0

        async def fetchall(sql, params=None):
            events.append(("db", sql))
            return []

        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=defer, send_message=AsyncMock()),
            followup=SimpleNamespace(send=send),
        )
        cog = object.__new__(AshenCog)
        with (
            patch("bot.commands.limits.today", AsyncMock(side_effect=today)),
            patch("bot.commands.db.fetchall", AsyncMock(side_effect=fetchall)),
        ):
            asyncio.run(AshenCog.usage_cmd.callback(cog, interaction))

        self.assertEqual(events[0], ("defer", {"ephemeral": True, "thinking": True}))
        self.assertGreaterEqual(len(events), 3)
        send.assert_awaited_once()
        self.assertTrue(send.await_args.kwargs["ephemeral"])
        view = send.await_args.kwargs["view"]
        self.assertIsInstance(view, discord.ui.LayoutView)
        text = view.children[0].children[0].content
        self.assertIn("### 📊 Your AI Usage", text)

    def test_usage_shows_starter_line_when_starter_is_on(self):
        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
            followup=SimpleNamespace(send=send),
        )
        cog = object.__new__(AshenCog)
        st = {
            "user_used": 3,
            "user_limit": 10,
            "user_left": 7,
            "global_used": 40,
            "global_limit": 200,
        }
        with (
            patch("bot.commands.limits.today", AsyncMock(return_value=(0, 0))),
            patch("bot.commands.db.fetchall", AsyncMock(return_value=[])),
            patch("bot.commands.starter.enabled", return_value=True),
            patch("bot.commands.starter.status", AsyncMock(return_value=st)),
        ):
            asyncio.run(AshenCog.usage_cmd.callback(cog, interaction))

        out = send.await_args.kwargs["view"].children[0].children[0].content
        self.assertIn("**Starter today:** 3/10 used • 7 left (shared 40/200)", out)


class ProviderLogoRenderingTests(unittest.TestCase):
    def test_provider_output_includes_shared_provider_label(self):
        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
            followup=SimpleNamespace(send=send),
        )
        cog = object.__new__(AshenCog)
        cog.bot = object()
        with (
            patch("bot.commands.db.fetchone", AsyncMock(return_value={"x": 1})),
            patch("bot.commands.db.execute", AsyncMock()),
            patch(
                "bot.commands.provider_branding.provider_label",
                side_effect=lambda provider: f"LOGO {provider}",
            ),
        ):
            asyncio.run(
                AshenCog.provider_cmd.callback(
                    cog, interaction, SimpleNamespace(value="openai")
                )
            )

        output = send.await_args.args[0]
        self.assertIn("LOGO openai", output)

    def test_usage_models_and_ratings_include_provider_logos(self):
        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
            followup=SimpleNamespace(send=send),
        )
        cog = object.__new__(AshenCog)

        async def fetchall(sql, params=None):
            if "FROM ratings" in sql:
                return [
                    {
                        "provider": "anthropic",
                        "model": "claude-sonnet-4-5",
                        "avg": 1.0,
                        "n": 1,
                    }
                ]
            return [
                {
                    "provider": "openai",
                    "model": "gpt-4o",
                    "n": 2,
                    "i": 10,
                    "o": 20,
                }
            ]

        with (
            patch("bot.commands.limits.today", AsyncMock(return_value=(0, 0))),
            patch("bot.commands.db.fetchall", AsyncMock(side_effect=fetchall)),
            patch(
                "bot.commands.provider_branding.provider_label",
                side_effect=lambda provider: f"LOGO {provider}",
            ),
        ):
            asyncio.run(AshenCog.usage_cmd.callback(cog, interaction))

        output = send.await_args.kwargs["view"].children[0].children[0].content
        self.assertIn("LOGO openai / gpt-4o", output)
        self.assertIn("LOGO anthropic / claude-sonnet-4-5", output)
        self.assertNotIn("`openai/gpt-4o`", output)
        self.assertNotIn("`anthropic/claude-sonnet-4-5`", output)

    def test_insights_includes_provider_logos(self):
        defer = AsyncMock()
        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=defer),
            followup=SimpleNamespace(send=send),
        )
        cog = object.__new__(AshenCog)
        summary = {
            "requests": 3,
            "ok": 3,
            "failed": 0,
            "success_rate": 100,
            "top_model": "gpt-4o",
            "busiest_hour": None,
            "tokens": 30,
            "streak": 1,
            "models": [
                {
                    "provider": "openai",
                    "model": "gpt-4o",
                    "n": 3,
                    "failed": 0,
                    "avg_ms": 100,
                }
            ],
        }
        with (
            patch(
                "bot.commands.insights.user_summary", AsyncMock(return_value=summary)
            ),
            patch("bot.commands.insights.daily_counts", AsyncMock(return_value=[])),
            patch(
                "bot.commands.provider_branding.provider_label",
                side_effect=lambda provider: f"LOGO {provider}",
            ),
        ):
            asyncio.run(AshenCog.insights_cmd.callback(cog, interaction))

        defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        payload = send.await_args.kwargs
        self.assertTrue(payload["ephemeral"])
        self.assertEqual(payload["file"].filename, "insights.gif")
        container = payload["view"].children[0]
        self.assertIn("LOGO openai / gpt-4o", container.children[1].content)

    def test_topmodels_includes_provider_logos(self):
        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock(), send_message=send),
            followup=SimpleNamespace(send=send),
        )
        cog = object.__new__(AshenCog)
        rows = [
            {
                "provider": "openai",
                "model": "gpt-4o",
                "n": 3,
                "s": 3,
                "t": 100,
            }
        ]
        with (
            patch("bot.commands.db.fetchall", AsyncMock(return_value=rows)),
            patch(
                "bot.commands.provider_branding.provider_label",
                side_effect=lambda provider: f"LOGO {provider}",
            ),
        ):
            asyncio.run(AshenCog.topmodels_cmd.callback(cog, interaction))

        output = send.await_args.kwargs["view"].children[0].children[0].content
        self.assertIn("LOGO openai / gpt-4o", output)
        self.assertNotIn("`openai/gpt-4o`", output)


class NamedPrivateCommandTests(unittest.TestCase):
    def test_settings_is_the_single_provider_configuration_entrypoint(self):
        from bot.commands import UnifiedSetupView

        self.assertFalse(hasattr(AshenCog, "setup_cmd"))
        self.assertTrue(hasattr(AshenCog, "settings_cmd"))

        async def run_settings():
            send = AsyncMock()
            interaction = SimpleNamespace(
                user=SimpleNamespace(id=42),
                response=SimpleNamespace(defer=AsyncMock()),
                followup=SimpleNamespace(send=send),
            )
            cog = object.__new__(AshenCog)
            cog.bot = object()
            with (
                patch("bot.commands.insights.record_event", AsyncMock()),
                patch(
                    "bot.commands._setup_connection_status",
                    AsyncMock(return_value={"ai": "Already set up", "image": "Not set up", "voice": "Not set up"}),
                ),
            ):
                await AshenCog.settings_cmd.callback(cog, interaction)
            view = send.await_args.kwargs["view"]
            self.assertIsInstance(view, UnifiedSetupView)
            self.assertEqual(view.mode, "overview")
            self.assertEqual(view.setup_status["ai"], "Already set up")
            self.assertTrue(send.await_args.kwargs["ephemeral"])

        asyncio.run(run_settings())

    def test_media_guidance_is_available_without_a_media_slash_command(self):
        from bot.media_center import media_embed

        description = media_embed("setup").description
        self.assertIn("`/settings panel` → **Image Generation**", description)
        self.assertIn("`/settings panel` → **Great Sage Voice**", description)
        self.assertNotIn("`/media`", description)


    def test_connected_provider_model_change_does_not_request_a_key(self):
        from bot.commands import UnifiedSetupView

        async def run(category, provider, model):
            response = SimpleNamespace(edit_message=AsyncMock(), send_modal=AsyncMock(), is_done=lambda: False)
            interaction = SimpleNamespace(
                user=SimpleNamespace(id=42),
                data={"values": [model]},
                response=response,
            )
            view = UnifiedSetupView(
                object(), 42, mode="model", category=category, provider=provider,
                credential_saved=True, selected_model=model,
            )
            if category == "ai":
                allowed = patch("bot.commands.ai_policy.model_allowed_for_user", AsyncMock(return_value=True))
            else:
                allowed = patch("bot.commands.ai_policy.media_provider_allowed_for_user", AsyncMock(return_value=True))
            with allowed, patch("bot.commands.db.execute", AsyncMock()) as execute:
                await view.on_model_select(interaction)
                self.assertTrue(execute.await_count >= 1)
            response.send_modal.assert_not_awaited()
            response.edit_message.assert_awaited_once()

        asyncio.run(run("ai", "groq", "openai/gpt-oss-20b"))
        asyncio.run(run("image", "fal", "fal-ai/flux/schnell"))


class SetupViewErrorTests(unittest.TestCase):
    def test_starter_byok_uses_components_v2_view_without_legacy_content(self):
        from bot.commands import StarterView, UnifiedSetupView

        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(send_message=send),
        )
        view = StarterView(object())
        asyncio.run(view.own_key.callback(interaction))

        send.assert_awaited_once()
        kwargs = send.await_args.kwargs
        self.assertNotIn("content", kwargs)
        self.assertIsInstance(kwargs["view"], UnifiedSetupView)
        self.assertEqual(kwargs["view"].mode, "category")
        self.assertEqual(kwargs["view"].category, "ai")
        self.assertTrue(kwargs["ephemeral"])

    def test_setup_card_falls_back_when_ephemeral_source_was_deleted(self):
        from bot.commands import _replace_setup_card, UnifiedSetupView

        source = SimpleNamespace(edit=AsyncMock(side_effect=discord.NotFound(
            response=SimpleNamespace(status=404, reason="Not Found"), message="Unknown Message"
        )))
        followup = AsyncMock()
        interaction = SimpleNamespace(
            message=source,
            followup=SimpleNamespace(send=followup),
        )
        view = UnifiedSetupView(object(), 42, mode="category", category="ai")
        asyncio.run(_replace_setup_card(interaction, view))

        source.edit.assert_awaited_once_with(view=view)
        followup.assert_awaited_once_with(view=view, ephemeral=True)


    def test_provider_picker_handles_component_errors_privately(self):
        from bot.commands import ProviderPicker

        send = AsyncMock()
        interaction = SimpleNamespace(
            response=SimpleNamespace(is_done=lambda: False, send_message=send),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        picker = ProviderPicker(None)
        with patch("bot.commands.log.exception"):
            asyncio.run(
                picker.on_error(interaction, RuntimeError("secret"), SimpleNamespace())
            )

        send.assert_awaited_once()
        args, kwargs = send.await_args
        self.assertFalse(args)
        self.assertTrue(kwargs["ephemeral"])
        self.assertIn("again", kwargs["embed"].description.lower())
        self.assertNotIn("secret", kwargs["embed"].description)


class AppCommandErrorTests(unittest.TestCase):
    def test_unanswered_interaction_gets_private_safe_reply_and_log(self):
        from main import on_app_command_error

        send = AsyncMock()
        interaction = SimpleNamespace(
            command=SimpleNamespace(name="setup"),
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(is_done=lambda: False, send_message=send),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        error = RuntimeError("secret provider body should not leak")
        with patch("main.log.exception") as log_exception:
            asyncio.run(on_app_command_error(interaction, error))

        send.assert_awaited_once()
        args, kwargs = send.await_args
        message = args[0] if args else kwargs["content"]
        self.assertTrue(kwargs["ephemeral"])
        self.assertNotIn("secret provider body", message)
        self.assertIn("try again", message.lower())
        log_exception.assert_called_once()

    def test_already_deferred_interaction_uses_ephemeral_followup(self):
        from main import on_app_command_error

        send = AsyncMock()
        interaction = SimpleNamespace(
            command=SimpleNamespace(name="usage"),
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(is_done=lambda: True, send_message=AsyncMock()),
            followup=SimpleNamespace(send=send),
        )
        with patch("main.log.exception"):
            asyncio.run(on_app_command_error(interaction, RuntimeError("x")))

        send.assert_awaited_once()
        self.assertTrue(send.await_args.kwargs["ephemeral"])


class DiscordStartupTests(unittest.TestCase):
    def test_message_content_enabled_without_extra_privileged_intents(self):
        from main import AshenBot

        bot = AshenBot()
        self.assertTrue(bot.intents.message_content)
        self.assertFalse(bot.intents.members)
        self.assertFalse(bot.intents.presences)
        self.assertIsNotNone(bot.tree.on_error)
        asyncio.run(bot.close())

    def test_on_ready_sets_custom_profile_status(self):
        import main

        bot = object.__new__(main.AshenBot)
        bot._connection = SimpleNamespace(user=None)
        change_presence = AsyncMock()
        with (
            patch.object(
                main.status_extras, "random_status_thought", return_value="I'm tired."
            ),
            patch.object(bot, "change_presence", change_presence, create=True),
        ):
            asyncio.run(main.AshenBot.on_ready(bot))

        change_presence.assert_awaited_once()
        kwargs = change_presence.await_args.kwargs
        activity = kwargs["activity"]
        self.assertIsInstance(activity, discord.CustomActivity)
        self.assertEqual(activity.name, "I'm tired.")
        self.assertEqual(activity.to_dict()["state"], "I'm tired.")

    def test_shared_nekos_client_closed_on_shutdown(self):
        import main

        bot = object.__new__(main.AshenBot)
        bot.maint_task = None
        bot.qotd_task = None
        bot.reminder_task = None
        bot.http_session = None
        bot.nekos_client = SimpleNamespace(close=AsyncMock())
        with (
            patch.object(main.db, "close"),
            patch.object(main.webhooks, "clear_webhook_cache"),
            patch("discord.ext.commands.Bot.close", AsyncMock()) as super_close,
        ):
            asyncio.run(main.AshenBot.close(bot))

        bot.nekos_client.close.assert_awaited_once()
        super_close.assert_awaited_once()

class AnswerRatingInteractionTests(unittest.IsolatedAsyncioTestCase):
    async def _run_rating(self, button_type):
        from bot import chat
        events = []
        async def save(user_id, message_id, rating):
            events.append("database")
            return ("openai", "gpt-test")
        async def defer():
            events.append("acknowledged")
        send = AsyncMock()
        interaction = SimpleNamespace(
            response=SimpleNamespace(defer=AsyncMock(side_effect=defer)),
            followup=SimpleNamespace(send=send),
        )
        with (
            patch.object(chat, "record_rating", AsyncMock(side_effect=save)),
            patch.object(chat.provider_branding, "provider_label", return_value="OpenAI"),
        ):
            await button_type(42, 987654321).callback(interaction)
        self.assertEqual(events, ["acknowledged", "database"])
        interaction.response.defer.assert_awaited_once_with()
        send.assert_awaited_once()
        self.assertTrue(send.await_args.kwargs["ephemeral"])
        self.assertIn("OpenAI / gpt-test", send.await_args.args[0])

    async def test_good_rating_acknowledges_before_database(self):
        from bot import chat
        await self._run_rating(chat.RateUpBtn)

    async def test_bad_rating_acknowledges_before_database(self):
        from bot import chat
        await self._run_rating(chat.RateDownBtn)

    async def test_missing_answer_metadata_uses_ephemeral_followup(self):
        from bot import chat
        send = AsyncMock()
        interaction = SimpleNamespace(
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=send),
        )
        with patch.object(chat, "record_rating", AsyncMock(return_value=None)):
            await chat.RateUpBtn(42, 987654321).callback(interaction)
        interaction.response.defer.assert_awaited_once_with()
        send.assert_awaited_once()
        self.assertTrue(send.await_args.kwargs["ephemeral"])
        self.assertIn("can't tell", send.await_args.args[0])

    async def test_database_failure_is_reported_without_leaking_exception(self):
        from bot import chat
        send = AsyncMock()
        interaction = SimpleNamespace(
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=send),
        )
        with (
            patch.object(chat, "record_rating", AsyncMock(side_effect=RuntimeError("private database detail"))),
            patch.object(chat.log, "exception") as log_exception,
        ):
            await chat.RateDownBtn(42, 987654321).callback(interaction)
        interaction.response.defer.assert_awaited_once_with()
        send.assert_awaited_once()
        self.assertTrue(send.await_args.kwargs["ephemeral"])
        self.assertIn("couldn't save", send.await_args.args[0])
        self.assertNotIn("private database detail", send.await_args.args[0])
        log_exception.assert_called_once_with("Failed to persist an answer rating")


class ReplyMessageGroupMetadataTests(unittest.IsolatedAsyncioTestCase):
    async def test_answer_metadata_persists_history_and_message_group(self):
        from bot.chat import record_answer_meta
        with patch("bot.chat.db.execute", AsyncMock()) as execute:
            await record_answer_meta(300, 42, "openai", "model-x", 77, [100, 200, 300])
        sql, params = execute.await_args.args
        self.assertIn("history_id", sql)
        self.assertIn("message_ids", sql)
        self.assertEqual(params[0:4], (300, 42, "openai", "model-x"))
        self.assertEqual(params[5], 77)
        import json
        self.assertEqual(json.loads(params[6]), [100, 200, 300])


class ReplaceReplyActionTests(unittest.IsolatedAsyncioTestCase):
    async def _run(self, button_type, expected_mode, expected_kwargs):
        from bot import chat
        message = SimpleNamespace(id=123, edit=AsyncMock())
        interaction = SimpleNamespace(
            client=SimpleNamespace(), message=message, user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        with (
            patch.object(chat, "resolve_replacement_messages", AsyncMock(return_value=[message])) as resolve,
            patch.object(chat, "answer", AsyncMock()) as answer,
        ):
            await button_type(42, "ch:123").callback(interaction)
        interaction.response.defer.assert_awaited_once_with()
        resolve.assert_awaited_once_with(interaction)
        answer.assert_awaited_once()
        kwargs = answer.await_args.kwargs
        self.assertIs(kwargs["replace_message"], message)
        self.assertEqual(kwargs["replace_messages"], [message])
        self.assertEqual(kwargs["edit_mode"], expected_mode)
        for key, value in expected_kwargs.items():
            self.assertEqual(kwargs[key], value)

    async def test_regenerate_targets_existing_message(self):
        from bot import chat
        await self._run(chat.RegenBtn, "regenerate", {"regenerate": True})

    async def test_shorter_targets_existing_message(self):
        from bot import chat
        await self._run(
            chat.ShorterBtn, "shorter",
            {"user_text": (
                "Rewrite the previous answer as a concise replacement. Keep the essential "
                "information, remove repetition, and keep the entire answer under 1,500 "
                "characters so it fits in one Discord message. Return only the rewritten answer."
            )},
        )



class ReplacementMessageGroupTests(unittest.IsolatedAsyncioTestCase):
    async def test_resolve_complete_answer_group_in_order(self):
        from bot import chat
        root = SimpleNamespace(id=100, author=SimpleNamespace(id=999))
        middle = SimpleNamespace(id=101, author=SimpleNamespace(id=999))
        clicked = SimpleNamespace(id=102, author=SimpleNamespace(id=999))
        clicked.channel = SimpleNamespace(fetch_message=AsyncMock(side_effect=[root, middle]))
        interaction = SimpleNamespace(
            message=clicked, user=SimpleNamespace(id=42),
            client=SimpleNamespace(user=SimpleNamespace(id=999)),
        )
        with patch.object(chat.db, "fetchone", AsyncMock(return_value={"message_ids": "[100, 101, 102]"})):
            result = await chat.resolve_replacement_messages(interaction)
        self.assertEqual([message.id for message in result], [100, 101, 102])

    async def test_resolve_group_fails_closed_when_a_chunk_is_missing(self):
        from bot import chat
        missing = discord.NotFound(
            response=SimpleNamespace(status=404, reason="Not Found"), message="missing"
        )
        clicked = SimpleNamespace(id=102, author=SimpleNamespace(id=999))
        clicked.channel = SimpleNamespace(fetch_message=AsyncMock(side_effect=missing))
        interaction = SimpleNamespace(
            message=clicked, user=SimpleNamespace(id=42),
            client=SimpleNamespace(user=SimpleNamespace(id=999)),
        )
        with patch.object(chat.db, "fetchone", AsyncMock(return_value={"message_ids": "[100, 102]"})):
            result = await chat.resolve_replacement_messages(interaction)
        self.assertEqual(result, [])

    async def test_legacy_reply_without_group_metadata_falls_back_to_clicked_message(self):
        from bot import chat
        clicked = SimpleNamespace(id=102)
        interaction = SimpleNamespace(message=clicked, user=SimpleNamespace(id=42))
        with patch.object(chat.db, "fetchone", AsyncMock(return_value=None)):
            result = await chat.resolve_replacement_messages(interaction)
        self.assertEqual(result, [clicked])

    async def test_group_rejects_message_not_authored_by_the_bot(self):
        from bot import chat
        root = SimpleNamespace(id=100, author=SimpleNamespace(id=777))
        clicked = SimpleNamespace(id=102, author=SimpleNamespace(id=999))
        clicked.channel = SimpleNamespace(fetch_message=AsyncMock(return_value=root))
        interaction = SimpleNamespace(
            message=clicked, user=SimpleNamespace(id=42),
            client=SimpleNamespace(user=SimpleNamespace(id=999)),
        )
        with patch.object(chat.db, "fetchone", AsyncMock(return_value={"message_ids": "[100, 102]"})):
            result = await chat.resolve_replacement_messages(interaction)
        self.assertEqual(result, [])


class ReplaceReplyInPlaceFlowTests(unittest.IsolatedAsyncioTestCase):
    class Message:
        def __init__(self, message_id, content):
            self.id = message_id
            self.content = content
            self.edits = []
            self.deleted = False

        async def edit(self, **kwargs):
            self.edits.append(kwargs)
            if "content" in kwargs:
                self.content = kwargs["content"]
            return self

        async def delete(self):
            self.deleted = True

    async def _run(self, edit_mode, stop_during_stream=False):
        from bot import chat

        root = self.Message(123, "Original answer that must be replaced.")
        sent = []

        async def send(content, ephemeral=False, **kwargs):
            message = self.Message(900 + len(sent), content)
            sent.append((message, ephemeral, kwargs))
            return message

        async def fake_stream(*args, **kwargs):
            if stop_during_stream:
                bot.stops[42].set()
            yield ("delta", "Updated answer in place.")
            yield ("usage", {"inputTokens": 3, "outputTokens": 4})

        bot = SimpleNamespace(
            busy=set(),
            stops={},
            sem=asyncio.Semaphore(1),
            http_session=object(),
            get_channel=lambda _channel_id: None,
        )
        setup = {
            "system": "system prompt",
            "provider": "openrouter",
            "model": "openrouter/free",
            "key": "personal-key",
            "billing_mode": "free",
            "fallbacks": [],
        }
        past = [
            {"role": "user", "content": "Original question"},
            {"role": "assistant", "content": "Original answer that must be replaced."},
        ]
        with (
            patch("bot.chat.limits.check", new=AsyncMock(return_value=None)),
            patch("bot.chat.limits.warning", new=AsyncMock(return_value=None)),
            patch("bot.chat.limits.reserve_personal_budget", new=AsyncMock(return_value=(2048, "reservation-test"))),
            patch("bot.chat.load_setup", new=AsyncMock(return_value=setup)),
            patch("bot.chat.check_starter_input"),
            patch("bot.chat.build_system", new=AsyncMock(return_value=("system prompt", False))),
            patch("bot.chat.db.fetchone", new=AsyncMock(return_value={"history_id": 77})),
            patch("bot.chat.history.context_for_assistant", new=AsyncMock(return_value=past)) as context,
            patch("bot.chat.history.replace_assistant", new=AsyncMock(return_value=True)) as replace_history,
            patch("bot.chat.load_keys", new=AsyncMock(return_value=["personal-key"])),
            patch("bot.chat.stream_chat_chain", side_effect=fake_stream),
            patch("bot.chat.record_usage_batch", new=AsyncMock()),
            patch("bot.chat.record_answer_meta", new=AsyncMock()) as record_meta,
            patch("bot.chat.StopView", return_value=object()),
            patch("bot.chat.ReplyView", return_value=object()),
        ):
            await chat.answer(
                bot,
                42,
                "dm:42",
                send,
                user_text=(
                    "Rewrite the previous answer as a concise replacement. Keep the essential "
                    "information, remove repetition, and keep the entire answer under 1,500 "
                    "characters so it fits in one Discord message. Return only the rewritten answer."
                    if edit_mode == "shorter" else None
                ),
                replace_message=root,
                replace_messages=[root],
                edit_mode=edit_mode,
            )

        self.assertEqual(sent, [], "replacement must not create any staging or public messages")
        context.assert_awaited_once()
        self.assertEqual(
            context.await_args.kwargs["include_assistant"],
            edit_mode == "shorter",
        )
        if stop_during_stream:
            self.assertEqual(root.content, "Original answer that must be replaced.")
            replace_history.assert_not_awaited()
            record_meta.assert_not_awaited()
            self.assertEqual(len(root.edits), 2)  # Stop control, restored reply controls
        else:
            self.assertIn("Updated answer in place.", root.content)
            replace_history.assert_awaited_once_with(
                42, "dm:42", 77, "Updated answer in place."
            )
            self.assertEqual(record_meta.await_args.args[0], 123)
            self.assertEqual(record_meta.await_args.args[4], 77)
            self.assertEqual(record_meta.await_args.args[5], [123])
            self.assertEqual(len(root.edits), 3)  # Stop control, replacement content, reply controls

    async def test_regenerate_edits_the_existing_public_message(self):
        await self._run("regenerate")

    async def test_shorter_edits_the_existing_public_message(self):
        await self._run("shorter")

    async def test_stop_preserves_existing_answer_and_restores_controls(self):
        await self._run("shorter", stop_during_stream=True)


if __name__ == "__main__":
    unittest.main()
