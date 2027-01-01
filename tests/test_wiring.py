"""Wiring tests: every Python file compiles, every extension loads, commands register.

These catch the two failure modes that cost us the most time so far — a module that
fails to import (so it silently never loads) and a cog that exists but is never wired
into main.py. No Discord connection and no network needed.

Run: python -m unittest discover -s tests -v
"""

import asyncio
import base64
import os
import py_compile
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_tmp = tempfile.mkdtemp()
os.environ["DB_PATH"] = os.path.join(_tmp, "testwiring.db")
os.environ["MASTER_KEY"] = base64.b64encode(os.urandom(32)).decode()

import discord  # noqa: E402
from discord.ext import commands  # noqa: E402

from core import db  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Every extension main.py loads. Kept in one place so the list cannot drift
# from setup_hook without this test noticing.
EXTENSIONS = [
    "bot.commands",
    "bot.moderation",
    "bot.community",
    "bot.games",
    "bot.quiz",
    "bot.code_helper",
    "bot.memory_center",
    "bot.privacy",
    "bot.nekos",
    "bot.media",
]

# Commands that must be reachable for the README's feature list to be true.
REQUIRED_COMMANDS = {
    "settings",
    "chat",
    "ask",
    "reset",
    "compare",
    "insights",
    "usage",
    "privacy",
    "server",
    "mod",
    "memory",
    "quiz",
    "imagine",
    "speak",
}


def _python_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [
            d for d in dirnames if d not in {"data", "backups", ".git", "__pycache__"}
        ]
        for name in filenames:
            if name.endswith(".py"):
                yield os.path.join(dirpath, name)


class CompileTests(unittest.TestCase):
    def test_every_python_file_compiles(self):
        """A syntax error anywhere means the module can never be imported."""
        failures = []
        for path in sorted(_python_files()):
            try:
                py_compile.compile(path, doraise=True)
            except py_compile.PyCompileError as exc:
                failures.append(str(exc))
        self.assertEqual(
            failures, [], "files that do not compile:\n" + "\n".join(failures)
        )


