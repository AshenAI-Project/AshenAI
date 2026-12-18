"""F1: Privacy center - /privacy shows stored data, export/delete buttons."""

import json
import logging
import time
import io

import discord
from discord import app_commands
from discord import ui
from discord.ext import commands

from core import db, icons

log = logging.getLogger("ashen.privacy")


class PrivacyCenterCog(commands.Cog):
    """F1: Privacy center commands."""

    def __init__(self, bot):
        """__init__ command."""
        self.bot = bot

    @app_commands.command(name="privacy", description="Show what is stored about you")
    async def privacy_cmd(self, interaction: discord.Interaction):
        """Show the privacy center summary."""
        uid = interaction.user.id

        # Count messages
        msg_row = await db.fetchone(
            "SELECT COUNT(*) FROM messages WHERE user_id=?", (uid,)
        )
        msg_count = msg_row[0] if msg_row else 0

        # Count characters
        char_row = await db.fetchone(
            "SELECT COUNT(*) FROM characters WHERE owner_id=?", (uid,)
        )
        char_count = char_row[0] if char_row else 0

        # Count notes
        note_row = await db.fetchone(
            "SELECT COUNT(*) FROM notes WHERE user_id=?", (uid,)
        )
        note_count = note_row[0] if note_row else 0

        # Count providers with saved keys
        prov_row = await db.fetchone(
            "SELECT COUNT(DISTINCT provider) FROM usage WHERE user_id=? AND status='success'",
            (uid,),
        )
        prov_count = prov_row[0] if prov_row else 0

        # First use date
        first_row = await db.fetchone(
            "SELECT MIN(created_at) AS min FROM usage WHERE user_id=?", (uid,)
        )
        first_use_str = (
            time.strftime("%Y-%m-%d", time.gmtime(first_row["min"]))
            if first_row and first_row["min"]
            else "never"
        )

        content = (
            "### 🔒 Privacy Center\n"
            "Here is what is stored about you on this server:\n\n"
            "📊 **Statistics**\n"
            f"• **Messages:** `{msg_count}`\n"
            f"• **Characters:** `{char_count}`\n"
            f"• **Notes:** `{note_count}`\n"
            f"• **Providers used:** `{prov_count}`\n"
            f"• **First use:** `{first_use_str}`\n\n"
            "*Never are your API keys shown. Use the buttons below to export or delete your data.*"
        )
        view = PrivacyView(uid, interaction.client, content)
        await interaction.response.send_message(view=view, ephemeral=True)


