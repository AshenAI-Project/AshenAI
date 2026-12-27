"""AshenAI entry point. Run: python main.py"""

import asyncio
import logging
import os
import subprocess
import sys
import time

import importlib.metadata
import discord
from discord.ext import commands

# ------------------------------------------------------------
# Step 1: Check dependencies BEFORE importing project modules.
# This only uses standard library (importlib.metadata, subprocess, sys).
# ------------------------------------------------------------

# These requirements are only needed by specific features and are imported
# lazily at the point of use. Failing to install one must not stop the bot from
# starting: the affected feature raises a clear error if it is actually used.
# cryptography, for example, has no prebuilt wheel on some platforms and needs
# a Rust toolchain to build from source.
DEFERRED_REQUIREMENTS = {
    "cryptography": (
        "encrypted credential storage (AES-256-GCM). Install a prebuilt wheel "
        "with `python -m pip install --only-binary=:all: 'cryptography>=42'`, "
        "or install Rust to build it from source"
    ),
}


def _extract_package_name(requirement: str) -> str:
    """Extract the bare package name from a requirements.txt line."""
    import re

    name = requirement.split(";")[0]
    name = re.split(r"\[", name)[0]
    name = re.split(r"(?:>=|<=|!=|==|~=|>|<)", name)[0]
    return name.strip()


def _is_package_installed(pkg_name: str) -> bool:
    """Check if a package is installed via importlib.metadata."""
    try:
        importlib.metadata.metadata(pkg_name)
        return True
    except importlib.metadata.PackageNotFoundError:
        return False


# Distribution names and Python import names are not always identical.
# Keep this mapping explicit rather than assuming pip package == import module.
IMPORT_NAMES = {
    "discord.py": "discord",
    "python-dotenv": "dotenv",
    "Pillow": "PIL",
    "nekosbest": "nekosbest",
    "aiohttp": "aiohttp",
    "cryptography": "cryptography",
}


def _import_name(pkg_name: str) -> str:
    return IMPORT_NAMES.get(pkg_name, pkg_name.replace("-", "_"))


def _try_import(mod_name: str) -> bool:
    """Try importing a module; return True on success."""
    try:
        __import__(mod_name)
        return True
    except ImportError:
        return False