class ExtensionTests(unittest.TestCase):
    def test_every_extension_loads(self):
        async def run():
            bot = commands.Bot(command_prefix="!", intents=discord.Intents.default())
            problems = []
            for ext in EXTENSIONS:
                try:
                    await bot.load_extension(ext)
                except Exception as exc:  # noqa: BLE001 - report, do not hide
                    problems.append(f"{ext}: {type(exc).__name__}: {exc}")
            return bot, problems

        bot, problems = asyncio.run(run())
        self.assertEqual(
            problems, [], "extensions that failed to load:\n" + "\n".join(problems)
        )
        self.assertGreaterEqual(len(bot.tree.get_commands()), 34)

    def test_ask_controls_and_settings_own_voice_and_identity(self):
        async def run():
            bot = commands.Bot(command_prefix="!", intents=discord.Intents.default())
            for ext in EXTENSIONS:
                await bot.load_extension(ext)
            return bot.tree.get_commands()

        roots = asyncio.run(run())
        root_names = {command.name for command in roots}
        self.assertIn("ask", root_names)
        self.assertIn("chat", root_names)
        self.assertIn("reset", root_names)
        self.assertIn("compare", root_names)
        reset = next(command for command in roots if command.name == "reset")
        compare = next(command for command in roots if command.name == "compare")
        self.assertEqual(reset.parameters, [])
        self.assertEqual(
            {parameter.name for parameter in compare.parameters},
            {"question", "other_model", "other_provider"},
        )
        self.assertNotIn("voice", root_names)
        settings = next(command for command in roots if command.name == "settings")
        settings_names = {command.name for command in settings.commands}
        self.assertIn("voice", settings_names)
        self.assertIn("identity", settings_names)
        identity_command = next(command for command in settings.commands if command.name == "identity")
        self.assertTrue({"identity", "custom_name", "custom_text"}.issubset(
            {parameter.name for parameter in identity_command.parameters}
        ))

        from bot.commands import AskCompareModal, AskControlsView, AskOptionsView, AskPanelView
        panel = AskPanelView(None, 12345)
        controls = AskControlsView(None, 12345)
        options = AskOptionsView(None, 12345)
        self.assertEqual(
            {item.custom_id for item in panel.children},
            {"ashen:ask:controls", "ashen:ask:options"},
        )
        self.assertEqual(
            {item.custom_id for item in controls.children},
            {"ashen:ask:reset", "ashen:ask:controls:back"},
        )
        self.assertEqual(
            {item.custom_id for item in options.children},
            {"ashen:ask:compare", "ashen:ask:options:back"},
        )
        self.assertEqual(len(AskCompareModal(None, 12345).children), 3)

    def test_settings_group_replaces_connection_and_account_shortcuts(self):
        from bot.commands import AshenCog

        names = {command.name for command in AshenCog.settings.commands}
        self.assertTrue({
            "panel", "consent", "keys", "provider", "model", "revoke",
            "personality", "profile", "personalize", "style", "language", "retention", "budget", "starter", "mode", "voice", "identity",
        }.issubset(names))
        personality_names = {command.name for command in AshenCog.personality_group.commands}
        self.assertEqual(personality_names, {"set", "build", "list"})
        profile_names = {command.name for command in AshenCog.profile.commands}
        self.assertEqual(profile_names, {"create", "list", "use"})

    def test_memory_center_replaces_standalone_note_and_reminder_commands(self):
        async def run():
            bot = commands.Bot(command_prefix="!", intents=discord.Intents.default())
            for ext in EXTENSIONS:
                await bot.load_extension(ext)
            return {command.name for command in bot.tree.get_commands()}

        names = asyncio.run(run())
        self.assertIn("memory", names)
        self.assertNotIn("remember", names)
        self.assertNotIn("notes", names)
        self.assertNotIn("remind", names)
        self.assertNotIn("reminders", names)

    def test_memory_center_has_private_note_and_reminder_actions(self):
        from bot.memory_center import MemoryCenterView, parse_days

        view = MemoryCenterView(12345)
        custom_ids = {item.custom_id for item in view.children}
        self.assertEqual(
            custom_ids,
            {
                "ashen:memory:save-note",
                "ashen:memory:view-notes",
                "ashen:memory:add-reminder",
                "ashen:memory:view-reminders",
            },
        )
        self.assertEqual(parse_days("30", minimum=1, maximum=365), 30)
        self.assertIsNone(parse_days("0", minimum=1, maximum=365))
        self.assertIsNone(parse_days("366", minimum=1, maximum=365))
        self.assertIsNone(parse_days("not-a-number", minimum=1, maximum=365))

    def test_retired_serversetup_is_replaced_by_server_center(self):
        async def run():
            bot = commands.Bot(command_prefix="!", intents=discord.Intents.default())
            for ext in EXTENSIONS:
                await bot.load_extension(ext)
            return {command.name for command in bot.tree.get_commands()}

        names = asyncio.run(run())
        self.assertIn("server", names)
        self.assertNotIn("serversetup", names)
        self.assertNotIn("consent", names)
        self.assertNotIn("keys", names)
        self.assertNotIn("provider", names)
        self.assertNotIn("model", names)
        self.assertNotIn("revoke", names)
        self.assertNotIn("personality", names)
        self.assertNotIn("retention", names)
        self.assertNotIn("budget", names)
        self.assertNotIn("starter", names)
        self.assertNotIn("mode", names)
        self.assertNotIn("style", names)
        self.assertNotIn("language", names)
        self.assertNotIn("personalize", names)
        self.assertNotIn("profile", names)
        self.assertNotIn("build-personality", names)
        self.assertNotIn("list-personalities", names)
        self.assertNotIn("allowhere", names)
        self.assertNotIn("allowanywhere", names)
        self.assertNotIn("autothread", names)
        self.assertNotIn("keyguard", names)
        self.assertNotIn("lore", names)
        self.assertNotIn("channelpersona", names)
        self.assertNotIn("qotd", names)

    def test_character_moderation_is_nested_under_character(self):
        async def run():
            bot = commands.Bot(command_prefix="!", intents=discord.Intents.default())
            for ext in EXTENSIONS:
                await bot.load_extension(ext)
            return {command.name: command for command in bot.tree.get_commands()}

        roots = asyncio.run(run())
        character = roots["character"]
        self.assertNotIn("charmod", roots)
        moderation = next(command for command in character.commands if command.name == "moderation")
        self.assertEqual({command.name for command in moderation.commands}, {"list", "approve", "remove"})

    def test_server_center_has_guided_setup_button(self):
        from bot.server_center import GuidedSetupButton, ServerCenterView

        view = ServerCenterView()
        button = next(item for item in view.children if isinstance(item, GuidedSetupButton))
        self.assertEqual(button.custom_id, "ashen:server-center:guided-setup")

    def test_profile_group_exposes_expected_subcommands(self):
        async def run():
            bot = commands.Bot(command_prefix="!", intents=discord.Intents.default())
            for ext in EXTENSIONS:
                await bot.load_extension(ext)
            settings = next(c for c in bot.tree.get_commands() if c.name == "settings")
            profile = next(c for c in settings.commands if c.name == "profile")
            return {command.name for command in profile.commands}

        names = asyncio.run(run())
        self.assertEqual(names, {"list", "use", "create"})

    def test_required_commands_are_registered(self):
        async def run():
            bot = commands.Bot(command_prefix="!", intents=discord.Intents.default())
            for ext in EXTENSIONS:
                await bot.load_extension(ext)
            return {c.name for c in bot.tree.get_commands()}

        names = asyncio.run(run())
        missing = sorted(REQUIRED_COMMANDS - names)
        self.assertEqual(
            missing,
            [],
            f"commands promised in the README but not registered: {missing}",
        )