class PrivacyView(ui.LayoutView):
    """View for privacy center buttons."""

    def __init__(self, uid: int, bot=None, content: str = "### 🔒 Privacy Center"):
        """Build a V2 privacy card and its export/delete/cancel action row."""
        super().__init__(timeout=300)
        self.uid = uid
        self.bot = bot
        self.add_item(discord.ui.Container(discord.ui.TextDisplay(content=content)))
        actions = discord.ui.ActionRow()
        export_button = discord.ui.Button(label="Export Data", style=discord.ButtonStyle.primary)
        export_button.callback = self.export
        delete_button = discord.ui.Button(label="Delete All Data", style=discord.ButtonStyle.danger)
        delete_button.callback = self.delete_all
        cancel_button = discord.ui.Button(label="Cancel", style=discord.ButtonStyle.secondary)
        cancel_button.callback = self.cancel
        actions.add_item(export_button)
        actions.add_item(delete_button)
        actions.add_item(cancel_button)
        self.add_item(actions)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.uid:
            await interaction.response.send_message(
                "This privacy panel belongs to another user.", ephemeral=True
            )
            return False
        return True

    async def export(self, interaction: discord.Interaction, button: ui.Button):
        # Defer before reading the database and preparing a potentially large file.
        await interaction.response.defer(ephemeral=True)
        # Gather the user's content and settings. Secret API keys are never exported.
        msg_rows = await db.fetchall(
            "SELECT scope, role, content, created_at FROM messages WHERE user_id=?",
            (self.uid,),
        )
        char_rows = await db.fetchall(
            "SELECT name, prompt, avatar_url FROM characters WHERE owner_id=?",
            (self.uid,),
        )
        note_rows = await db.fetchall(
            "SELECT text, created_at FROM notes WHERE user_id=?", (self.uid,)
        )
        usage_rows = await db.fetchall(
            "SELECT provider, model, created_at, status FROM usage WHERE user_id=?",
            (self.uid,),
        )

        # Build export JSON (omit actual API keys - just metadata)
        export_data = {
            "messages": [
                {
                    "scope": r["scope"],
                    "role": r["role"],
                    "content": r["content"],
                    "created_at": r["created_at"],
                }
                for r in msg_rows
            ],
            "characters": [
                {
                    "name": r["name"],
                    "prompt": r["prompt"],
                    "avatar_url": r["avatar_url"],
                }
                for r in char_rows
            ],
            "notes": [
                {"text": r["text"], "created_at": r["created_at"]}
                for r in note_rows
            ],
            "usage": [
                {
                    "provider": r["provider"],
                    "model": r["model"],
                    "created_at": r["created_at"],
                    "status": r["status"],
                }
                for r in usage_rows
            ],
            "exported_at": int(time.time()),
            "user_id": self.uid,
        }

        profile_rows = await db.fetchall(
            "SELECT name, provider, model, personality, custom_prompt, created_at "
            "FROM profiles WHERE user_id=?",
            (self.uid,),
        )
        reminder_rows = await db.fetchall(
            "SELECT front, back, next_due, interval_days FROM reminders WHERE user_id=?",
            (self.uid,),
        )
        personality_rows = await db.fetchall(
            "SELECT name, personality, custom_prompt, created_at "
            "FROM user_personalities WHERE user_id=?",
            (self.uid,),
        )
        export_data["profiles"] = [dict(r) for r in profile_rows]
        export_data["reminders"] = [dict(r) for r in reminder_rows]
        export_data["personalities"] = [dict(r) for r in personality_rows]

        # Export remaining user-owned records and non-secret key metadata.
        # Ciphertext, nonces, and master-key material are deliberately excluded.
        user_row = await db.fetchone(
            "SELECT provider, model, personality, custom_prompt, starter_consent, "
            "retention_days, monthly_token_budget, use_notes, reply_length, "
            "personality_custom, reply_language, created_at FROM users WHERE user_id=?",
            (self.uid,),
        )
        key_rows = await db.fetchall(
            "SELECT provider, key_version, created_at, last_used "
            "FROM user_keys WHERE user_id=?",
            (self.uid,),
        )
        managed_key_rows = await db.fetchall(
            "SELECT provider, key_version, created_at, last_used, priority, enabled "
            "FROM provider_credentials WHERE user_id=?",
            (self.uid,),
        )
        favorite_rows = await db.fetchall(
            "SELECT provider, model FROM favorite_models WHERE user_id=?",
            (self.uid,),
        )
        rating_rows = await db.fetchall(
            "SELECT provider, model, rating, created_at FROM ratings WHERE user_id=?",
            (self.uid,),
        )
        feedback_rows = await db.fetchall(
            "SELECT text, created_at FROM feedback WHERE user_id=?",
            (self.uid,),
        )
        event_rows = await db.fetchall(
            "SELECT name, created_at FROM events WHERE user_id=?",
            (self.uid,),
        )
        answer_rows = await db.fetchall(
            "SELECT message_id, provider, model, created_at FROM answer_meta WHERE user_id=?",
            (self.uid,),
        )
        score_rows = await db.fetchall(
            "SELECT guild_id, game, points FROM scores WHERE user_id=?",
            (self.uid,),
        )
        game_rows = await db.fetchall(
            "SELECT channel_id, type, state_json, expires_at, created_at "
            "FROM games WHERE started_by=?",
            (self.uid,),
        )
        vote_rows = await db.fetchall(
            "SELECT round_id, choice FROM arena_votes WHERE user_id=?",
            (self.uid,),
        )
        arena_rows = await db.fetchall(
            "SELECT guild_id, channel_id, question, a_provider, a_model, a_text, "
            "b_provider, b_model, b_text, votes_needed, revealed, created_at "
            "FROM arena_rounds WHERE started_by=?",
            (self.uid,),
        )
        shared_rows = await db.fetchall(
            "SELECT code, name, prompt, avatar_url, status, installs, created_at "
            "FROM shared_characters WHERE owner_id=?",
            (self.uid,),
        )
        report_rows = await db.fetchall(
            "SELECT code, reason, created_at FROM character_reports WHERE reporter_id=?",
            (self.uid,),
        )
        # Marketplace, dashboard-session metadata, and shared-resource usage
        # are also user-associated. Never export session hashes, CSRF tokens,
        # OAuth verifiers, ciphertext, or any credential material.
        owned_template_rows = await db.fetchall(
            "SELECT template_id, name, description, category, visibility, version, "
            "template_json, created_at, updated_at FROM templates WHERE owner_id=?",
            (self.uid,),
        )
        owned_template_ids = [str(r["template_id"]) for r in owned_template_rows]
        if owned_template_ids:
            marks = ",".join("?" for _ in owned_template_ids)
            template_version_rows = await db.fetchall(
                f"SELECT template_id, version, template_json, changelog, created_at "
                f"FROM template_versions WHERE template_id IN ({marks})",
                tuple(owned_template_ids),
            )
        else:
            template_version_rows = []
        template_review_rows = await db.fetchall(
            "SELECT template_id, rating, review_text, created_at, updated_at "
            "FROM template_reviews WHERE user_id=?", (self.uid,)
        )
        template_favorite_rows = await db.fetchall(
            "SELECT template_id, created_at FROM template_favorites WHERE user_id=?",
            (self.uid,),
        )
        template_report_rows = await db.fetchall(
            "SELECT template_id, reason, details, status, created_at "
            "FROM template_reports WHERE reporter_id=?", (self.uid,)
        )
        template_submission_rows = await db.fetchall(
            "SELECT template_id, status, review_note, submitted_at, reviewed_at "
            "FROM template_submissions WHERE submitted_by=?", (self.uid,)
        )
        template_notification_rows = await db.fetchall(
            "SELECT template_id, source_template_id, notification_type, message, "
            "created_at, read_at FROM template_notifications "
            "WHERE recipient_id=? OR actor_id=?", (self.uid, self.uid)
        )
        installation_rows = await db.fetchall(
            "SELECT guild_id, template_id, snapshot_json, created_at, rolled_back_at "
            "FROM template_installations WHERE installed_by=?", (self.uid,)
        )
        media_usage_rows = await db.fetchall(
            "SELECT service, usage_date, uses FROM global_media_usage WHERE user_id=?",
            (self.uid,),
        )
        route_rows = await db.fetchall(
            "SELECT input_tokens, reserved_tokens, actual_tokens, usage_reported, "
            "created_at, completed_at FROM global_route_reservations WHERE user_id=?",
            (self.uid,),
        )
        session_rows = await db.fetchall(
            "SELECT username, global_name, avatar_hash, created_at, expires_at "
            "FROM dashboard_sessions WHERE discord_user_id=?", (str(self.uid),)
        )
        preference_rows = await db.fetchall(
            "SELECT key, value FROM meta WHERE (key LIKE ? OR key LIKE ?) "
            "AND lower(key) NOT LIKE '%oauth%' "
            "AND lower(key) NOT LIKE '%token%' "
            "AND lower(key) NOT LIKE '%secret%' "
            "AND lower(key) NOT LIKE '%credential%' "
            "AND lower(key) NOT LIKE '%csrf%' "
            "AND lower(key) NOT LIKE '%session%' "
            "AND lower(key) NOT LIKE '%password%' "
            "AND lower(key) NOT LIKE '%auth%' "
            "AND lower(key) NOT LIKE '%api%key%'",
            (f"%:{self.uid}", f"%:{self.uid}:%"),
        )
        export_data.update(
            settings=dict(user_row) if user_row else None,
            saved_key_metadata=[dict(r) for r in key_rows],
            managed_key_metadata=[dict(r) for r in managed_key_rows],
            favorite_models=[dict(r) for r in favorite_rows],
            ratings=[dict(r) for r in rating_rows],
            feedback=[dict(r) for r in feedback_rows],
            events=[dict(r) for r in event_rows],
            answer_metadata=[dict(r) for r in answer_rows],
            game_scores=[dict(r) for r in score_rows],
            active_games=[dict(r) for r in game_rows],
            arena_votes=[dict(r) for r in vote_rows],
            arena_rounds=[dict(r) for r in arena_rows],
            shared_characters=[dict(r) for r in shared_rows],
            character_reports=[dict(r) for r in report_rows],
            owned_templates=[dict(r) for r in owned_template_rows],
            template_versions=[dict(r) for r in template_version_rows],
            template_reviews=[dict(r) for r in template_review_rows],
            template_favorites=[dict(r) for r in template_favorite_rows],
            template_reports=[dict(r) for r in template_report_rows],
            template_submissions=[dict(r) for r in template_submission_rows],
            template_notifications=[dict(r) for r in template_notification_rows],
            template_installations=[dict(r) for r in installation_rows],
            shared_media_usage=[dict(r) for r in media_usage_rows],
            shared_route_usage=[dict(r) for r in route_rows],
            dashboard_sessions=[dict(r) for r in session_rows],
            preferences=[dict(r) for r in preference_rows],
        )

        # Send as private JSON file
        try:
            json_str = json.dumps(export_data, indent=2)
            buf = io.BytesIO(json_str.encode())
            await interaction.followup.send(
                file=discord.File(buf, filename="ashen_export.json"),
                ephemeral=True,
            )
        except discord.HTTPException:
            await interaction.followup.send(
                "The export could not be attached. It may be too large; try again after reducing stored history.",
                ephemeral=True,
            )

    async def delete_all(self, interaction: discord.Interaction, button: ui.Button):
        # Confirm deletion
        await interaction.response.send_message(
            icons.custom("warn", "⚠️")
            + " This permanently deletes your local bot data, including messages, keys, profiles, reminders, and usage history. "
            "OpenRouter OAuth credentials are stored in your encrypted AshenAI database and will be removed with your local data. "
            "This cannot be undone. Click yes to confirm, or Cancel to stop.",
            view=DeleteConfirmView(self.uid, self.bot),
            ephemeral=True,
        )

    async def cancel(self, interaction: discord.Interaction, button: ui.Button):
        # Components V2 messages cannot be converted back to legacy message content.
        # Keep the V2 flag and replace the card with a small terminal state instead.
        cancelled = discord.ui.LayoutView(timeout=60)
        cancelled.add_item(
            discord.ui.Container(
                discord.ui.TextDisplay(content="### Privacy Center\nPrivacy center cancelled.")
            )
        )
        await interaction.response.edit_message(view=cancelled)


