"""Branded first-run welcome card for servers that add AshenAI."""

from __future__ import annotations

import logging

import discord

log = logging.getLogger("ashen.onboarding")

WEBSITE_URL = "https://ashenai-website.pages.dev"
COMMANDS_URL = f"{WEBSITE_URL}/commands.html"
SUPPORT_URL = "https://discord.gg/q98Cx96pA"
INVITE_URL = (
    "https://discord.com/oauth2/authorize?client_id=1579022649714155532"
    "&permissions=8&integration_type=0&scope=applications.commands%20bot"
)
ICON_URL = f"{WEBSITE_URL}/brand/ashenai-icon-on-dark-512.png"
MASCOT_URL = f"{WEBSITE_URL}/brand/ashenai-ember-mascot-on-dark-512.png"
SOCIAL_IMAGE_URL = f"{WEBSITE_URL}/brand/ashenai-social-preview-1200x630.png"
EMBER = 0xE8590C


def build_server_welcome_embed(guild: discord.Guild) -> discord.Embed:
    """Build the branded onboarding card shown after AshenAI joins a server."""
    server_name = discord.utils.escape_markdown(getattr(guild, "name", "your server"))
    embed = discord.Embed(
        title="AshenAI is ready",
        description=(
            f"Thanks for inviting AshenAI to **{server_name}**. "
            "Your server now has an AI companion, creative tools, reaction GIFs, "
            "games, and configurable community features.\n\n"
            "**Get started**\n"
            "1. Run `/help` to explore commands.\n"
            "2. Run `/settings` to connect an AI chat provider and model.\n"
            "3. Run `/settings` to manage AI, image, and Great Sage voice connections.\n"
            "4. Run `/about` for bot information and links.\n\n"
            "Server admins can use `/server` and `/mod` to manage server features."
        ),
        color=EMBER,
        url=WEBSITE_URL,
    )
    embed.set_author(name="AshenAI", icon_url=ICON_URL)
    embed.set_thumbnail(url=ICON_URL)
    embed.set_image(url=SOCIAL_IMAGE_URL)
    embed.set_footer(text="AshenAI | AI companion and server tools")
    return embed


class ServerWelcomeView(discord.ui.View):
    """Link-only actions for the first-run server welcome card."""

    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Button(label="Website", style=discord.ButtonStyle.link, url=WEBSITE_URL))
        self.add_item(discord.ui.Button(label="Commands", style=discord.ButtonStyle.link, url=COMMANDS_URL))
        self.add_item(discord.ui.Button(label="Support", style=discord.ButtonStyle.link, url=SUPPORT_URL))
        self.add_item(discord.ui.Button(label="Invite AshenAI", style=discord.ButtonStyle.link, url=INVITE_URL))


def find_welcome_channel(guild: discord.Guild):
    """Prefer the configured system channel, then the first writable text channel."""
    candidates = []
    system_channel = getattr(guild, "system_channel", None)
    if system_channel is not None:
        candidates.append(system_channel)
    candidates.extend(
        channel for channel in getattr(guild, "text_channels", [])
        if channel is not system_channel
    )
    me = getattr(guild, "me", None)
    for channel in candidates:
        permissions_for = getattr(channel, "permissions_for", None)
        if not callable(permissions_for):
            continue
        permissions = permissions_for(me) if me is not None else None
        if permissions and getattr(permissions, "send_messages", False):
            return channel
    return None


async def send_server_welcome(guild: discord.Guild) -> bool:
    """Send the onboarding card where the bot can post; return delivery status."""
    channel = find_welcome_channel(guild)
    if channel is None:
        log.info("server welcome skipped guild=%s reason=no_writable_channel", guild.id)
        return False
    embed = build_server_welcome_embed(guild)
    permissions = channel.permissions_for(guild.me) if getattr(guild, "me", None) else None
    if permissions and not getattr(permissions, "embed_links", False):
        content = (
            "AshenAI is ready. Run /help to explore commands, /settings to connect "
            "an AI provider, and /settings to manage your media and AI connections. "
            f"Website: {WEBSITE_URL} | Commands: {COMMANDS_URL} | Support: {SUPPORT_URL}"
        )
        await channel.send(content, allowed_mentions=discord.AllowedMentions.none())
        return True
    await channel.send(
        embed=embed,
        view=ServerWelcomeView(),
        allowed_mentions=discord.AllowedMentions.none(),
    )
    return True
