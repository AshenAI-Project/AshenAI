"""E1: Personality builder - guided form to create a custom personality.

Stores in user_personalities table so users can keep several and switch.
See guide §3: E1 Personality builder."""

import time

import discord
from discord import ui

from core import db, icons

class PersonalityBuilderModal(ui.Modal, title="Build Your Personality"):
    """Modal with short fields that assemble into a system prompt template.

    The fields MUST be class attributes: discord.py collects a modal's children
    from the class, so anything assigned inside __init__ is dropped silently and
    the modal opens empty. Five fields is Discord's hard limit.
    """

    name = ui.TextInput(label="Personality name", required=True, max_length=50)
    tone = ui.TextInput(
        label="Tone",
        required=False,
        placeholder="e.g., warm and clear",
        max_length=80,
    )
    topics = ui.TextInput(
        label="Topics to focus on",
        required=False,
        placeholder="e.g., gardening, coding",
        max_length=120,
    )
    length = ui.TextInput(
        label="Typical reply length",
        required=False,
        placeholder="e.g., short (1-3 sentences)",
        max_length=80,
    )
    do_not = ui.TextInput(
        label="Do NOT include",
        required=False,
        placeholder="e.g., politics, religion",
        max_length=120,
    )

    async def on_submit(self, interaction: discord.Interaction):
        name = self.name.value.strip() or "unnamed"
        # Assemble a system prompt from the fields; cap at ~1000 chars
        parts = [f"You are AshenAI, a helpful assistant."]
        if self.tone.value.strip():
            parts.append(f"Tone: {self.tone.value.strip()}")
        if self.topics.value.strip():
            parts.append(f"Focus: {self.topics.value.strip()}")
        if self.length.value.strip():
            parts.append(f"Reply length: {self.length.value.strip()}")
        if self.do_not.value.strip():
            parts.append(f"Do NOT: {self.do_not.value.strip()}")
        prompt = "\n".join(parts)
        if len(prompt) > 1000:
            prompt = prompt[:1000] + "..."

        # Store in user_personalities table (no expiry for this use case)
        saved_at = int(time.time())
        await db.execute(
            "INSERT OR REPLACE INTO user_personalities(user_id, name, personality, custom_prompt, created_at) "
            "VALUES(?,?,?,?,?)",
            (interaction.user.id, name, prompt[:200], prompt, saved_at),
        )

        # Show a sample
        await interaction.response.send_message(
            icons.custom("check_circle", "✅")
            + f" **{name}** built and saved. Sample prompt ({len(prompt)} chars):\n{preview(prompt)}",
            ephemeral=True,
        )


def preview(prompt: str) -> str:
    """Return a truncated preview for display."""
    if len(prompt) <= 200:
        return prompt
    return prompt[:200] + "..."