async def delete_user_data(user_id: int, bot=None) -> bool | None:
    """Delete local user-owned rows, including every encrypted provider credential.

    Returns True when local OAuth deletion is confirmed, False when it could
    not be completed, and None when no bot/gateway operation was requested.
    """
    oauth_deleted = None
    if bot is not None:
        from bot import chat

        try:
            oauth_deleted = await chat.delete_oauth_key(
                user_id, getattr(bot, "http_session", None)
            )
            # Absence of an OAuth key is not a failed privacy deletion.
            if not oauth_deleted:
                oauth_deleted = True
        except chat.UserError:
            oauth_deleted = False
            log.warning(
                "privacy deletion could not confirm local OAuth removal user=%s",
                user_id,
            )

    # Remove votes before deleting rounds created by this user. This single
    # statement also removes this user's votes on other users' rounds.
    await db.execute(
        "DELETE FROM arena_votes WHERE user_id=? OR round_id IN "
        "(SELECT id FROM arena_rounds WHERE started_by=?)",
        (user_id, user_id),
    )
    await db.execute("DELETE FROM arena_rounds WHERE started_by=?", (user_id,))

    # Dashboard sessions contain encrypted Discord OAuth access/refresh tokens.
    await db.execute(
        "DELETE FROM dashboard_sessions WHERE discord_user_id=?",
        (str(user_id),),
    )
    await db.execute("DELETE FROM openrouter_oauth_sessions WHERE user_id=?", (user_id,))
    await db.execute("DELETE FROM global_route_reservations WHERE user_id=?", (user_id,))
    await db.execute("DELETE FROM global_media_usage WHERE user_id=?", (user_id,))
    # Remove this account as a server's personal AI credential owner. Preserve
    # unrelated guild settings while preventing a stale user ID from routing
    # future requests to a credential that has just been deleted.
    await db.execute(
        "UPDATE guild_settings SET ai_owner_id=NULL, ai_provider=NULL, ai_model=NULL, "
        "allow_personal_fallback=0 WHERE ai_owner_id=?",
        (user_id,),
    )

    # Keep marketplace references valid without retaining the deleted owner's
    # content or identity. A published tombstone preserves other users' reviews,
    # favorites, reports and installation history without exposing the template.
    owned_templates = await db.fetchall(
        "SELECT template_id FROM templates WHERE owner_id=?", (user_id,)
    )
    removed_template_json = json.dumps({
        "schemaVersion": 1,
        "metadata": {
            "name": "Removed template",
            "description": "This template was removed by its owner.",
            "category": "removed",
            "tags": [],
        },
        "server": {"roles": [], "channels": []},
        "ai": {
            "personality": "friendly",
            "systemPrompt": "",
            "lore": "",
            "channelPersonas": {},
            "features": {},
            "provider": "",
            "model": "",
        },
    }, ensure_ascii=False, separators=(",", ":"))
    for row in owned_templates:
        template_id = str(row["template_id"])
        await db.execute("DELETE FROM template_versions WHERE template_id=?", (template_id,))
        await db.execute("DELETE FROM template_submissions WHERE template_id=?", (template_id,))
        await db.execute(
            "UPDATE templates SET owner_id=0, name='Removed template', "
            "description='This template was removed by its owner.', category='removed', "
            "visibility='private', version=1, template_json=?, created_at=0, updated_at=? "
            "WHERE template_id=? AND owner_id=?",
            (removed_template_json, int(time.time()), template_id, user_id),
        )
        # Installations retain snapshots for rollback. Replace the snapshot too:
        # otherwise deleted private prompts/server configuration remain recoverable
        # from guild installation history after the owner's deletion request.
        await db.execute(
            "UPDATE template_installations SET snapshot_json=? WHERE template_id=?",
            (removed_template_json, template_id),
        )
    await db.execute("DELETE FROM template_favorites WHERE user_id=?", (user_id,))
    await db.execute("DELETE FROM template_reviews WHERE user_id=?", (user_id,))
    await db.execute("DELETE FROM template_reports WHERE reporter_id=?", (user_id,))
    await db.execute("DELETE FROM template_submissions WHERE submitted_by=?", (user_id,))
    await db.execute(
        "DELETE FROM template_notifications WHERE recipient_id=?", (user_id,)
    )
    # Preserve community notifications while anonymizing the deleted actor.
    await db.execute(
        "UPDATE template_notifications SET actor_id=0, "
        "message='A template was removed by its owner.' WHERE actor_id=?",
        (user_id,),
    )
    await db.execute(
        "UPDATE template_installations SET installed_by=0 WHERE installed_by=?",
        (user_id,),
    )
    await db.execute(
        "UPDATE template_submissions SET reviewed_by=NULL WHERE reviewed_by=?",
        (user_id,),
    )
    await db.execute(
        "UPDATE template_reports SET reviewed_by=NULL WHERE reviewed_by=?",
        (user_id,),
    )

    for table, column in (
        ("messages", "user_id"),
        ("characters", "owner_id"),
        ("notes", "user_id"),
        ("usage", "user_id"),
        ("profiles", "user_id"),
        ("user_personalities", "user_id"),
        ("reminders", "user_id"),
        ("user_keys", "user_id"),
        ("provider_credentials", "user_id"),
        ("favorite_models", "user_id"),
        ("ratings", "user_id"),
        ("feedback", "user_id"),
        ("events", "user_id"),
        ("answer_meta", "user_id"),
        ("character_reports", "reporter_id"),
        ("scores", "user_id"),
        ("games", "started_by"),
        ("users", "user_id"),
    ):
        await db.execute(f"DELETE FROM {table} WHERE {column}=?", (user_id,))

    # Preserve references from other users' reports while removing the
    # character owner's identity and all published character content.
    await db.execute(
        "UPDATE shared_characters SET owner_id=0, name='Removed character', "
        "prompt='', avatar_url=NULL, status='removed', installs=0, created_at=0 "
        "WHERE owner_id=?",
        (user_id,),
    )

    # Per-user preferences and OAuth markers use user IDs in their key names.
    await db.execute(
        "DELETE FROM meta WHERE key LIKE ? OR key LIKE ?",
        (f"%:{user_id}", f"%:{user_id}:%"),
    )
    if oauth_deleted is True:
        for key in (
            f"openrouter_oauth:{user_id}",
            f"openrouter_pkce_verifier:{user_id}",
            f"openrouter_pkce_challenge:{user_id}",
            f"openrouter_auth:{user_id}",
            f"openrouter_oauth_auto:{user_id}",
        ):
            await db.execute("DELETE FROM meta WHERE key=?", (key,))
    return oauth_deleted


