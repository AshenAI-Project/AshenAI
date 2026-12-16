"""Saved profiles: named bundles of provider, model, and personality."""

import logging
import time

import discord
from discord import app_commands
from discord.ext import commands

from core import db, icons

log = logging.getLogger("ashen.profiles")


class ProfilesCog(commands.Cog):
    """Manage named provider/model/personality profiles."""

    profile = app_commands.Group(
        name="profile", description="Create, list, and switch saved profiles"
    )

    def __init__(self, bot):
        self.bot = bot

    @profile.command(name="list", description="List your saved profiles")
    async def profile_list(self, interaction: discord.Interaction):
        rows = await db.fetchall(
            "SELECT name, provider, model, personality, created_at "
            "FROM profiles WHERE user_id=? ORDER BY name COLLATE NOCASE",
            (interaction.user.id,),
        )
        if not rows:
            await interaction.response.send_message(
                "You have no saved profiles. Create one with `/profile create`.",
                ephemeral=True,
            )
            return

        bullet = icons.custom("bullet", "•")
        lines = ["**Your profiles:**"]
        for row in rows:
            created = time.strftime("%Y-%m-%d", time.gmtime(row["created_at"]))
            lines.append(
                f"{bullet} **{row['name']}** — {row['provider']}/{row['model']} "
                f"({row['personality']}) · saved {created}"
            )
        await interaction.response.send_message("\n".join(lines), ephemeral=True)

    @profile.command(name="use", description="Switch to one of your saved profiles")
    @app_commands.describe(name="The profile to activate")
    async def profile_use(self, interaction: discord.Interaction, name: str):
        uid = interaction.user.id
        row = await db.fetchone(
            "SELECT provider, model, personality, custom_prompt FROM profiles "
            "WHERE user_id=? AND name=?",
            (uid, name.strip()),
        )
        if not row:
            await interaction.response.send_message(
                f"No profile named **{name}**. Use `/profile list` to see your profiles.",
                ephemeral=True,
            )
            return

        await db.execute(
            "INSERT INTO users(user_id, provider, model, personality, custom_prompt, created_at) "
            "VALUES(?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
            "provider=excluded.provider, model=excluded.model, "
            "personality=excluded.personality, custom_prompt=excluded.custom_prompt",
            (
                uid,
                row["provider"],
                row["model"],
                row["personality"],
                row["custom_prompt"],
                int(time.time()),
            ),
        )
        await interaction.response.send_message(
            icons.custom("refresh", "🔀")
            + f" Switched to **{name}** ({row['provider']}/{row['model']}).",
            ephemeral=True,
        )

    @profile.command(name="create", description="Save a provider, model, and personality")
    @app_commands.describe(
        name="Profile name",
        provider="Provider name",
        model="Model name",
        personality="Personality preset",
        custom_prompt="Optional custom prompt",
    )
    async def profile_create(
        self,
        interaction: discord.Interaction,
        name: app_commands.Range[str, 1, 40],
        provider: app_commands.Range[str, 1, 40],
        model: app_commands.Range[str, 1, 100],
        personality: str = "friendly",
        custom_prompt: app_commands.Range[str, 1, 1000] | None = None,
    ):
        await db.execute(
            "INSERT OR REPLACE INTO profiles(user_id, name, provider, model, "
            "personality, custom_prompt, created_at) VALUES(?,?,?,?,?,?,?)",
            (
                interaction.user.id,
                name.strip(),
                provider.strip().lower(),
                model.strip(),
                personality.strip(),
                custom_prompt.strip() if custom_prompt else None,
                int(time.time()),
            ),
        )
        await interaction.response.send_message(
            icons.custom("check_circle", "✅")
            + f" Profile **{name.strip()}** created. Use `/profile use` to activate it.",
            ephemeral=True,
        )


async def setup(bot):
    await bot.add_cog(ProfilesCog(bot))