class ModalTests(unittest.TestCase):
    """Every modal in the bot must actually render its input boxes.

    discord.py collects modal children from class attributes, or from add_item()
    when they are built in __init__. Assigning a TextInput in __init__ without
    calling add_item produces a modal with no inputs — it looks fine in tests and
    fails only when a real user opens it.
    """

    def test_all_modals_have_children(self):
        from bot.code_helper_cog import (
            ExplainErrorModal,
            RegexModal,
            ReviewModal,
            SQLModal,
        )
        from bot.commands import CustomIdentityModal, FeedbackModal, SetupModal
        from bot.community import WizardLoreModal
        from bot.personality_cog import PersonalityBuilderModal

        modals = {
            "SetupModal": SetupModal(None, "openai"),
            "CustomIdentityModal": CustomIdentityModal(None, 123),
            "FeedbackModal": FeedbackModal(),
            "WizardLoreModal": WizardLoreModal(None),
            "PersonalityBuilderModal": PersonalityBuilderModal(),
            "ExplainErrorModal": ExplainErrorModal(),
            "ReviewModal": ReviewModal(),
            "RegexModal": RegexModal(),
            "SQLModal": SQLModal(),
        }
        empty = [name for name, modal in modals.items() if not modal.children]
        self.assertEqual(empty, [], f"modals that would open empty: {empty}")

    def test_text_inputs_use_supported_styles_only(self):
        """discord.TextStyle only has short and paragraph — anything else raises."""
        from bot.code_helper_cog import SQLModal

        modal = SQLModal()
        for item in modal.children:
            self.assertIn(item.style.name, ("short", "paragraph"))


class PersonalityModalTests(unittest.TestCase):
    def test_modal_has_its_five_fields(self):
        """discord.py only collects class-level fields; __init__ assignment opens an empty modal."""
        from bot.personality_cog import PersonalityBuilderModal

        modal = PersonalityBuilderModal()
        # Field order and sizes identify the five inputs without touching the
        # deprecated TextInput.label property.
        self.assertEqual(
            [(f.max_length, f.required) for f in modal.children],
            [(50, True), (80, False), (120, False), (80, False), (120, False)],
        )
        self.assertEqual(modal.title, "Build Your Personality")

    def test_preview_truncates_at_200_chars(self):
        from bot.personality_cog import preview

        self.assertEqual(preview("short"), "short")
        self.assertEqual(len(preview("x" * 500)), 203)
        self.assertTrue(preview("x" * 500).endswith("..."))


class PersonalitySubmitTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await db.init()

    async def asyncTearDown(self):
        db.close()

    async def test_submit_saves_a_personality_for_that_user(self):
        from types import SimpleNamespace

        from bot.personality_cog import PersonalityBuilderModal

        class FakeResponse:
            def __init__(self):
                self.message = None

            async def send_message(self, content, ephemeral=False):
                self.message = (content, ephemeral)

        modal = PersonalityBuilderModal()
        if not hasattr(modal.name, "_value"):
            self.skipTest("discord.py TextInput internals changed")
        modal.name._value = "Coach"
        modal.tone._value = "warm and direct"
        modal.topics._value = ""
        modal.length._value = ""
        modal.do_not._value = ""

        interaction = SimpleNamespace(
            user=SimpleNamespace(id=4242), response=FakeResponse()
        )
        await modal.on_submit(interaction)

        rows = await db.fetchall(
            "SELECT name, custom_prompt FROM user_personalities WHERE user_id=?",
            (4242,),
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "Coach")
        self.assertIn("Tone: warm and direct", rows[0]["custom_prompt"])
        self.assertTrue(interaction.response.message[0].startswith(" **Coach**"))

    async def test_personalities_are_per_user(self):
        for uid, name in ((1, "Mine"), (2, "Theirs")):
            await db.execute(
                "INSERT OR REPLACE INTO user_personalities"
                "(user_id, name, personality, custom_prompt, created_at) VALUES(?,?,?,?,?)",
                (uid, name, "p", "p", 1700000000),
            )
        rows = await db.fetchall(
            "SELECT name FROM user_personalities WHERE user_id=?", (1,)
        )
        self.assertEqual([r["name"] for r in rows], ["Mine"])


class PersonalityTableTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await db.init()

    async def asyncTearDown(self):
        db.close()

    async def test_save_and_list_personalities(self):
        await db.execute(
            "INSERT OR REPLACE INTO user_personalities"
            "(user_id, name, personality, custom_prompt, created_at) VALUES(?,?,?,?,?)",
            (111, "Coach", "You are a coach.", "You are a coach.", 1700000000),
        )
        rows = await db.fetchall(
            "SELECT name, created_at FROM user_personalities WHERE user_id=?", (111,)
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "Coach")


if __name__ == "__main__":
    unittest.main()
