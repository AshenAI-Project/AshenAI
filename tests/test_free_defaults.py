"""Free-model defaults and automatic fallback when a free model runs out."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot import chat
from core import gateway, models


class FakeContent:
    def __init__(self, lines):
        self._lines = lines

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        for line in self._lines:
            yield line.encode()


class FakeResponse:
    def __init__(self, status, lines=None, body=""):
        self.status = status
        self.content = FakeContent(lines or [])
        self._body = body

    async def text(self):
        return self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.payloads = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.payloads.append(json)
        return self.responses.pop(0)


def sse(text):
    return [
        f'data: {{"choices":[{{"delta":{{"content":"{text}"}}}}]}}\n',
        "data: [DONE]\n",
    ]


class FreeModelCatalogTests(unittest.TestCase):
    def test_openrouter_and_conditional_providers_have_free_defaults(self):
        self.assertEqual(models.default_free_model("openrouter"), "openrouter/free")
        self.assertEqual(models.default_free_model("groq"), "openai/gpt-oss-120b")
        self.assertEqual(models.default_free_model("sambanova"), "gpt-oss-120b")
        for provider in ("gemini", "cerebras", "mistral"):
            self.assertIsNone(models.default_free_model(provider), provider)

    def test_paid_only_providers_have_no_free_default(self):
        for provider in ("openai", "anthropic", "deepseek", "together", "cerebras", "mistral", "xai", "fireworks", "deepinfra", "nvidia", "huggingface", "cloudflare"):
            self.assertIsNone(models.default_free_model(provider), provider)

    def test_conditional_free_providers_are_allowlisted_but_require_attestation(self):
        for provider, model in (
            ("groq", "openai/gpt-oss-120b"),
            ("sambanova", "gpt-oss-120b"),
        ):
            self.assertIn(model, models.free_candidates(provider, model))
            self.assertTrue(models.free_tier_attestation(provider))
        self.assertEqual(models.free_candidates("gemini", "gemini-3.5-flash-lite"), [])
        self.assertFalse(models.free_tier_attestation("gemini"))

    def test_is_free_model(self):
        self.assertTrue(models.is_free_model("openrouter", "openrouter/free"))
        self.assertTrue(models.is_free_model("openrouter", "vendor/model:free"))
        self.assertIn("nvidia/nemotron-3.5-lightning:free", models.catalog("openrouter"))
        self.assertTrue(models.is_free_model("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"))
        self.assertFalse(models.is_free_model("gemini", "gemini-3.5-flash-lite"))
        self.assertFalse(models.is_free_model("cloudflare", "@cf/meta/llama-3.2-1b-instruct"))
        self.assertFalse(models.is_free_model("cloudflare", "@cf/meta/llama-3.2-3b-instruct"))
        self.assertFalse(models.is_free_model("cloudflare", "@cf/meta/llama-3.1-8b-instruct-fp8-fast"))
        self.assertTrue(models.is_free_model("groq", "openai/gpt-oss-120b"))
        self.assertTrue(models.is_free_model("sambanova", "gpt-oss-120b"))
        self.assertTrue(models.is_free_model("sambanova", "gemma-4-31B-it"))
        self.assertFalse(models.is_free_model("sambanova", "DeepSeek-R1"))
        self.assertFalse(models.is_free_model("cloudflare", "@cf/meta/llama-3.3-70b-instruct-fp8-fast"))
        self.assertFalse(models.is_free_model("openrouter", "openai/gpt-4o"))
        self.assertFalse(models.is_free_model("openai", "gpt-4o-mini"))


class ResolveProviderFreeDefaultTests(unittest.TestCase):
    def _resolve(self, row):
        with patch.object(gateway.db, "fetchone", AsyncMock(return_value=row)):
            return asyncio.run(gateway.resolve_provider(42))

    def test_provider_without_verified_free_model_uses_global_free_route(self):
        self.assertEqual(
            self._resolve({"provider": "gemini", "model": None}),
            ("openrouter", "openrouter/free"),
        )

    def test_paid_only_provider_without_model_uses_global_free(self):
        self.assertEqual(
            self._resolve({"provider": "openai", "model": None}),
            ("openrouter", "openrouter/free"),
        )

    def test_unconfirmed_conditional_provider_uses_global_free_route(self):
        self.assertEqual(
            self._resolve({"provider": "groq", "model": "openai/gpt-oss-120b"}),
            ("openrouter", "openrouter/free"),
        )

    def test_confirmed_conditional_provider_keeps_explicit_model(self):
        with (
            patch.object(gateway.db, "fetchone", AsyncMock(return_value={"provider": "groq", "model": "openai/gpt-oss-120b"})),
            patch("core.ai_policy.has_free_tier_attestation", AsyncMock(return_value=True)),
        ):
            self.assertEqual(
                asyncio.run(gateway.resolve_provider(42)),
                ("groq", "openai/gpt-oss-120b"),
            )

    def test_paid_openrouter_model_is_normalized_to_free(self):
        self.assertEqual(
            self._resolve({"provider": "openrouter", "model": "openai/gpt-4o"}),
            ("openrouter", "openrouter/free"),
        )


class GatewayFreeFallbackTests(unittest.TestCase):
    def test_free_mode_blocks_groq_when_account_tier_is_unverified(self):
        session = FakeSession(
            [
                FakeResponse(429, body="quota reached"),
                FakeResponse(200, lines=sse("hello from fallback")),
            ]
        )
        gateway.reset_health()
        with self.assertRaises(gateway.GatewayError):
            asyncio.run(
                self._collect(session, "groq", "openai/gpt-oss-120b", "test-key")
            )
        self.assertEqual(session.payloads, [])

    def test_groq_developer_tier_requires_paid_mode_opt_in(self):
        session = FakeSession([FakeResponse(200, lines=sse("paid tier hello"))])
        gateway.reset_health()
        events = asyncio.run(
            self._collect(session, "groq", "openai/gpt-oss-120b", "test-key", billing_mode="paid")
        )
        self.assertEqual(session.payloads[0]["model"], "openai/gpt-oss-120b")
        self.assertIn(("delta", "paid tier hello"), events)

    def test_openrouter_paid_model_auto_switches_to_free(self):
        session = FakeSession([FakeResponse(200, lines=sse("free hello"))])
        gateway.reset_health()
        with patch.object(gateway.config, "OPENROUTER_FREE_ONLY", True):
            events = asyncio.run(
                self._collect(session, "openrouter", "openai/gpt-4o", "test-key")
            )
        self.assertEqual(session.payloads[0]["model"], "openrouter/free")
        self.assertIn(("delta", "free hello"), events)

    @staticmethod
    async def _collect(session, provider, model, key, billing_mode="free"):
        return [
            event
            async for event in gateway.stream_chat(
                session,
                provider,
                model,
                key,
                [{"role": "user", "content": "hi"}],
                billing_mode=billing_mode,
            )
        ]


class ProviderAndSetupFreeDefaultTests(unittest.TestCase):
    def _interaction(self):
        send = AsyncMock()
        return (
            SimpleNamespace(
                user=SimpleNamespace(id=42),
                response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
                followup=SimpleNamespace(send=send),
            ),
            send,
        )

    def test_setup_modal_prefills_free_default_model(self):
        from bot.commands import SetupModal

        modal = SetupModal(None, "gemini")
        self.assertEqual(modal.model.value, "")

    def test_provider_command_requires_groq_free_tier_confirmation(self):
        from bot.commands import AshenCog

        interaction, send = self._interaction()
        cog = object.__new__(AshenCog)
        with (
            patch("bot.commands.db.execute", AsyncMock()) as execute,
            patch("bot.commands.db.fetchone", AsyncMock(return_value={"1": 1})),
        ):
            asyncio.run(
                AshenCog.provider_cmd.callback(
                    cog, interaction, SimpleNamespace(value="groq")
                )
            )
        message = send.await_args.args[0]
        self.assertIn("No model is currently authorized", message)
        inserted = execute.await_args.args[1]
        self.assertEqual(inserted[1:3], ("groq", None))

    def test_provider_without_free_model_defaults_to_openrouter_free(self):
        from bot.commands import AshenCog

        interaction, send = self._interaction()
        cog = object.__new__(AshenCog)
        with (
            patch("bot.commands.db.execute", AsyncMock()) as execute,
            patch("bot.commands.db.fetchone", AsyncMock(return_value=None)),
        ):
            asyncio.run(
                AshenCog.provider_cmd.callback(
                    cog, interaction, SimpleNamespace(value="openai")
                )
            )
        message = send.await_args.args[0]
        self.assertIn("openrouter/free", message)
        inserted = execute.await_args.args[1]
        self.assertEqual(inserted[1:3], ("openrouter", "openrouter/free"))


def _response_text(send):
    """Read plain text or recursively collect TextDisplay content from a V2 view."""
    call = send.await_args
    if call is None:
        return ""
    if call.args and isinstance(call.args[0], str):
        return call.args[0]
    parts = []

    def visit(item):
        value = getattr(item, "content", None)
        if isinstance(value, str):
            parts.append(value)
        for child in getattr(item, "children", ()):
            visit(child)

    visit(call.kwargs.get("view"))
    return "\n".join(parts)


class ModelsCommandTests(unittest.TestCase):
    def _interaction(self):
        defer = AsyncMock()
        send = AsyncMock()
        return (
            SimpleNamespace(
                user=SimpleNamespace(id=42),
                response=SimpleNamespace(defer=defer, send_message=AsyncMock()),
                followup=SimpleNamespace(send=send),
            ),
            defer,
            send,
        )

    def test_models_defers_then_shows_effective_free_selection(self):
        from bot.commands import AshenCog

        interaction, defer, send = self._interaction()
        cog = object.__new__(AshenCog)
        with (
            patch("bot.commands.gateway.resolve_provider", AsyncMock(return_value=("openrouter", "openrouter/free"))),
            patch("core.ai_policy.get_mode", AsyncMock(return_value="free")),
        ):
            asyncio.run(AshenCog.model_cmd.callback(cog, interaction, None))

        defer.assert_awaited_once()
        message = _response_text(send)
        self.assertIn("openrouter", message)
        self.assertIn("openrouter/free", message)

    def test_models_reports_lookup_failure_after_defer(self):
        from bot.commands import AshenCog

        interaction, defer, send = self._interaction()
        cog = object.__new__(AshenCog)
        with (
            patch("bot.commands.gateway.resolve_provider", AsyncMock(side_effect=RuntimeError("db busy"))),
            patch("core.ai_policy.get_mode", AsyncMock(return_value="free")),
        ):
            asyncio.run(AshenCog.model_cmd.callback(cog, interaction, None))

        defer.assert_awaited_once()
        self.assertIn("Couldn't load", _response_text(send))

    def test_model_without_argument_is_the_only_model_command(self):
        from bot.commands import AshenCog

        self.assertFalse(hasattr(AshenCog, "models_cmd"))
        self.assertFalse(hasattr(AshenCog, "set_model_cmd"))
        self.assertTrue(hasattr(AshenCog, "model_cmd"))

    def test_model_sets_requested_model_after_defer(self):
        from bot.commands import AshenCog

        interaction, defer, send = self._interaction()
        cog = object.__new__(AshenCog)
        with (
            patch("bot.commands.db.execute", AsyncMock()) as execute,
            patch(
                "bot.commands.db.fetchone",
                AsyncMock(return_value={"provider": "groq"}),
            ),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
        ):
            asyncio.run(
                AshenCog.model_cmd.callback(cog, interaction, "openai/gpt-oss-20b")
            )

        defer.assert_awaited_once()
        self.assertIn("openai/gpt-oss-20b", _response_text(send))
        self.assertIn("openai/gpt-oss-20b", execute.await_args.args[1])

    def test_model_normalizes_paid_openrouter_choice_to_free(self):
        from bot.commands import AshenCog

        interaction, _, send = self._interaction()
        cog = object.__new__(AshenCog)
        with (
            patch("bot.commands.db.execute", AsyncMock()) as execute,
            patch(
                "bot.commands.db.fetchone",
                AsyncMock(return_value={"provider": "openrouter"}),
            ),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=False)),
        ):
            asyncio.run(AshenCog.model_cmd.callback(cog, interaction, "openai/gpt-4o"))

        message = _response_text(send)
        self.assertIn("not authorized", message)
        execute.assert_not_awaited()


class SetupModelListTests(unittest.TestCase):
    def test_model_options_put_free_models_first_and_dedupe(self):
        from bot.commands import SetupModelSelectView

        options = SetupModelSelectView.model_options("openrouter")
        values = [o.value for o in options]
        self.assertEqual(values[0], "openrouter/free")
        self.assertIn("openai/gpt-4o", values)
        self.assertEqual(len(values), len(set(values)))
        self.assertLessEqual(len(options), 25)

    def test_provider_picker_shows_model_list_before_key_modal(self):
        from bot.commands import ProviderPicker, SetupModelSelectView

        send_message = AsyncMock()
        send_modal = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(send_message=send_message, send_modal=send_modal),
        )
        picker = ProviderPicker(None)
        picker.select._values = ["groq"]

        with patch("core.ai_policy.get_mode", AsyncMock(return_value="free")):
            asyncio.run(picker.on_select(interaction))

        send_modal.assert_not_awaited()
        self.assertTrue(send_message.await_args.kwargs["ephemeral"])
        view = send_message.await_args.kwargs["view"]
        self.assertIn("openai/gpt-oss-120b", [option.value for option in view.select.options])

    def test_model_selection_opens_setup_modal_with_chosen_model(self):
        from bot.commands import SetupModelSelectView

        send_modal = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(send_modal=send_modal),
        )
        view = SetupModelSelectView(None, "groq", owner_id=42)
        view.select._values = ["openai/gpt-oss-20b"]

        asyncio.run(view.on_select(interaction))

        modal = send_modal.await_args.args[0]
        self.assertEqual(modal.provider, "groq")
        self.assertEqual(modal.model.value, "openai/gpt-oss-20b")

    def test_provider_picker_shows_provider_emoji_and_custom_id_overrides(self):
        from bot.commands import ProviderPicker
        from core import provider_branding

        picker = ProviderPicker(None)
        by_value = {option.value: option for option in picker.select.options}
        # Only uploaded custom emoji are shown; missing assets have no emoji.
        self.assertTrue(all(option.emoji is None for option in picker.select.options))

        original = provider_branding.PROVIDER_BRANDING["openai"]["emoji_id"]
        provider_branding.PROVIDER_BRANDING["openai"]["emoji_id"] = 123456789
        try:
            picker = ProviderPicker(None)
        finally:
            provider_branding.PROVIDER_BRANDING["openai"]["emoji_id"] = original
        emoji = {option.value: option for option in picker.select.options}[
            "openai"
        ].emoji
        self.assertIsNotNone(emoji)
        self.assertEqual(emoji.id, 123456789)
        self.assertEqual(emoji.name, "openai")

    def test_provider_logo_assets_are_square_pngs(self):
        import struct
        from pathlib import Path

        from core import gateway as gateway_mod

        assets = Path(__file__).parent.parent / "bot" / "assets" / "provider_logos"
        for provider in gateway_mod.PROVIDERS:
            path = assets / f"{provider}.png"
            self.assertTrue(path.exists(), f"missing logo asset for {provider}")
            data = path.read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", provider)
            width, height = struct.unpack(">II", data[16:24])
            self.assertEqual(width, height, f"{provider} logo is not square")
            self.assertLess(len(data), 256 * 1024, provider)

    def test_provider_emoji_uses_runtime_created_emoji_ids(self):
        from bot.commands import _provider_emoji

        with patch(
            "bot.commands._load_runtime_provider_emojis",
            return_value={"openai": "987654321"},
        ):
            emoji = _provider_emoji("openai")
        self.assertEqual(emoji.id, 987654321)
        self.assertEqual(emoji.name, "openai")

    def test_invalid_cached_provider_emoji_id_omits_emoji(self):
        from bot.commands import _provider_emoji

        with patch(
            "bot.commands._load_runtime_provider_emojis",
            return_value={"openai": "not-a-discord-id"},
        ):
            emoji = _provider_emoji("openai")
        self.assertIsNone(emoji)

    def test_provider_label_uses_custom_id_then_plain_text(self):
        from core import provider_branding

        self.assertEqual(provider_branding.provider_label("gemini"), "gemini")
        original = provider_branding.PROVIDER_BRANDING["openai"]["emoji_id"]
        provider_branding.PROVIDER_BRANDING["openai"]["emoji_id"] = 123456789
        try:
            self.assertEqual(
                provider_branding.provider_label("openai"),
                "<:openai:123456789> openai",
            )
        finally:
            provider_branding.PROVIDER_BRANDING["openai"]["emoji_id"] = original

    def test_setup_command_defers_before_recording_event(self):
        from bot.commands import AshenCog

        defer = AsyncMock()
        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=defer),
            followup=SimpleNamespace(send=send),
        )
        cog = object.__new__(AshenCog)
        cog.bot = object()
        with patch("bot.commands.insights.record_event", AsyncMock()) as record_event:
            asyncio.run(AshenCog.setup_cmd.callback(cog, interaction))

        defer.assert_awaited_once()
        record_event.assert_awaited_once()
        sent = send.await_args.kwargs
        from bot.commands import UnifiedSetupView
        import discord
        self.assertIsInstance(sent["view"], UnifiedSetupView)
        self.assertIsInstance(sent["view"], discord.ui.LayoutView)
        self.assertTrue(sent["ephemeral"])
        self.assertEqual(len(sent["view"].children), 2)
        self.assertIn("AI Chat", sent["view"].children[0].children[0].content)

    def test_openrouter_picker_defers_before_db_lookup(self):
        from bot.commands import ProviderPicker

        defer = AsyncMock()
        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=defer, send_message=AsyncMock()),
            followup=SimpleNamespace(send=send),
        )
        picker = ProviderPicker(None)
        picker.select._values = ["openrouter"]
        with patch("bot.commands.db.fetchone", AsyncMock(return_value={"1": 1})):
            asyncio.run(picker.on_select(interaction))

        defer.assert_awaited_once()
        sent = send.await_args.kwargs
        self.assertIn("openrouter", sent["embed"].title.lower())
        self.assertIsNotNone(sent["view"])


class SharedMediaSetupTests(unittest.TestCase):
    @staticmethod
    def _descendants(items):
        for item in items:
            yield item
            yield from SharedMediaSetupTests._descendants(
                getattr(item, "children", [])
            )

    def test_only_configured_owner_sees_shared_default_toggle(self):
        import discord
        from bot.commands import UnifiedSetupView

        owner_id = 123456
        with patch("bot.commands.config.OWNER_ID", str(owner_id)):
            owner_view = UnifiedSetupView(
                object(), owner_id, mode="category", category="image"
            )
            other_view = UnifiedSetupView(
                object(), owner_id + 1, mode="category", category="image"
            )

        owner_buttons = [
            item for item in self._descendants(owner_view.children)
            if isinstance(item, discord.ui.Button)
        ]
        other_buttons = [
            item for item in self._descendants(other_view.children)
            if isinstance(item, discord.ui.Button)
        ]
        self.assertTrue(any(item.label == "Enter shared-key setup mode" for item in owner_buttons))
        self.assertTrue(any(item.label == "Revoke stored shared key" for item in owner_buttons))
        self.assertFalse(any("shared default" in item.label.lower() for item in other_buttons))

    def test_shared_default_mode_reaches_the_credential_modal(self):
        from bot.commands import UnifiedSetupView

        owner_id = 123456
        with patch("bot.commands.config.OWNER_ID", str(owner_id)):
            view = UnifiedSetupView(
                object(), owner_id, mode="category", category="voice",
                global_default=True,
            )
            modal_response = SimpleNamespace(send_modal=AsyncMock())
            interaction = SimpleNamespace(
                user=SimpleNamespace(id=owner_id),
                response=modal_response,
            )
            asyncio.run(view.on_voice_connect(interaction))
            modal = modal_response.send_modal.await_args.args[0]
            self.assertTrue(modal.global_default)
            self.assertEqual(modal.provider, "deepgram")
            self.assertEqual(modal.model, "flux-cliff-en")

class CrossProviderFallbackTests(unittest.TestCase):
    def test_paid_fallback_entry_cannot_escalate_free_chain(self):
        calls = []

        async def fake_stream(session, provider, model, keys, messages, billing_mode="free"):
            calls.append((provider, model, billing_mode))
            raise gateway.GatewayError("quota exhausted", 429)
            if False:
                yield ("delta", "unreachable")

        routes = [
            {
                "provider": "openrouter",
                "model": "openrouter/free",
                "keys": ["openrouter-key"],
                "billing_mode": "free",
            },
            {
                "provider": "sambanova",
                "model": "DeepSeek-R1",
                "keys": ["sambanova-key"],
                "billing_mode": "paid",
            },
        ]

        async def collect():
            with patch.object(gateway, "stream_chat", fake_stream):
                return [
                    event
                    async for event in gateway.stream_chat_chain(
                        object(), routes, [{"role": "user", "content": "hi"}]
                    )
                ]

        with self.assertRaises(gateway.GatewayError):
            asyncio.run(collect())
        self.assertEqual(calls, [("openrouter", "openrouter/free", "free")])

    def test_openrouter_exhaustion_is_not_a_cross_provider_fallback(self):
        setup = asyncio.run(chat.fallback_free_setup(42, "openrouter"))
        self.assertIsNone(setup)

    def test_paid_provider_falls_back_to_oauth_free_key(self):
        with (
            patch.object(chat, "has_oauth_marker", AsyncMock(return_value=True)),
            patch.object(chat, "load_oauth_key", AsyncMock(return_value="sk-or-oauth")),
        ):
            setup = asyncio.run(chat.fallback_free_setup(42, "openai"))
        self.assertEqual(setup["provider"], "openrouter")
        self.assertEqual(setup["model"], "openrouter/free")
        self.assertEqual(setup["key"], "sk-or-oauth")

    def test_provider_falls_back_to_local_openrouter_key(self):
        with (
            patch.object(chat, "has_oauth_marker", AsyncMock(return_value=False)),
            patch.object(
                chat, "load_key", AsyncMock(return_value="sk-or-local")
            ) as load_key,
        ):
            setup = asyncio.run(chat.fallback_free_setup(42, "gemini"))
        load_key.assert_awaited_once_with(42, "openrouter")
        self.assertEqual(setup["key"], "sk-or-local")

    def test_provider_falls_back_to_global_key(self):
        async def no_local_key(user_id, provider):
            raise chat.UserError("missing")

        with (
            patch.object(chat, "has_oauth_marker", AsyncMock(return_value=False)),
            patch.object(chat, "load_key", AsyncMock(side_effect=no_local_key)),
            patch.object(chat.config, "OPENROUTER_API_KEY", "sk-or-global"),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-or-global"}),
        ):
            setup = asyncio.run(chat.fallback_free_setup(42, "groq"))
        self.assertEqual(setup["key"], "sk-or-global")
