"""Permission-gated Discord moderation commands with persistent case history."""

from __future__ import annotations

import json
import logging
import time
from datetime import timedelta
from typing import Callable, Any

import discord
from discord import app_commands
from discord.ext import commands

from core import db

log = logging.getLogger("ashen.moderation")
BRAND_ORANGE = 0xE8590C
MAX_REASON_LENGTH = 500
MAX_AUDIT_REASON_LENGTH = 512


def clean_reason(value: str | None) -> str:
    """Normalize a moderator-supplied reason before storing or sending it."""
    reason = " ".join((value or "").split())
    return (reason or "No reason provided.")[:MAX_REASON_LENGTH]


def permission_error(
    interaction: discord.Interaction,
    permission: str,
    *,
    bot_permission: str | None = None,
) -> str | None:
    """Return a safe explanation when the actor or bot lacks a required permission."""
    guild = interaction.guild
    if guild is None:
        return "Moderation commands can only be used inside a server."
    actor_permissions = getattr(interaction.user, "guild_permissions", None)
    if not getattr(actor_permissions, permission, False):
        return f"You need the {permission.replace('_', ' ')} permission to use this command."
    if bot_permission:
        bot_member = getattr(guild, "me", None)
        bot_permissions = getattr(bot_member, "guild_permissions", None)
        if not getattr(bot_permissions, bot_permission, False):
            return f"AshenAI needs the {bot_permission.replace('_', ' ')} permission to do that."
    return None


def target_error(interaction: discord.Interaction, member: discord.Member) -> str | None:
    """Enforce guild, self/owner/bot and role-hierarchy boundaries before moderation."""
    guild = interaction.guild
    if guild is None or member.guild.id != guild.id:
        return "That member does not belong to this server."
    if member.id == interaction.user.id:
        return "You cannot moderate yourself."
    if member.id == guild.owner_id:
        return "The server owner cannot be moderated by bot commands."
    bot_member = getattr(guild, "me", None)
    if bot_member is not None and member.id == bot_member.id:
        return "AshenAI cannot moderate itself."
    if interaction.user.id != guild.owner_id and member.top_role >= interaction.user.top_role:
        return "You can only moderate members below your highest role."
    if bot_member is not None and member.top_role >= bot_member.top_role:
        return "AshenAI's highest role must be above the target's highest role."
    return None


def audit_reason(case_id: int, action: str, moderator: discord.abc.User, reason: str) -> str:
    value = f"AshenAI case #{case_id} · {action} by {moderator} ({moderator.id}): {reason}"
    return value[:MAX_AUDIT_REASON_LENGTH]


