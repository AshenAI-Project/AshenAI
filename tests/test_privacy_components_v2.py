import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord

from bot.privacy_cog import PrivacyView


class PrivacyComponentsV2Tests(unittest.IsolatedAsyncioTestCase):
    def test_privacy_panel_uses_a_v2_container_and_action_row(self):
        view = PrivacyView(123, bot=object(), content="### Privacy Center")
        self.assertIsInstance(view, discord.ui.LayoutView)
        self.assertIsInstance(view.children[0], discord.ui.Container)
        self.assertIsInstance(view.children[1], discord.ui.ActionRow)
        self.assertEqual(
            [item.label for item in view.children[1].children],
            ["Export Data", "Delete All Data", "Cancel"],
        )

    async def test_cancel_replaces_card_without_legacy_content(self):
        view = PrivacyView(123, bot=object())
        action_row = view.children[1]
        cancel_button = action_row.children[2]
        interaction = SimpleNamespace(
            response=SimpleNamespace(edit_message=AsyncMock())
        )

        await cancel_button.callback(interaction, cancel_button)

        interaction.response.edit_message.assert_awaited_once()
        kwargs = interaction.response.edit_message.await_args.kwargs
        self.assertNotIn("content", kwargs)
        cancelled_view = kwargs["view"]
        self.assertIsInstance(cancelled_view, discord.ui.LayoutView)
        self.assertIsInstance(cancelled_view.children[0], discord.ui.Container)
        self.assertIn(
            "Privacy center cancelled.",
            cancelled_view.children[0].children[0].content,
        )


if __name__ == "__main__":
    unittest.main()
