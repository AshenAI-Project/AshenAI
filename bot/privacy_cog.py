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
        view = PrivacyView(uid, content=content)
        await interaction.response.send_message(view=view, ephemeral=True)


class PrivacyView(ui.LayoutView):
    """View for privacy center buttons."""

    def __init__(self, uid: int, bot=None, content: str = "### 🔒 Privacy Center"):
        """Build a V2 privacy card and its export/delete/cancel action row."""
        super().__init__(timeout=300)
        self.uid = uid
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
        moderation_case_rows = await db.fetchall(
            """SELECT guild_id, case_id,
                      CASE WHEN target_user_id=? THEN target_user_id ELSE NULL END AS target_user_id,
                      CASE WHEN target_user_id=? THEN target_name ELSE 'Other participant' END AS target_name,
                      CASE WHEN moderator_user_id=? THEN moderator_user_id ELSE 0 END AS moderator_user_id,
                      CASE WHEN moderator_user_id=? THEN moderator_name ELSE 'Other moderator' END AS moderator_name,
                      action, reason, duration_seconds, status, created_at, expires_at
               FROM moderation_cases
               WHERE target_user_id=? OR moderator_user_id=?
               ORDER BY created_at DESC LIMIT 500""",
            (self.uid, self.uid, self.uid, self.uid, self.uid, self.uid),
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
            moderation_cases=[dict(r) for r in moderation_case_rows],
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
            "OpenRouter OAuth credentials stored by AshenAI are removed with your local data. This does not revoke provider-side credentials copied or issued outside AshenAI. "
            "This cannot be undone. Click yes to confirm, or Cancel to stop.",
            view=DeleteConfirmView(self.uid),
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


async def delete_user_data(user_id: int, bot=None) -> bool:
    """Delete all local user-owned rows and encrypted credentials atomically.

    OpenRouter OAuth credentials and PKCE markers are local database records in
    this deployment. They are removed inside the same SQLite transaction as
    every other user-owned record; no separate pre-transaction mutation occurs.
    """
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

    # All local cleanup statements commit together. Subqueries keep template
    # child cleanup and installation snapshot scrubbing race-safe without
    # fetching owner IDs outside the transaction.
    statements: list[tuple[str, tuple]] = [
        (
            "DELETE FROM arena_votes WHERE user_id=? OR round_id IN "
            "(SELECT id FROM arena_rounds WHERE started_by=?)",
            (user_id, user_id),
        ),
        ("DELETE FROM arena_rounds WHERE started_by=?", (user_id,)),
        ("DELETE FROM dashboard_sessions WHERE discord_user_id=?", (str(user_id),)),
        ("DELETE FROM openrouter_oauth_sessions WHERE user_id=?", (user_id,)),
        ("DELETE FROM global_route_reservations WHERE user_id=?", (user_id,)),
        ("DELETE FROM global_media_usage WHERE user_id=?", (user_id,)),
        (
            "UPDATE guild_settings SET ai_owner_id=NULL, ai_provider=NULL, ai_model=NULL, "
            "allow_personal_fallback=0 WHERE ai_owner_id=?",
            (user_id,),
        ),
        (
            "DELETE FROM template_versions WHERE template_id IN "
            "(SELECT template_id FROM templates WHERE owner_id=?)",
            (user_id,),
        ),
        (
            "DELETE FROM template_submissions WHERE template_id IN "
            "(SELECT template_id FROM templates WHERE owner_id=?)",
            (user_id,),
        ),
        (
            "UPDATE template_installations SET snapshot_json=? WHERE template_id IN "
            "(SELECT template_id FROM templates WHERE owner_id=?)",
            (removed_template_json, user_id),
        ),
        (
            "UPDATE templates SET owner_id=0, name='Removed template', "
            "description='This template was removed by its owner.', category='removed', "
            "visibility='private', version=1, template_json=?, created_at=0, updated_at=? "
            "WHERE owner_id=?",
            (removed_template_json, int(time.time()), user_id),
        ),
        ("DELETE FROM template_favorites WHERE user_id=?", (user_id,)),
        ("DELETE FROM template_reviews WHERE user_id=?", (user_id,)),
        ("DELETE FROM template_reports WHERE reporter_id=?", (user_id,)),
        ("DELETE FROM template_submissions WHERE submitted_by=?", (user_id,)),
        ("DELETE FROM template_notifications WHERE recipient_id=?", (user_id,)),
        (
            "UPDATE template_notifications SET actor_id=0, "
            "message='A template was removed by its owner.' WHERE actor_id=?",
            (user_id,),
        ),
        ("UPDATE template_installations SET installed_by=0 WHERE installed_by=?", (user_id,)),
        ("UPDATE template_submissions SET reviewed_by=NULL WHERE reviewed_by=?", (user_id,)),
        ("UPDATE template_reports SET reviewed_by=NULL WHERE reviewed_by=?", (user_id,)),
        # Preserve guild audit context while removing the deleted user's identity and reason.
        (
            """UPDATE moderation_cases
               SET target_user_id=CASE WHEN target_user_id=? THEN NULL ELSE target_user_id END,
                   target_name=CASE WHEN target_user_id=? THEN 'Removed user' ELSE target_name END,
                   moderator_user_id=CASE WHEN moderator_user_id=? THEN 0 ELSE moderator_user_id END,
                   moderator_name=CASE WHEN moderator_user_id=? THEN 'Removed user' ELSE moderator_name END,
                   reason='Removed by user request', metadata_json='{}'
               WHERE target_user_id=? OR moderator_user_id=?""",
            (user_id, user_id, user_id, user_id, user_id, user_id),
        ),
    ]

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
        statements.append((f"DELETE FROM {table} WHERE {column}=?", (user_id,)))

    # Preserve other users' reports while removing the deleted owner's identity
    # and all published shared-character content.
    statements.append((
        "UPDATE shared_characters SET owner_id=0, name='Removed character', "
        "prompt='', avatar_url=NULL, status='removed', installs=0, created_at=0 "
        "WHERE owner_id=?",
        (user_id,),
    ))
    # User-specific settings are stored as namespaced metadata keys.
    statements.append((
        "DELETE FROM meta WHERE key LIKE ? OR key LIKE ?",
        (f"%:{user_id}", f"%:{user_id}:%"),
    ))
    # The namespace cleanup above removes all user-scoped OAuth/PKCE markers
    # together with the user's other settings.
    await db.execute_transaction(statements)
    return True

class DeleteConfirmView(ui.View):
    """Confirmation view for deleting all data."""

    def __init__(self, uid: int):
        """__init__ command."""
        super().__init__(timeout=60)
        self.uid = uid

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.uid:
            await interaction.response.send_message(
                "This deletion confirmation belongs to another user.", ephemeral=True
            )
            return False
        return True

    @ui.button(label="yes", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: ui.Button):
        # Defer the component update before the multi-table cleanup so Discord
        # does not expire the interaction while the SQLite transaction runs.
        await interaction.response.defer(ephemeral=True)
        # Delete all local data and stored OpenRouter OAuth credentials atomically.
        try:
            await delete_user_data(self.uid)
        except Exception:
            # The local transaction rolls back as a unit; never tell the user
            # that deletion succeeded when any statement failed.
            log.exception("privacy deletion transaction failed user=%s", self.uid)
            await interaction.edit_original_response(
                content=(
                    icons.custom("x_circle", "❌")
                    + " Data deletion could not be completed. The local database transaction was "
                    "rolled back, so your local records remain intact. Please retry "
                    "from /privacy or contact the server operator."
                ),
                view=None,
            )
            return
        message = (
            " Your local bot data and locally stored OpenRouter OAuth credentials have been deleted. Manage any provider-side keys separately in your OpenRouter account."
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