class DeleteConfirmView(ui.View):
    """Confirmation view for deleting all data."""

    def __init__(self, uid: int, bot=None):
        """__init__ command."""
        super().__init__(timeout=60)
        self.uid = uid
        self.bot = bot

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.uid:
            await interaction.response.send_message(
                "This deletion confirmation belongs to another user.", ephemeral=True
            )
            return False
        return True

    @ui.button(label="yes", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: ui.Button):
        # Defer the component update before the multi-table cleanup and OAuth
        # revocation so Discord does not expire the interaction mid-deletion.
        await interaction.response.defer(ephemeral=True)
        # Delete local data and remove the local OpenRouter OAuth credential.
        oauth_deleted = await delete_user_data(self.uid, self.bot)
        if oauth_deleted is True:
            message = (
                " Your local bot data and OpenRouter OAuth credential have been deleted."
            )
        elif oauth_deleted is False:
            message = (
                " Your local bot data was deleted, but the OpenRouter OAuth credential could not "
                "be confirmed removed. Use /setup → OpenRouter "
                "→ Disconnect OAuth to retry."
            )
        else:
            message = (
                " Your local bot data was deleted. No OpenRouter OAuth credential was present."
            )
        await interaction.edit_original_response(
            content=icons.custom("check_circle", "✅") + message,
            view=None,
        )

    @ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.edit_message(
            content=icons.custom("x_circle", "❌") + " Data deletion cancelled.",
            view=None,
        )


async def setup(bot):
    await bot.add_cog(PrivacyCenterCog(bot))
