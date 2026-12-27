"""Regression tests for AshenAI server-join onboarding."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord

from bot.onboarding import (
    COMMANDS_URL,
    ICON_URL,
    SOCIAL_IMAGE_URL,
    SUPPORT_URL,
    WEBSITE_URL,
    ServerWelcomeView,
    build_server_welcome_embed,
    find_welcome_channel,
    send_server_welcome,
)


class OnboardingTests(unittest.TestCase):
    def _channel(self, *, send=True, embeds=True):
        channel = SimpleNamespace(
            send=AsyncMock(),
            permissions_for=lambda _member: SimpleNamespace(
                send_messages=send, embed_links=embeds
            ),
        )
        return channel

    def test_welcome_card_uses_ashenai_brand_assets_and_setup_steps(self):
        embed = build_server_welcome_embed(SimpleNamespace(name="Test Server"))
        self.assertEqual(embed.color.value, 0xE8590C)
        self.assertEqual(embed.author.icon_url, ICON_URL)
        self.assertEqual(embed.thumbnail.url, ICON_URL)
        self.assertEqual(embed.image.url, SOCIAL_IMAGE_URL)
        self.assertIn("Test Server", embed.description)
        for command in ("/help", "/settings", "/about", "/server", "/mod"):
            self.assertIn(command, embed.description)
        self.assertNotIn("/setup", embed.description)
        self.assertIsNone(embed.footer.icon_url)

    def test_welcome_view_has_working_external_links(self):
        view = ServerWelcomeView()
        links = {item.label: item.url for item in view.children}
        self.assertEqual(links["Website"], WEBSITE_URL)
        self.assertEqual(links["Commands"], COMMANDS_URL)
        self.assertEqual(links["Support"], SUPPORT_URL)
        self.assertTrue(links["Invite AshenAI"].startswith("https://discord.com/"))

    def test_system_channel_is_preferred_when_writable(self):
        system = self._channel()
        other = self._channel()
        guild = SimpleNamespace(
            system_channel=system, text_channels=[other], me=object()
        )
        self.assertIs(find_welcome_channel(guild), system)

    def test_falls_back_to_first_writable_text_channel(self):
        blocked = self._channel(send=False)
        writable = self._channel()
        guild = SimpleNamespace(
            system_channel=blocked,
            text_channels=[blocked, writable],
            me=object(),
        )
        self.assertIs(find_welcome_channel(guild), writable)

    def test_skips_when_no_channel_is_writable(self):
        blocked = self._channel(send=False)
        guild = SimpleNamespace(
            id=10, system_channel=blocked, text_channels=[blocked], me=object()
        )
        self.assertFalse(asyncio.run(send_server_welcome(guild)))
        blocked.send.assert_not_awaited()

    def test_sends_embed_and_view_to_system_channel(self):
        channel = self._channel()
        guild = SimpleNamespace(
            id=10, name="Test Server", system_channel=channel,
            text_channels=[channel], me=object()
        )
        self.assertTrue(asyncio.run(send_server_welcome(guild)))
        channel.send.assert_awaited_once()
        kwargs = channel.send.await_args.kwargs
        self.assertIsInstance(kwargs["embed"], discord.Embed)
        self.assertIsInstance(kwargs["view"], ServerWelcomeView)
        self.assertFalse(kwargs["allowed_mentions"].everyone)
        self.assertFalse(kwargs["allowed_mentions"].users)

    def test_sends_plain_text_when_embed_links_permission_is_missing(self):
        channel = self._channel(embeds=False)
        guild = SimpleNamespace(
            id=11, name="No Embed Server", system_channel=channel,
            text_channels=[channel], me=object()
        )
        self.assertTrue(asyncio.run(send_server_welcome(guild)))
        args, kwargs = channel.send.await_args
        self.assertIn("/settings", args[0])
        self.assertNotIn("/setup", args[0])
        self.assertIn(WEBSITE_URL, args[0])
        self.assertNotIn("embed", kwargs)


if __name__ == "__main__":
    unittest.main()