def _install_with_requirement(req_line: str) -> bool:
    """Install a requirement, preferring prebuilt wheels over source builds."""
    try:
        subprocess.check_call(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--quiet",
                "--prefer-binary",
                req_line,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception as e:
        logging.getLogger("ashen.startup").warning(
            "Failed to install requirement %s: %s", req_line, e
        )
        return False


def _warn_deferred(req_line: str, pkg_name: str, problem: str) -> None:
    """Report a missing deferred requirement without blocking startup."""
    logging.getLogger("ashen.startup").warning(
        "Optional requirement '%s' is unavailable (%s): %s. "
        "Startup continues; affected features report this error when used.",
        req_line,
        problem,
        DEFERRED_REQUIREMENTS[pkg_name],
    )


def check_dependencies() -> bool:
    """Check all required packages from requirements.txt and install any that are missing.

    Returns True if all dependencies are satisfied after the check, False otherwise.
    """
    try:
        with open("requirements.txt", "r") as f:
            requirements = [
                line.split("#")[0].strip()
                for line in f
                if line.strip() and not line.startswith("#")
            ]
    except FileNotFoundError:
        logging.getLogger("ashen.startup").error("requirements.txt not found")
        return False

    all_good = True
    for req in requirements:
        pkg_name = _extract_package_name(req)
        module_name = _import_name(pkg_name)
        # A distribution can exist while its import is broken/incomplete. Check
        # both metadata and the actual module before accepting the environment.
        if _is_package_installed(pkg_name) and _try_import(module_name):
            continue
        # Missing distribution or import -> repair using the pinned requirement line
        if not _install_with_requirement(req):
            # Install failed; fall back to trying the bare name import
            if _try_import(module_name):
                continue  # module is available even if package metadata is missing
            if pkg_name in DEFERRED_REQUIREMENTS:
                _warn_deferred(req, pkg_name, "install failed")
                continue
            logging.getLogger("ashen.startup").error(
                "Dependency missing and could not be installed: %s", req
            )
            all_good = False
            continue
        # After attempted install, re-check importability
        if not _try_import(module_name):
            if pkg_name in DEFERRED_REQUIREMENTS:
                _warn_deferred(req, pkg_name, "installed but not importable")
                continue
            logging.getLogger("ashen.startup").error(
                "Dependency installed but not importable: %s", req
            )
            all_good = False
    return all_good


# -------------------- Run the dependency check now -----------------

if not check_dependencies():
    logging.getLogger("ashen.startup").error(
        "One or more required dependencies could not be installed. Exiting."
    )
    raise SystemExit(1)

import aiohttp
from discord import app_commands
from nekosbest import Client

# -------------------- Project imports (safe now) ---

import logging as _logging
import re as _re

_logging.basicConfig(
    level=_logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)


class RedactFilter(_logging.Filter):
    """Last line of defense: scrub anything that looks like a key or auth header from logs."""

    PATTERN = _re.compile(
        r"(sk-[A-Za-z0-9_\-]{8,}|gsk_[A-Za-z0-9]{8,}|AIza[0-9A-Za-z_\-]{8,}|Bearer\s+\S+)"
    )

    def filter(self, record: _logging.LogRecord) -> bool:
        record.msg = self.PATTERN.sub("[redacted]", record.getMessage())
        record.args = ()
        return True


for _handler in _logging.getLogger().handlers:
    _handler.addFilter(RedactFilter())


from bot import api as backend_api, chat, dashboard_relay, games, memory_center, reminders, webhooks
from bot import moderation
from core import config, db, emoji_upload, history, icons, qotd, site_runtime, status_extras


log = logging.getLogger("ashen")


async def on_app_command_error(
    interaction: discord.Interaction, error: app_commands.AppCommandError
) -> None:
    """Log slash-command failures and always return a private, safe reply."""
    command = getattr(interaction, "command", None)
    command_name = getattr(command, "name", None) or "unknown"
    user = getattr(interaction, "user", None)
    user_id = getattr(user, "id", None)
    original = getattr(error, "original", error)
    status = getattr(original, "status", None)
    if isinstance(original, app_commands.CommandOnCooldown):
        log.info(
            "slash command cooldown command=%s user=%s retry_after=%.1f",
            command_name,
            user_id,
            original.retry_after,
        )
        message = f"Please wait {original.retry_after:.1f}s before using this command again."
    else:
        log.exception(
            "slash command failed command=%s user=%s error=%s status=%s",
            command_name,
            user_id,
            type(original).__name__,
            status,
        )
        message = "Something went wrong. Try again in a moment."
    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
        log.exception("slash command error reply failed command=%s", command_name)


class AshenBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(
            command_prefix=commands.when_mentioned, intents=intents, help_command=None
        )
        self.tree.on_error = on_app_command_error
        self.http_session: aiohttp.ClientSession | None = None
        self.busy: set[int] = set()
        self.stops: dict[int, asyncio.Event] = {}
        self.started_at = time.time()
        self.sem = asyncio.Semaphore(3)
        self.api_runner = None
        self.dashboard_relay = None
        self.maint_task = None
        self.qotd_task = None
        self.reminder_task = None
        self.emoji_task = None
        self.nekos_client = Client()

    async def setup_hook(self):
        icons.load()
        log.info(
            "Discord token configured=%s test_guild=%s owner=%s",
            bool(config.DISCORD_TOKEN),
            bool(config.DEV_GUILD_ID),
            bool(config.OWNER_ID),
        )
        # The database and HTTP API are initialized in main() before Discord
        # login, so the public website/API can report health even if Discord is
        # temporarily unavailable.
        if os.getenv("SINGLE_HOST_MODE", "").strip().lower() not in {"1", "true", "yes"}:
            self.dashboard_relay = dashboard_relay.DashboardRelay(self.http_session)
            await self.dashboard_relay.start()
        else:
            self.dashboard_relay = None
            log.info("single-host mode: public API and website are served directly; Cloudflare relay is disabled")
        # Prepare and upload the complete bundled emoji pack in the background.
        # Startup and command registration must not wait on Discord's upload rate limits.
        self.emoji_task = asyncio.create_task(
            sync_discord_emoji(self), name="ashen-discord-emoji"
        )
        self.add_dynamic_items(
            chat.RegenBtn,
            chat.ShorterBtn,
            chat.MoreBtn,
            chat.DeleteBtn,
            chat.RateUpBtn,
            chat.RateDownBtn,
            chat.StopBtn,
            games.TriviaBtn,
            games.ArenaBtn,
        )
        await self.load_extension("bot.commands")
        await self.load_extension("bot.moderation")
        await self.load_extension("bot.mod_center")
        await self.load_extension("bot.server_center")
        await self.load_extension("bot.community")
        await self.load_extension("bot.games")
        await self.load_extension("bot.quiz")
        await self.load_extension("bot.code_helper")
        await self.load_extension("bot.memory_center")
        await self.load_extension("bot.style")
        await self.load_extension("bot.personality")
        await self.load_extension("bot.profiles")
        await self.load_extension("bot.profile_center")
        await self.load_extension("bot.privacy")
        await self.load_extension("bot.nekos")
        await self.load_extension("bot.media")
        await self.load_extension("bot.voice")
        log.info(
            "slash commands loaded=%s oauth_scope=applications.commands message_content=%s",
            len(self.tree.get_commands()),
            self.intents.message_content,
        )
        if config.DEV_GUILD_ID:
            guild = discord.Object(id=config.DEV_GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            guild_commands = await self.tree.sync(guild=guild)
            log.info("guild slash commands synced=%s", len(guild_commands))
        global_commands = await self.tree.sync()
        log.info("global slash commands synced=%s", len(global_commands))
        # Background maintenance is part of runtime behaviour, not just helper code.
        self.maint_task = asyncio.create_task(
            maintenance_loop(self), name="ashen-maintenance"
        )
        self.qotd_task = asyncio.create_task(qotd_loop(self), name="ashen-qotd")
        self.reminder_task = asyncio.create_task(
            reminders.reminder_loop(self), name="ashen-reminders"
        )

    async def on_ready(self):
        from core import logging as core_logging

        core_logging.getLogger("ashen").info(
            "Online as %s (AshenAI built-in AI gateway)", self.user
        )
        await self.change_presence(
            activity=discord.CustomActivity(name=status_extras.random_status_thought())
        )

    async def close(self):
        tasks = [
            task
            for task in (
                getattr(self, "maint_task", None),
                getattr(self, "qotd_task", None),
                getattr(self, "reminder_task", None),
                getattr(self, "emoji_task", None),
            )
            if task
        ]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        relay = getattr(self, "dashboard_relay", None)
        if relay:
            await relay.close()
            self.dashboard_relay = None
        api_runner = getattr(self, "api_runner", None)
        if api_runner:
            await api_runner.cleanup()
            self.api_runner = None
        if self.http_session:
            await self.http_session.close()
        owo_session = getattr(self, "_owo_effect_session", None)
        if owo_session is not None and owo_session is not self.http_session and not owo_session.closed:
            await owo_session.close()
        await self.nekos_client.close()
        webhooks.clear_webhook_cache()
        db.close()
        await super().close()


async def sync_discord_emoji(bot):
    """Prepare the original emoji archive and sync every supported Discord emoji."""
    from pathlib import Path
    from scripts.extract_discord_assets import extract, stage_animated_expressions

    root = Path(__file__).resolve().parent
    archive = root / "website" / "ashenai-assets.zip"
    asset_dir = emoji_upload.ASSETS
    animated_dir = root / "bot" / "assets" / "discord-emoji-expressions-animated"
    try:
        if archive.is_file() and (not asset_dir.is_dir() or not any(asset_dir.iterdir())):
            prepared = await asyncio.to_thread(extract, archive, asset_dir)
            log.info("prepared %s Discord emoji assets from source archive", len(prepared))

        # Stage validated GIFs under a separate namespace so they never
        # collide with any existing ai_emoji_* expression names.
        animated_names = await asyncio.to_thread(
            stage_animated_expressions, animated_dir, asset_dir
        )
        log.info("prepared %s animated AshenAI expression emoji", len(animated_names))

        count = await emoji_upload.sync(
            session=bot.http_session,
            token=config.DISCORD_TOKEN,
            essentials=False,
            force=True,
        )
        log.info("Discord emoji sync finished; %s emoji available", count)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        log.warning("Discord emoji sync failed safely: %s", type(exc).__name__)


async def qotd_loop(bot):
    """Post the question of the day once a day at 12:00 UTC (guide B5)."""
    log = logging.getLogger("ashen.qotd")
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            await asyncio.sleep(qotd.seconds_until_noon(time.time()))
            today = time.strftime("%Y-%m-%d", time.gmtime())
            row = await db.fetchone("SELECT value FROM meta WHERE key='qotd_posted'")
            if row and row["value"] == today:
                continue
            sent = 0
            for gs in await db.fetchall(
                "SELECT guild_id, qotd_channel_id, qotd_index FROM guild_settings "
                "WHERE qotd_channel_id IS NOT NULL"
            ):
                question, nxt = qotd.next_question(gs["qotd_index"] or 0)
                ch = bot.get_channel(gs["qotd_channel_id"])
                if ch is None:
                    continue
                try:
                    await ch.send(
                        icons.custom("spark", "🌅")
                        + f" **Question of the day**\n\n{question}"
                    )
                    sent += 1
                except discord.HTTPException:
                    log.warning("QOTD send failed in guild %s", gs["guild_id"])
                    continue
                await db.execute(
                    "UPDATE guild_settings SET qotd_index=? WHERE guild_id=?",
                    (nxt, gs["guild_id"]),
                )
            await db.execute(
                "INSERT INTO meta(key, value) VALUES('qotd_posted', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (today,),
            )
            if sent:
                log.info("QOTD posted to %s server(s)", sent)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("qotd loop failed; will retry next hour")
            await asyncio.sleep(3600)


async def maintenance_loop(bot):
    """Delete expired history daily (guide F2), prune stale rows, VACUUM monthly."""
    log = logging.getLogger("ashen.maintenance")
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            removed = await history.purge_expired()
            if removed:
                log.info("retention: removed %s expired messages", removed)
            now_ts = int(time.time())
            expired_cases = await moderation.purge_expired_cases(now_ts)
            if expired_cases:
                log.info("moderation retention: removed %s expired case(s)", expired_cases)
            expired_notes = await memory_center.purge_expired_notes(now_ts)
            if expired_notes:
                log.info("notes retention: removed %s expired note(s)", expired_notes)
            stale = await db.execute("DELETE FROM games WHERE expires_at<?", (now_ts,))
            stale += await db.execute(
                "DELETE FROM arena_rounds WHERE revealed=0 AND created_at<?",
                (now_ts - 3600,),
            )
            if stale:
                log.info("games: pruned %s expired row(s)", stale)
            await db.execute(
                "DELETE FROM answer_meta WHERE created_at<?", (now_ts - 90 * 86400,)
            )
            row = await db.fetchone("SELECT value FROM meta WHERE key='last_vacuum'")
            last = int(row["value"]) if row and row["value"] else 0
            if time.time() - last > 30 * 86400:
                await db.execute("VACUUM")
                await db.execute(
                    "INSERT INTO meta(key, value) VALUES('last_vacuum', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (str(int(time.time())),),
                )
                log.info("VACUUM done")
            # This is daily maintenance; without this sleep the loop spins continuously.
            await asyncio.sleep(24 * 3600)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("maintenance failed; will retry tomorrow")
            await asyncio.sleep(24 * 3600)


def main():
    if not config.DISCORD_TOKEN:
        raise SystemExit(
            "DISCORD_TOKEN is missing. Copy .env.example to .env and fill it in."
        )

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    for handler in logging.getLogger().handlers:
        handler.addFilter(RedactFilter())

    single_host = os.getenv("SINGLE_HOST_MODE", "").strip().lower() in {"1", "true", "yes"}
    if single_host:
        public_base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
        if not public_base.startswith("https://"):
            raise SystemExit("SINGLE_HOST_MODE requires PUBLIC_BASE_URL to be the HTTPS Wispbyte subdomain.")
        api_port = int(os.getenv("API_PORT") or os.getenv("PORT") or "9002")
        os.environ["API_HOST"] = "0.0.0.0"
        os.environ["ASHENAI_SITE_DIR"] = site_runtime.ensure_site()
        os.environ["DASHBOARD_API_BASE_URL"] = public_base
        os.environ["DASHBOARD_WEB_ORIGIN"] = public_base
        os.environ["DASHBOARD_ORIGINS"] = public_base
        os.environ["DISCORD_OAUTH_REDIRECT_URI"] = public_base + "/auth/discord/callback"
        os.environ["OPENROUTER_OAUTH_REDIRECT_URI"] = public_base + "/oauth/callback"
        os.environ["OPENROUTER_OAUTH_GATEWAY_URL"] = f"http://127.0.0.1:{api_port}"
        config.OPENROUTER_OAUTH_GATEWAY_URL = os.environ["OPENROUTER_OAUTH_GATEWAY_URL"]
        log.info("single-host stack ready: website, dashboard API, OAuth and AshenAI shares one Wispbyte server")

    async def run() -> None:
        bot = AshenBot()
        try:
            # Start persistent services before attempting Discord authentication.
            # This keeps /healthz and the dashboard listener available when the
            # Discord gateway is temporarily unavailable or the token is rejected.
            config.master_key()  # fail fast with a clear message if MASTER_KEY is wrong
            await db.init()
            bot.http_session = aiohttp.ClientSession()
            bot.api_runner = await backend_api.start_api(bot)
            try:
                await bot.start(config.DISCORD_TOKEN)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception(
                    "Discord startup failed; keeping the AshenAI HTTP API online error=%s",
                    type(exc).__name__,
                )
                # Keep the public health/dashboard listener alive so a Discord
                # authentication or gateway failure is visible as bot_ready=false
                # instead of taking the whole Wispbyte web service offline.
                await asyncio.Event().wait()
        finally:
            await bot.close()

    asyncio.run(run())


if __name__ == "__main__":
    main()
