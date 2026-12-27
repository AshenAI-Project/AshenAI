"""Private command center for personal notes and recurring reminders."""

from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands

from core import db
from bot import reminders

BRAND_ORANGE = 0xE8590C


def parse_days(value: str, *, minimum: int, maximum: int) -> int | None:
    """Parse a bounded whole-day interval from modal input."""
    try:
        days = int(value.strip())
    except (TypeError, ValueError):
        return None
    return days if minimum <= days <= maximum else None


async def purge_expired_notes(now: int | None = None) -> int:
    """Delete notes whose requested keep-until timestamp has passed."""
    timestamp = int(now if now is not None else time.time())
    return await db.execute(
        "DELETE FROM notes WHERE created_at<?",
        (timestamp,),
    )


def _safe_text(value: str, limit: int = 180) -> str:
    text = discord.utils.escape_markdown(str(value or "").strip())
    text = discord.utils.escape_mentions(text)
    return text[:limit] + ("…" if len(text) > limit else "")


class AddNoteModal(discord.ui.Modal, title="Save a personal note"):
    def __init__(self, owner_id: int) -> None:
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.note_text = discord.ui.TextInput(
            label="Note",
            placeholder="Write something you want AshenAI to keep",
            style=discord.TextStyle.paragraph,
            min_length=1,
            max_length=500,
            required=True,
        )
        self.keep_days = discord.ui.TextInput(
            label="Keep for how many days? (1-3650)",
            default="30",
            min_length=1,
            max_length=4,
            required=True,
        )
        self.add_item(self.note_text)
        self.add_item(self.keep_days)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This note form belongs to another user.", ephemeral=True)
            return
        days = parse_days(self.keep_days.value, minimum=1, maximum=3650)
        if days is None:
            await interaction.response.send_message("Enter a whole number from 1 to 3650 days.", ephemeral=True)
            return
        expires_at = int(time.time()) + days * 86400
        await db.execute(
            "INSERT OR REPLACE INTO notes(user_id, text, created_at) VALUES(?,?,?)",
            (interaction.user.id, self.note_text.value.strip(), expires_at),
        )
        await interaction.response.send_message(f"Your note was saved for {days} day(s).", ephemeral=True)


class AddReminderModal(discord.ui.Modal, title="Create a recurring reminder"):
    def __init__(self, owner_id: int) -> None:
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.front = discord.ui.TextInput(
            label="Reminder",
            placeholder="What should AshenAI remind you about?",
            min_length=1,
            max_length=100,
            required=True,
        )
        self.back = discord.ui.TextInput(
            label="Details (optional)",
            style=discord.TextStyle.paragraph,
            max_length=500,
            required=False,
        )
        self.days = discord.ui.TextInput(
            label="Repeat interval in days (1-365)",
            default="7",
            min_length=1,
            max_length=3,
            required=True,
        )
        self.add_item(self.front)
        self.add_item(self.back)
        self.add_item(self.days)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This reminder form belongs to another user.", ephemeral=True)
            return
        days = parse_days(self.days.value, minimum=1, maximum=365)
        if days is None:
            await interaction.response.send_message("Enter a whole number from 1 to 365 days.", ephemeral=True)
            return
        title = self.front.value.strip()
        if not title:
            await interaction.response.send_message("Enter a reminder title.", ephemeral=True)
            return
        due_at = int(time.time()) + days * 86400
        await reminders.add_reminder(
            interaction.user.id,
            title,
            self.back.value.strip() or None,
            due_at,
            days,
        )
        await interaction.response.send_message(
            f"Reminder saved. It is due in {days} day(s) and repeats at that interval.",
            ephemeral=True,
        )


class MemoryCenterView(discord.ui.View):
    def __init__(self, owner_id: int) -> None:
        super().__init__(timeout=300)
        self.owner_id = owner_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "This private memory center belongs to another user.",
                ephemeral=True,
            )
            return False
        return True

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True

    @discord.ui.button(label="Save note", style=discord.ButtonStyle.primary, custom_id="ashen:memory:save-note")
    async def save_note(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(AddNoteModal(self.owner_id))

    @discord.ui.button(label="View notes", style=discord.ButtonStyle.secondary, custom_id="ashen:memory:view-notes")
    async def view_notes(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        rows = await db.fetchall(
            "SELECT text, created_at FROM notes WHERE user_id=? ORDER BY created_at DESC",
            (self.owner_id,),
        )
        if not rows:
            await interaction.response.send_message("You have no saved notes yet.", ephemeral=True)
            return
        lines = ["### Your saved notes"]
        for row in rows[:10]:
            keep_until = time.strftime("%Y-%m-%d", time.gmtime(row["created_at"]))
            lines.append(f"• {_safe_text(row['text'])} — kept until {keep_until}")
        if len(rows) > 10:
            lines.append(f"…and {len(rows) - 10} more note(s).")
        embed = discord.Embed(
            title="AshenAI · Your notes",
            description="\n".join(lines)[:3900],
            color=BRAND_ORANGE,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Create reminder", style=discord.ButtonStyle.primary, custom_id="ashen:memory:add-reminder")
    async def add_reminder(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(AddReminderModal(self.owner_id))

    @discord.ui.button(label="View reminders", style=discord.ButtonStyle.secondary, custom_id="ashen:memory:view-reminders")
    async def view_reminders(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        rows = await reminders.list_reminders(self.owner_id)
        if not rows:
            await interaction.response.send_message("You have no active reminders yet.", ephemeral=True)
            return
        lines = ["### Your recurring reminders"]
        for row in rows[:10]:
            due = time.strftime("%Y-%m-%d", time.gmtime(row["next_due"]))
            detail = f" — {_safe_text(row['back'], 140)}" if row["back"] else ""
            lines.append(f"• **{_safe_text(row['front'], 100)}** — due {due}{detail}")
        if len(rows) > 10:
            lines.append(f"…and {len(rows) - 10} more reminder(s).")
        embed = discord.Embed(
            title="AshenAI · Your reminders",
            description="\n".join(lines)[:3900],
            color=BRAND_ORANGE,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


class MemoryCenterCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="memory", description="Save and review your personal notes and reminders")
    async def memory(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(
            title="AshenAI · Memory Center",
            description=(
                "Keep personal notes and recurring reminders in one private place. "
                "Notes are retained for the period you choose; reminders are delivered by DM.\n\n"
                "Use /privacy for account data, export and deletion controls."
            ),
            color=BRAND_ORANGE,
        )
        await interaction.response.send_message(
            embed=embed,
            view=MemoryCenterView(interaction.user.id),
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MemoryCenterCog(bot))