async def create_case(
    *,
    guild_id: int,
    target: discord.abc.User | None,
    moderator: discord.abc.User,
    action: str,
    reason: str,
    duration_seconds: int | None = None,
    expires_at: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> int:
    """Persist a pending case before attempting a Discord moderation action."""
    return await db.insert_id(
        """INSERT INTO moderation_cases(
               guild_id, target_user_id, target_name, moderator_user_id, moderator_name,
               action, reason, duration_seconds, status, metadata_json, created_at, expires_at
           ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            int(guild_id),
            int(target.id) if target else None,
            str(target)[:160] if target else "",
            int(moderator.id),
            str(moderator)[:160],
            action,
            clean_reason(reason),
            duration_seconds,
            "pending",
            json.dumps(metadata or {}, separators=(",", ":")),
            int(time.time()),
            expires_at,
        ),
    )


async def finish_case(
    case_id: int,
    *,
    status: str,
    metadata: dict[str, Any] | None = None,
    error_type: str | None = None,
) -> None:
    if status not in {"completed", "failed"}:
        raise ValueError("Invalid moderation case status.")
    await db.execute(
        "UPDATE moderation_cases SET status=?, error_type=?, metadata_json=? WHERE case_id=?",
        (status, error_type, json.dumps(metadata or {}, separators=(",", ":")), int(case_id)),
    )


async def publish_case(
    guild: discord.Guild,
    *,
    case_id: int,
    action: str,
    target: discord.abc.User | None,
    moderator: discord.abc.User,
    reason: str,
    status: str,
    metadata: dict[str, Any] | None = None,
) -> bool:
    """Send a best-effort audit embed to the guild's configured moderation log channel."""
    try:
        settings = await db.fetchone(
            "SELECT log_channel_id FROM moderation_settings WHERE guild_id=?",
            (guild.id,),
        )
        channel_id = settings["log_channel_id"] if settings else None
        if not channel_id:
            return False
        channel = guild.get_channel(int(channel_id))
        if channel is None:
            channel = await guild.fetch_channel(int(channel_id))
        if not isinstance(channel, discord.TextChannel):
            log.warning("moderation log channel %s is missing or is not a text channel", channel_id)
            return False
        bot_member = getattr(guild, "me", None)
        if bot_member is None:
            return False
        permissions = channel.permissions_for(bot_member)
        if not (permissions.view_channel and permissions.send_messages and permissions.embed_links):
            log.warning("AshenAI lacks view/send/embed permissions in moderation log channel %s", channel_id)
            return False

        embed = discord.Embed(
            title=f"Moderation case #{case_id} · {action.title()}",
            description=clean_reason(reason),
            color=BRAND_ORANGE if status == "completed" else 0xD64545,
        )
        embed.add_field(name="Status", value=status.title(), inline=True)
        embed.add_field(name="Moderator", value=f"{moderator} (`{moderator.id}`)", inline=True)
        embed.add_field(
            name="Target",
            value=f"{target} (`{target.id}`)" if target else "Server/channel action",
            inline=True,
        )
        details = metadata or {}
        if "deleted_count" in details:
            channel_label = f"<#{int(details['channel_id'])}>" if details.get("channel_id") else "channel"
            embed.add_field(
                name="Messages deleted",
                value=f"{int(details['deleted_count'])} in {channel_label}",
                inline=False,
            )
        elif "new_seconds" in details:
            channel_label = f"<#{int(details['channel_id'])}>" if details.get("channel_id") else "channel"
            embed.add_field(
                name="Slowmode",
                value=f"{int(details.get('previous_seconds', 0))} → {int(details['new_seconds'])} seconds in {channel_label}",
                inline=False,
            )
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        return True
    except (discord.Forbidden, discord.HTTPException, KeyError, TypeError, ValueError):
        log.exception("could not publish moderation case %s to the configured log channel", case_id)
        return False


async def execute_case(
    *,
    guild_id: int,
    target: discord.abc.User | None,
    moderator: discord.abc.User,
    action: str,
    reason: str,
    operation: Callable[[str], Any],
    guild: discord.Guild | None = None,
    duration_seconds: int | None = None,
    expires_at: int | None = None,
    metadata_factory: Callable[[Any], dict[str, Any]] | None = None,
) -> tuple[int, Any]:
    """Write a pending audit case first, execute Discord, then mark the outcome."""
    case_id = await create_case(
        guild_id=guild_id,
        target=target,
        moderator=moderator,
        action=action,
        reason=reason,
        duration_seconds=duration_seconds,
        expires_at=expires_at,
    )
    reason_for_audit = audit_reason(case_id, action, moderator, clean_reason(reason))
    try:
        result = await operation(reason_for_audit)
    except Exception as exc:
        try:
            await finish_case(case_id, status="failed", error_type=type(exc).__name__)
        except Exception:
            log.exception("could not mark moderation case %s as failed", case_id)
        if guild is not None:
            await publish_case(
                guild,
                case_id=case_id,
                action=action,
                target=target,
                moderator=moderator,
                reason=reason,
                status="failed",
            )
        raise
    metadata = metadata_factory(result) if metadata_factory else {}
    try:
        await finish_case(case_id, status="completed", metadata=metadata)
    except Exception:
        # The Discord action already succeeded. Keep the durable pending case
        # and report the action accurately instead of claiming it failed.
        log.exception("moderation action succeeded but case %s could not be finalized", case_id)
    if guild is not None:
        await publish_case(
            guild,
            case_id=case_id,
            action=action,
            target=target,
            moderator=moderator,
            reason=reason,
            status="completed",
            metadata=metadata,
        )
    return case_id, result


async def notify_member(
    member: discord.Member,
    *,
    title: str,
    reason: str,
    case_id: int,
) -> bool:
    embed = discord.Embed(
        title=title,
        description=clean_reason(reason),
        color=BRAND_ORANGE,
    )
    embed.add_field(name="Case", value=f"#{case_id}", inline=True)
    try:
        await member.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        return True
    except (discord.Forbidden, discord.HTTPException):
        return False


class ModerationCog(commands.Cog):
    """Explicit moderator actions, each permission-checked and audit-recorded."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="warn", description="Record a warning for a server member")
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(member="Member to warn", reason="Why this warning is being issued")
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: str):
        error = permission_error(interaction, "moderate_members")
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        error = target_error(interaction, member)
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        case_id = await create_case(
            guild_id=interaction.guild.id,
            target=member,
            moderator=interaction.user,
            action="warn",
            reason=reason,
        )
        await finish_case(case_id, status="completed")
        await publish_case(
            interaction.guild,
            case_id=case_id,
            action="warn",
            target=member,
            moderator=interaction.user,
            reason=reason,
            status="completed",
        )
        delivered = await notify_member(member, title="AshenAI moderation warning", reason=reason, case_id=case_id)
        status = "A DM was sent." if delivered else "The member's DMs are closed, so no DM was sent."
        await interaction.followup.send(
            f"Warning recorded as case #{case_id} for {member.mention}. {status}",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name="timeout", description="Temporarily timeout a server member")
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(
        member="Member to timeout",
        duration_minutes="1 to 40,320 minutes (28 days)",
        reason="Why this timeout is being issued",
    )
    async def timeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        duration_minutes: app_commands.Range[int, 1, 40320],
        reason: str,
    ):
        error = permission_error(interaction, "moderate_members", bot_permission="moderate_members")
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        error = target_error(interaction, member)
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        reason = clean_reason(reason)
        duration = int(duration_minutes) * 60
        expires_at = int(time.time()) + duration
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            case_id, _ = await execute_case(
                guild_id=interaction.guild.id,
                guild=interaction.guild,
                target=member,
                moderator=interaction.user,
                action="timeout",
                reason=reason,
                duration_seconds=duration,
                expires_at=expires_at,
                operation=lambda audit: member.timeout(timedelta(seconds=duration), reason=audit),
            )
        except discord.Forbidden:
            return await interaction.followup.send(
                "Discord denied the timeout. Check role hierarchy and bot permissions.",
                ephemeral=True,
            )
        except discord.HTTPException:
            return await interaction.followup.send(
                "Discord could not complete the timeout. No successful case was recorded.",
                ephemeral=True,
            )
        delivered = await notify_member(member, title="AshenAI timeout", reason=reason, case_id=case_id)
        dm_status = " A DM was sent." if delivered else " The member's DMs are closed."
        await interaction.followup.send(
            f"{member.mention} was timed out for {duration_minutes} minute(s). Case #{case_id}.{dm_status}",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name="untimeout", description="Remove a member's active timeout")
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(member="Member whose timeout should be removed", reason="Why the timeout is being removed")
    async def untimeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str = "Timeout reviewed by a moderator",
    ):
        error = permission_error(interaction, "moderate_members", bot_permission="moderate_members")
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        error = target_error(interaction, member)
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            case_id, _ = await execute_case(
                guild_id=interaction.guild.id,
                guild=interaction.guild,
                target=member,
                moderator=interaction.user,
                action="untimeout",
                reason=reason,
                operation=lambda audit: member.timeout(None, reason=audit),
            )
        except discord.Forbidden:
            return await interaction.followup.send(
                "Discord denied the timeout removal. Check role hierarchy and bot permissions.",
                ephemeral=True,
            )
        except discord.HTTPException:
            return await interaction.followup.send("Discord could not remove the timeout.", ephemeral=True)
        await interaction.followup.send(
            f"Timeout removed for {member.mention}. Case #{case_id}.",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name="kick", description="Kick a member from this server")
    @app_commands.guild_only()
    @app_commands.default_permissions(kick_members=True)
    @app_commands.describe(member="Member to kick", reason="Why this member is being kicked")
    async def kick(self, interaction: discord.Interaction, member: discord.Member, reason: str):
        error = permission_error(interaction, "kick_members", bot_permission="kick_members")
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        error = target_error(interaction, member)
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        reason = clean_reason(reason)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            case_id, _ = await execute_case(
                guild_id=interaction.guild.id,
                guild=interaction.guild,
                target=member,
                moderator=interaction.user,
                action="kick",
                reason=reason,
                operation=lambda audit: member.kick(reason=audit),
            )
        except discord.Forbidden:
            return await interaction.followup.send(
                "Discord denied the kick. Check role hierarchy and bot permissions.",
                ephemeral=True,
            )
        except discord.HTTPException:
            return await interaction.followup.send("Discord could not complete the kick.", ephemeral=True)
        await notify_member(member, title="AshenAI server removal", reason=reason, case_id=case_id)
        await interaction.followup.send(f"{member} was kicked. Case #{case_id}.", ephemeral=True)

    @app_commands.command(name="ban", description="Ban a member from this server")
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(member="Member to ban", reason="Why this member is being banned")
    async def ban(self, interaction: discord.Interaction, member: discord.Member, reason: str):
        error = permission_error(interaction, "ban_members", bot_permission="ban_members")
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        error = target_error(interaction, member)
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        reason = clean_reason(reason)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            case_id, _ = await execute_case(
                guild_id=interaction.guild.id,
                guild=interaction.guild,
                target=member,
                moderator=interaction.user,
                action="ban",
                reason=reason,
                operation=lambda audit: interaction.guild.ban(member, reason=audit),
            )
        except discord.Forbidden:
            return await interaction.followup.send(
                "Discord denied the ban. Check role hierarchy and bot permissions.",
                ephemeral=True,
            )
        except discord.HTTPException:
            return await interaction.followup.send("Discord could not complete the ban.", ephemeral=True)
        await notify_member(member, title="AshenAI server ban", reason=reason, case_id=case_id)
        await interaction.followup.send(f"{member} was banned. Case #{case_id}.", ephemeral=True)

    @app_commands.command(name="unban", description="Unban a user by Discord ID")
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(user_id="Discord user ID to unban", reason="Why the ban is being removed")
    async def unban(self, interaction: discord.Interaction, user_id: str, reason: str = "Ban reviewed by a moderator"):
        error = permission_error(interaction, "ban_members", bot_permission="ban_members")
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        if not user_id.isdigit() or len(user_id) < 15 or len(user_id) > 22:
            return await interaction.response.send_message("Enter a valid Discord user ID.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            entry = await interaction.guild.fetch_ban(discord.Object(id=int(user_id)))
        except discord.NotFound:
            return await interaction.followup.send("That user is not banned in this server.", ephemeral=True)
        except discord.HTTPException:
            return await interaction.followup.send("Could not check the server ban list.", ephemeral=True)
        try:
            case_id, _ = await execute_case(
                guild_id=interaction.guild.id,
                guild=interaction.guild,
                target=entry.user,
                moderator=interaction.user,
                action="unban",
                reason=reason,
                operation=lambda audit: interaction.guild.unban(entry.user, reason=audit),
            )
        except discord.Forbidden:
            return await interaction.followup.send("Discord denied the unban. Check bot permissions.", ephemeral=True)
        except discord.HTTPException:
            return await interaction.followup.send("Discord could not complete the unban.", ephemeral=True)
        await interaction.followup.send(f"Unbanned {entry.user}. Case #{case_id}.", ephemeral=True)

    @app_commands.command(name="purge", description="Bulk-delete recent messages in this channel")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.describe(
        amount="Number of recent messages to delete (1–100)",
        reason="Why messages are being removed",
    )
    async def purge(
        self,
        interaction: discord.Interaction,
        amount: app_commands.Range[int, 1, 100],
        reason: str = "Bulk message cleanup",
    ):
        error = permission_error(interaction, "manage_messages", bot_permission="manage_messages")
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        channel = interaction.channel
        if not isinstance(channel, (discord.TextChannel, discord.Thread)):
            return await interaction.response.send_message(
                "Purge is available only in text channels and threads.",
                ephemeral=True,
            )
        reason = clean_reason(reason)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            case_id, deleted = await execute_case(
                guild_id=interaction.guild.id,
                guild=interaction.guild,
                target=None,
                moderator=interaction.user,
                action="purge",
                reason=reason,
                operation=lambda audit: channel.purge(limit=int(amount), reason=audit),
                metadata_factory=lambda messages: {
                    "deleted_count": len(messages),
                    "channel_id": channel.id,
                },
            )
        except discord.Forbidden:
            return await interaction.followup.send("Discord denied the purge. Check channel permissions.", ephemeral=True)
        except discord.HTTPException:
            return await interaction.followup.send("Discord could not complete the purge.", ephemeral=True)
        await interaction.followup.send(f"Deleted {len(deleted)} message(s). Case #{case_id}.", ephemeral=True)

    @app_commands.command(name="slowmode", description="Set this text channel's slowmode")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.describe(seconds="0 disables slowmode; maximum 21,600 seconds", reason="Why slowmode is changing")
    async def slowmode(
        self,
        interaction: discord.Interaction,
        seconds: app_commands.Range[int, 0, 21600],
        reason: str = "Slowmode adjusted by a moderator",
    ):
        error = permission_error(interaction, "manage_channels", bot_permission="manage_channels")
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message(
                "Slowmode can be changed only in a text channel.",
                ephemeral=True,
            )
        reason = clean_reason(reason)
        before = int(channel.slowmode_delay)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            case_id, _ = await execute_case(
                guild_id=interaction.guild.id,
                guild=interaction.guild,
                target=None,
                moderator=interaction.user,
                action="slowmode",
                reason=reason,
                operation=lambda audit: channel.edit(slowmode_delay=int(seconds), reason=audit),
                metadata_factory=lambda _result: {
                    "channel_id": channel.id,
                    "previous_seconds": before,
                    "new_seconds": int(seconds),
                },
            )
        except discord.Forbidden:
            return await interaction.followup.send(
                "Discord denied the slowmode change. Check channel permissions.",
                ephemeral=True,
            )
        except discord.HTTPException:
            return await interaction.followup.send("Discord could not change slowmode.", ephemeral=True)
        await interaction.followup.send(f"Slowmode set to {int(seconds)} second(s). Case #{case_id}.", ephemeral=True)


    @app_commands.command(name="modlogchannel", description="Set or disable this server's moderation log channel")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(channel="Choose a text channel, or leave empty to disable case logging")
    async def modlogchannel(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel | None = None,
    ):
        error = permission_error(interaction, "manage_guild")
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        if channel is None:
            await db.execute(
                "DELETE FROM moderation_settings WHERE guild_id=?",
                (interaction.guild.id,),
            )
            return await interaction.response.send_message(
                "Moderation case logging is disabled for this server.",
                ephemeral=True,
            )
        if channel.guild.id != interaction.guild.id:
            return await interaction.response.send_message(
                "Choose a text channel from this server.",
                ephemeral=True,
            )
        bot_member = getattr(interaction.guild, "me", None)
        if bot_member is None:
            return await interaction.response.send_message(
                "AshenAI could not verify its channel permissions.",
                ephemeral=True,
            )
        permissions = channel.permissions_for(bot_member)
        if not (permissions.view_channel and permissions.send_messages and permissions.embed_links):
            return await interaction.response.send_message(
                "AshenAI needs View Channel, Send Messages and Embed Links in that channel.",
                ephemeral=True,
            )
        await db.execute(
            """INSERT INTO moderation_settings(guild_id, log_channel_id, updated_by, updated_at)
               VALUES(?,?,?,?)
               ON CONFLICT(guild_id) DO UPDATE SET
                 log_channel_id=excluded.log_channel_id,
                 updated_by=excluded.updated_by,
                 updated_at=excluded.updated_at""",
            (interaction.guild.id, channel.id, interaction.user.id, int(time.time())),
        )
        await interaction.response.send_message(
            f"Moderation case logs will be sent to {channel.mention}.",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name="modhistory", description="View recent moderation cases for a member")
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(member="Member whose moderation history should be shown")
    async def modhistory(self, interaction: discord.Interaction, member: discord.Member):
        error = permission_error(interaction, "moderate_members")
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        rows = await db.fetchall(
            """SELECT case_id, action, reason, moderator_user_id, status, created_at,
                      duration_seconds, expires_at, metadata_json
               FROM moderation_cases
               WHERE guild_id=? AND target_user_id=?
               ORDER BY case_id DESC LIMIT 10""",
            (interaction.guild.id, member.id),
        )
        if not rows:
            return await interaction.followup.send(f"No moderation cases found for {member}.", ephemeral=True)
        embed = discord.Embed(title=f"Moderation history · {member}", color=BRAND_ORANGE)
        for row in rows:
            reason = discord.utils.escape_markdown(str(row["reason"]))[:280]
            value = (
                f"Status: {row['status']} · Moderator: <@{row['moderator_user_id']}> "
                f"· <t:{int(row['created_at'])}:R>\n{reason}"
            )
            if row["duration_seconds"]:
                value += f"\nDuration: {int(row['duration_seconds']) // 60} minute(s)"
            embed.add_field(
                name=f"Case #{row['case_id']} · {row['action'].title()}",
                value=value[:1024],
                inline=False,
            )
        await interaction.followup.send(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


    @app_commands.command(name="modlogs", description="View recent moderation cases in this server")
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    async def modlogs(self, interaction: discord.Interaction):
        error = permission_error(interaction, "moderate_members")
        if error:
            return await interaction.response.send_message(error, ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        rows = await db.fetchall(
            """SELECT case_id, action, target_user_id, target_name, reason,
                      moderator_user_id, status, created_at, metadata_json
               FROM moderation_cases WHERE guild_id=?
               ORDER BY case_id DESC LIMIT 15""",
            (interaction.guild.id,),
        )
        if not rows:
            return await interaction.followup.send("No moderation cases have been recorded in this server.", ephemeral=True)
        embed = discord.Embed(title="Recent moderation cases", color=BRAND_ORANGE)
        for row in rows:
            target = (
                f"<@{row['target_user_id']}>"
                if row["target_user_id"]
                else (row["target_name"] or "Server/channel")
            )
            reason = discord.utils.escape_markdown(str(row["reason"]))[:220]
            try:
                metadata = json.loads(row["metadata_json"] or "{}")
            except (TypeError, ValueError):
                metadata = {}
            detail = ""
            if "deleted_count" in metadata:
                channel = f" in <#{int(metadata['channel_id'])}>" if metadata.get("channel_id") else ""
                detail = f"\nDeleted messages: {int(metadata['deleted_count'])}{channel}"
            elif "new_seconds" in metadata:
                channel = f" in <#{int(metadata['channel_id'])}>" if metadata.get("channel_id") else ""
                detail = (
                    f"\nSlowmode: {int(metadata.get('previous_seconds', 0))} "
                    f"→ {int(metadata['new_seconds'])} seconds{channel}"
                )
            value = (
                f"Target: {target}\nStatus: {row['status']} · Moderator: <@{row['moderator_user_id']}> "
                f"· <t:{int(row['created_at'])}:R>\n{reason}{detail}"
            )
            embed.add_field(
                name=f"Case #{row['case_id']} · {row['action'].title()}",
                value=value[:1024],
                inline=False,
            )
        await interaction.followup.send(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ModerationCog(bot))
