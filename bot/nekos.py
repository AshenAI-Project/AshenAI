"""Natural-language `ash <action>` reaction-GIF triggers."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import random
import re
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp
from typing import Any, ClassVar

import discord
from discord.ext import commands

from core import icons
from nekosbest import APIError, Client, ClientError, NotFound

from bot.webhooks import DEFAULT_AVATAR_URL, send_webhook_or_reply
from bot.owo_effects import AVATAR_ACTIONS, AVATAR_CATEGORY_MEMES, AVATAR_CATEGORY_OVERLAYS, EffectCard, handle_avatar_action

log = logging.getLogger("ashen.nekos")

EMBER_COLOR = 0xE8590C

# Friendly names nekos.best does not use, mapped onto the closest real
# category so `ash <action>` still fetches a GIF.
ACTION_ALIASES: dict[str, str] = {
    "boop": "poke",
    "bully": "bonk",
    "deredere": "smile",
    "greet": "wave",
    "grin": "smile",
    "handholding": "handhold",
    "hold": "carry",
    "insult": "baka",
    "kill": "shoot",
    "lewd": "blush",
    "lick": "bite",
    "pats": "pat",
    "scoff": "smug",
    "sleepy": "sleep",
    "snuggle": "cuddle",
    "thonking": "think",
    "thumbs": "thumbsup",
    "thinking": "think",
    "triggered": "angry",
}

# Every nekos.best GIF category; its neko/waifu/husbando/kitsune PNGs are
# not reaction GIFs.
GIF_CATEGORIES: frozenset[str] = frozenset(
    {
        "angry",
        "baka",
        "bite",
        "bleh",
        "blowkiss",
        "blush",
        "bonk",
        "bored",
        "carry",
        "clap",
        "confused",
        "cry",
        "cuddle",
        "dance",
        "facepalm",
        "feed",
        "handhold",
        "handshake",
        "happy",
        "highfive",
        "hug",
        "kabedon",
        "kick",
        "kiss",
        "lappillow",
        "laugh",
        "lurk",
        "nod",
        "nom",
        "nope",
        "nya",
        "pat",
        "peck",
        "poke",
        "pout",
        "punch",
        "run",
        "salute",
        "shake",
        "shocked",
        "shoot",
        "shrug",
        "sip",
        "slap",
        "sleep",
        "smile",
        "smug",
        "spin",
        "stare",
        "tableflip",
        "teehee",
        "think",
        "thumbsup",
        "tickle",
        "wag",
        "wave",
        "wink",
        "yawn",
        "yeet",
    }
)

# Every name accepted after `ash`: all GIF categories plus the aliases.
ASH_REACTION_ACTIONS: frozenset[str] = GIF_CATEGORIES | frozenset(ACTION_ALIASES)
ASH_ACTIONS: frozenset[str] = ASH_REACTION_ACTIONS | AVATAR_ACTIONS


def resolve_action(action: str) -> str:
    """Map an accepted action name onto its nekos.best category."""
    return ACTION_ALIASES.get(action, action)


ASH_TRIGGER_RE = re.compile(
    r"^ash\s+(?P<action>[a-zA-Z_]+)(?:\s+(?P<rest>.*))?$",
    re.IGNORECASE | re.DOTALL,
)

# Custom GIF media for every `ash <action>` trigger.
# Add local GIFs under assets/gifs/<action>/*.gif or assets/gifs/shared/*.gif.
# HTTPS URLs can be configured per action in ASH_GIF_URLS; shared URLs work for all.
ASH_GIF_ROOT = Path(__file__).resolve().parent.parent / "assets" / "gifs"
ASH_GIF_URLS: dict[str, tuple[str, ...]] = {
    # "hug": ("https://your-cdn.example.com/hug.gif",),
    # "dance": ("https://your-cdn.example.com/dance.gif",),
    # "shared": ("https://your-cdn.example.com/reaction.gif",),
}
MAX_CUSTOM_HUG_GIF_BYTES = 8 * 1024 * 1024
# Backwards-compatible aliases for existing deployments that used hug-only config.
HUG_GIF_DIR = ASH_GIF_ROOT / "hug"
HUG_GIF_URLS: tuple[str, ...] = ASH_GIF_URLS.get("hug", ())


async def _read_configured_gif_source(
    kind: str, source: Path | str, session: aiohttp.ClientSession | None
) -> bytes | None:
    """Read one local or HTTPS GIF with size and signature validation."""
    if kind == "file":
        try:
            if source.stat().st_size > MAX_CUSTOM_HUG_GIF_BYTES:
                return None
            data = await asyncio.to_thread(source.read_bytes)
        except OSError as exc:
            log.warning("configured ash GIF read failed: %s", type(exc).__name__)
            return None
    else:
        if session is None:
            return None
        parsed = urlsplit(str(source))
        if parsed.scheme != "https" or not parsed.hostname:
            return None
        try:
            timeout = aiohttp.ClientTimeout(total=12)
            async with session.get(str(source), timeout=timeout, allow_redirects=False) as response:
                if response.status != 200:
                    return None
                if response.content_length and response.content_length > MAX_CUSTOM_HUG_GIF_BYTES:
                    return None
                chunks = []
                size = 0
                async for chunk in response.content.iter_chunked(64 * 1024):
                    size += len(chunk)
                    if size > MAX_CUSTOM_HUG_GIF_BYTES:
                        return None
                    chunks.append(chunk)
                data = b"".join(chunks)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            return None
    return data if data.startswith((b"GIF87a", b"GIF89a")) else None


async def load_configured_action_gif(
    action: str, session: aiohttp.ClientSession | None
) -> bytes | None:
    """Randomly pick an action-specific or shared local/remote GIF."""
    action = action.lower()
    choices: list[tuple[str, Path | str]] = []
    for folder in (ASH_GIF_ROOT / action, ASH_GIF_ROOT / "shared"):
        if folder.is_dir():
            choices.extend(("file", path) for path in folder.glob("*.gif") if path.is_file())
    urls = (*ASH_GIF_URLS.get(action, ()), *ASH_GIF_URLS.get("shared", ()))
    choices.extend(("url", url) for url in urls if isinstance(url, str) and url.strip())

    # Retain the previous hug directory and URL tuple as migration fallbacks.
    if action == "hug":
        if HUG_GIF_DIR != ASH_GIF_ROOT / "hug" and HUG_GIF_DIR.is_dir():
            choices.extend(("file", path) for path in HUG_GIF_DIR.glob("*.gif") if path.is_file())
        choices.extend(("url", url) for url in HUG_GIF_URLS if isinstance(url, str) and url.strip())

    if not choices:
        return None
    random.shuffle(choices)
    for kind, source in choices:
        data = await _read_configured_gif_source(kind, source, session)
        if data:
            return data
    return None


async def load_configured_hug_gif(
    session: aiohttp.ClientSession | None,
) -> bytes | None:
    """Backward-compatible wrapper for older callers."""
    return await load_configured_action_gif("hug", session)


def parse_ash_trigger(content: str | None) -> tuple[str, str] | None:
    """Return `(action, target_or_text)` for `ash <action> [@target / text]`."""
    if not content:
        return None
    match = ASH_TRIGGER_RE.match(content.strip())
    if not match:
        return None
    action = match.group("action").lower()
    if action not in ASH_ACTIONS:
        return None
    rest = (match.group("rest") or "").strip()
    return action, rest


# Every accepted action appears in exactly one help category. Friendly aliases
# remain visible so users can discover every supported trigger.
ASH_ACTION_CATEGORIES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("Affection & Care", "animated_heart_eyes", "", (
        "bite", "blowkiss", "blush", "carry", "cuddle", "feed",
        "handhold", "handholding", "hug", "kiss", "lappillow", "lick",
        "nom", "pat", "pats", "peck", "snuggle", "tickle",
    )),
    ("Greetings & Social", "animated_wink", "", (
        "clap", "greet", "handshake", "highfive", "salute", "wave",
    )),
    ("Emotions & Expressions", "animated_smile", "", (
        "angry", "baka", "bleh", "bored", "confused", "cry",
        "deredere", "facepalm", "grin", "happy", "laugh", "lewd",
        "lurk", "nope", "nya", "pout", "shocked", "sleepy", "smile",
        "smug", "stare", "teehee", "think", "thinking", "thonking",
        "triggered", "wink", "yawn", "sleep",
    )),
    ("Playful & Mischief", "animated_silly", "", (
        "boop", "bonk", "bully", "kabedon", "poke", "scoff",
        "insult", "spin", "tableflip", "wag", "yeet",
    )),
    ("Action & Combat", "animated_rage", "", (
        "kick", "kill", "punch", "shoot", "slap",
    )),
    ("Movement & Fun", "animated_happy", "", (
        "dance", "run", "shake",
    )),
    ("Gestures & Reactions", "animated_shrug", "", (
        "hold", "nod", "shrug", "sip", "thumbs", "thumbsup",
    )),
)


def _categorized_action_lines() -> list[str]:
    """Render the action catalog with AshenAI's uploaded expression emojis."""
    lines: list[str] = []
    for title, asset, fallback, actions in ASH_ACTION_CATEGORIES:
        emoji = icons.custom(asset, "")
        rendered = " · ".join(f"`{action}`" for action in actions)
        lines.append(f"{emoji} **{title}**\n{rendered}")
    return lines


def ash_help_text() -> str:
    """Categorized `ash help` reply listing every accepted action."""
    intro = (
        f"{icons.custom('logo_flame', '')} **AshenAI • Reaction Actions**\n"
        f"Browse all **{len(ASH_ACTIONS)} actions** by category.\n\n"
    )
    catalog = "\n\n".join(_categorized_action_lines())
    usage = (
        "\n\n**How to use**\n"
        "`ash hug @friend / hi` — target a user and add a message.\n"
        "`ash dance` — use an action without a target.\n"
        "Type `ash help` any time to see this catalog."
    )
    return intro + catalog + usage

ASH_HELP_CATEGORIES = (
    ("Avatar Overlays & GIFs", "animated_heart_eyes", tuple(AVATAR_CATEGORY_OVERLAYS)),
    ("Filters, Ship & Memes", "spark", tuple(AVATAR_CATEGORY_MEMES)),
    *((name, asset, actions) for name, asset, _fallback, actions in ASH_ACTION_CATEGORIES),
)


def _ash_help_overview() -> str:
    counts = " | ".join(f"{name}: {len(actions)}" for name, _asset, actions in ASH_HELP_CATEGORIES)
    return (
        f"**AshenAI - {len(ASH_ACTIONS)} ash actions**\n"
        f"{len(ASH_HELP_CATEGORIES)} categories: {counts}\n\n"
        "**Examples**\n"
        "`ash headpat @friend`  |  `ash ship @friend`  |  `ash hug @friend / hi`"
    )


class AshHelpSelect(discord.ui.Select):
    def __init__(self, view: "AshHelpView"):
        options = [discord.SelectOption(label="Overview", value="overview", default=view.category == "overview")]
        for index, (name, asset, actions) in enumerate(ASH_HELP_CATEGORIES):
            options.append(discord.SelectOption(
                label=name[:100], value=str(index), description=f"{len(actions)} actions",
                default=view.category == str(index), emoji=icons.emoji(asset),
            ))
        super().__init__(
            placeholder="Choose an action category...", min_values=1, max_values=1,
            options=options, custom_id=f"ash_help:{view.owner_id}:{uuid.uuid4().hex[:10]}",
        )
        self.parent_view = view

    async def callback(self, interaction: discord.Interaction):
        view = self.parent_view
        if interaction.user.id != view.owner_id:
            await interaction.response.send_message("This ash help menu belongs to another user. Run `ash help` to open your own.", ephemeral=True)
            return
        selected = self.values[0]
        await interaction.response.edit_message(view=AshHelpView(view.owner_id, selected))


class AshHelpView(discord.ui.LayoutView):
    """Author-scoped Components V2 help card for all ash action categories."""
    def __init__(self, owner_id: int, category: str = "overview"):
        super().__init__(timeout=300)
        self.owner_id = int(owner_id)
        self.category = category
        if category == "overview":
            content = _ash_help_overview()
        else:
            try:
                name, asset, actions = ASH_HELP_CATEGORIES[int(category)]
            except (ValueError, IndexError):
                self.category = "overview"
                content = _ash_help_overview()
            else:
                decoration = icons.custom(asset, "")
                command_list = "  ".join(f"`ash {action}`" for action in actions)
                content = f"{decoration + ' ' if decoration else ''}**{name}**\n{command_list}"
        self.add_item(discord.ui.Container(
            discord.ui.TextDisplay(f"**AshenAI - Ash Actions**\n{content}"),
            discord.ui.ActionRow(AshHelpSelect(self)),
        ))


def _truncate(value: Any, limit: int) -> str:
    return str(value).strip()[:limit]


def _author_name(message: discord.Message) -> str:
    author = getattr(message, "author", None)
    name = (
        getattr(author, "display_name", None)
        or getattr(author, "name", None)
        or "Someone"
    )
    return _truncate(name, 200)


def _author_icon_url(message: discord.Message) -> str | None:
    author = getattr(message, "author", None)
    display_avatar = getattr(author, "display_avatar", None)
    avatar_url = getattr(display_avatar, "url", None)
    if avatar_url:
        return str(avatar_url)
    avatar_url = getattr(author, "avatar_url", None)
    return str(avatar_url) if avatar_url else None


def _target_from_rest(rest: str, message: discord.Message) -> str | None:
    """Find a leading user target in `@target`, `<@id>`, or `@target / text`."""
    rest = rest.strip()
    if not rest:
        return None

    mentions = list(getattr(message, "mentions", None) or [])
    match = re.match(
        r"^(?:(?P<mention><@!?(?P<id>\d+)>)|(?P<handle>@[\w.\-]+))"
        r"(?:\s+/\s*.*|\s+.*)?$",
        rest,
        re.DOTALL,
    )
    if not match:
        return None

    handle = match.group("handle")
    if handle:
        return _truncate(handle.lstrip("@"), 200)

    mention_id = match.group("id")
    for user in mentions:
        if str(getattr(user, "id", "")) == mention_id:
            name = getattr(user, "display_name", None) or getattr(user, "name", None)
            if name:
                return _truncate(name, 200)
    return None


ACTION_PHRASES: dict[str, tuple[str, str]] = {
    "angry": ("{author} is angry!!", "{author} is angry at {target}!!"),
    "baka": ("{author} says baka!!", "{author} calls {target} baka!!"),
    "bite": ("{author} is biting!!", "{author} bites {target}!!"),
    "bleh": ("{author} goes bleh!!", "{author} blehs at {target}!!"),
    "blowkiss": (
        "{author} blows a kiss!!",
        "{author} blows a kiss to {target}!!",
    ),
    "blush": ("{author} is blushing!!", "{author} blushes at {target}!!"),
    "boop": ("{author} goes for a boop!!", "{author} boops {target}!!"),
    "bonk": ("{author} is bonking!!", "{author} bonks {target}!!"),
    "bored": ("{author} is bored!!", "{author} is bored with {target}!!"),
    "bully": ("{author} is bullying!!", "{author} bullies {target}!!"),
    "carry": ("{author} is carrying!!", "{author} carries {target}!!"),
    "clap": ("{author} is clapping!!", "{author} claps for {target}!!"),
    "confused": ("{author} is confused!!", "{author} is confused by {target}!!"),
    "cry": ("{author} is crying!!", "{author} cries on {target}!!"),
    "cuddle": ("{author} is cuddling!!", "{author} cuddles {target}!!"),
    "dance": ("{author} is dancing!!", "{author} dances with {target}!!"),
    "deredere": ("{author} goes deredere!!", "{author} gets deredere with {target}!!"),
    "facepalm": ("{author} facepalms!!", "{author} facepalms at {target}!!"),
    "feed": ("{author} is feeding!!", "{author} feeds {target}!!"),
    "greet": ("{author} greets!!", "{author} greets {target}!!"),
    "grin": ("{author} grins!!", "{author} grins at {target}!!"),
    "handhold": ("{author} holds hands!!", "{author} holds {target}'s hand!!"),
    "handholding": (
        "{author} holds hands!!",
        "{author} holds hands with {target}!!",
    ),
    "handshake": (
        "{author} shakes hands!!",
        "{author} shakes hands with {target}!!",
    ),
    "happy": ("{author} is happy!!", "{author} is happy with {target}!!"),
    "highfive": (
        "{author} goes for a high five!!",
        "{author} high-fives {target}!!",
    ),
    "hold": ("{author} is holding on!!", "{author} holds {target}!!"),
    "hug": ("{author} shares a hug!!", "{author} hugs {target}!!"),
    "insult": ("{author} throws shade!!", "{author} insults {target}!!"),
    "kabedon": ("{author} kabedons!!", "{author} kabedons {target}!!"),
    "kick": ("{author} kicks!!", "{author} kicks {target}!!"),
    "kill": ("{author} is out for the kill!!", "{author} goes after {target}!!"),
    "kiss": ("{author} is kissing!!", "{author} kisses {target}!!"),
    "lappillow": (
        "{author} offers a lap pillow!!",
        "{author} shares a lap pillow with {target}!!",
    ),
    "laugh": ("{author} is laughing!!", "{author} laughs with {target}!!"),
    "lewd": (
        "{author} is getting flustered!!",
        "{author} gets flustered with {target}!!",
    ),
    "lick": ("{author} is licking!!", "{author} licks {target}!!"),
    "lurk": ("{author} is lurking!!", "{author} lurks near {target}!!"),
    "nod": ("{author} nods!!", "{author} nods at {target}!!"),
    "nom": ("{author} is nomming!!", "{author} noms {target}!!"),
    "nope": ("{author} says nope!!", "{author} nopes at {target}!!"),
    "nya": ("{author} says nya!!", "{author} nyas at {target}!!"),
    "pat": ("{author} is patting!!", "{author} pats {target}!!"),
    "pats": ("{author} is patting!!", "{author} pats {target}!!"),
    "peck": ("{author} pecks!!", "{author} pecks {target}!!"),
    "poke": ("{author} pokes!!", "{author} pokes {target}!!"),
    "pout": ("{author} is pouting!!", "{author} pouts at {target}!!"),
    "punch": ("{author} throws a punch!!", "{author} punches {target}!!"),
    "run": ("{author} is running!!", "{author} runs from {target}!!"),
    "salute": ("{author} salutes!!", "{author} salutes {target}!!"),
    "scoff": ("{author} scoffs!!", "{author} scoffs at {target}!!"),
    "shake": ("{author} shakes head no!!", "{author} shakes head at {target}!!"),
    "shocked": ("{author} is shocked!!", "{author} is shocked by {target}!!"),
    "shoot": ("{author} takes aim!!", "{author} shoots at {target}!!"),
    "shrug": ("{author} shrugs!!", "{author} shrugs at {target}!!"),
    "sip": ("{author} takes a sip!!", "{author} sips with {target}!!"),
    "slap": ("{author} slaps!!", "{author} slaps {target}!!"),
    "sleep": ("{author} is sleeping!!", "{author} sleeps on {target}!!"),
    "sleepy": ("{author} is nodding off!!", "{author} dozes on {target}!!"),
    "smile": ("{author} smiles!!", "{author} smiles at {target}!!"),
    "smug": ("{author} is smug!!", "{author} is smug at {target}!!"),
    "snuggle": ("{author} is snuggling!!", "{author} snuggles {target}!!"),
    "spin": ("{author} spins around!!", "{author} spins with {target}!!"),
    "stare": ("{author} stares!!", "{author} stares at {target}!!"),
    "tableflip": (
        "{author} flips the table!!",
        "{author} flips the table at {target}!!",
    ),
    "teehee": ("{author} teehees!!", "{author} teehees at {target}!!"),
    "think": ("{author} is thinking!!", "{author} is thinking about {target}!!"),
    "thonking": ("{author} is thonking!!", "{author} is thonking about {target}!!"),
    "thumbs": ("{author} gives a thumbs up!!", "{author} gives {target} a thumbs up!!"),
    "thumbsup": (
        "{author} gives a thumbs up!!",
        "{author} gives {target} a thumbs up!!",
    ),
    "tickle": ("{author} is tickling!!", "{author} tickles {target}!!"),
    "thinking": ("{author} is thinking!!", "{author} is thinking about {target}!!"),
    "triggered": ("{author} is triggered!!", "{author} is triggered by {target}!!"),
    "wag": ("{author} wags happily!!", "{author} wags at {target}!!"),
    "wave": ("{author} waves!!", "{author} waves at {target}!!"),
    "wink": ("{author} winks!!", "{author} winks at {target}!!"),
    "yawn": ("{author} yawns!!", "{author} yawns at {target}!!"),
    "yeet": ("{author} is about to yeet!!", "{author} yeets {target}!!"),
}


def build_gif_embed(
    action: str,
    rest: str,
    result: Any,
    *,
    message: discord.Message | None = None,
    image_url: str | None = None,
) -> discord.Embed:
    """Build an ultra-minimal full-width reaction-GIF card."""
    message = message or SimpleMessage()
    author = _author_name(message)
    target = _target_from_rest(rest, message)
    solo, with_target = ACTION_PHRASES.get(
        action,
        ("{author} reacts!!", "{author} reacts with {target}!!"),
    )
    template = with_target if target else solo
    action_line = template.format(author=author, target=target or "")

    embed = discord.Embed(color=EMBER_COLOR)
    embed.set_author(
        name=_truncate(action_line, 256), icon_url=_author_icon_url(message)
    )
    url = image_url or getattr(result, "url", None)
    if url:
        embed.set_image(url=url)
    return embed


class SimpleMessage:
    """Minimal message shape for direct `build_gif_embed` callers."""

    author = None
    mentions: ClassVar[list[Any]] = []



MAX_REACTION_GIF_BYTES = 8 * 1024 * 1024


async def download_reaction_gif(session: aiohttp.ClientSession, url: str) -> bytes | None:
    """Download a validated GIF for native Discord attachment rendering.

    Attachment rendering gives the animation a larger media presentation.
    On CDN errors, oversized files, or non-GIF responses, callers retain the
    normal remote-image embed fallback.
    """
    if not isinstance(url, str):
        return None
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not (
        parsed.hostname == "nekos.best"
        or (parsed.hostname and parsed.hostname.endswith(".nekos.best"))
    ):
        return None
    try:
        timeout = aiohttp.ClientTimeout(total=12)
        async with session.get(url, timeout=timeout, allow_redirects=False) as response:
            final_host = urlsplit(str(response.url)).hostname
            if final_host != "nekos.best" and not (
                final_host and final_host.endswith(".nekos.best")
            ):
                return None
            if response.status != 200:
                return None
            if response.content_length and response.content_length > MAX_REACTION_GIF_BYTES:
                return None
            chunks = []
            size = 0
            async for chunk in response.content.iter_chunked(64 * 1024):
                size += len(chunk)
                if size > MAX_REACTION_GIF_BYTES:
                    return None
                chunks.append(chunk)
            data = b"".join(chunks)
            if not data.startswith((b"GIF87a", b"GIF89a")):
                return None
            return data
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        return None


async def _reply(message: discord.Message, text: str) -> None:
    try:
        await send_webhook_or_reply(
            message,
            text,
            username="AshenAI",
            avatar_url=DEFAULT_AVATAR_URL,
            allowed_mentions=discord.AllowedMentions(replied_user=False),
        )
    except Exception as exc:  # noqa: BLE001 - optional error reply must not crash on_message
        log.warning(
            "ash GIF error reply failed error=%s status=%s",
            type(exc).__name__,
            getattr(exc, "status", None),
        )



OWO_CATEGORIES = frozenset(["animal_cat","animal_dog","awoo","baka","bang","banghead","bite","blush","capybara","clagwimoth","cry","cuddle","dab","dance","delet_this","deredere","discord_memes","facedesk","gaming","greet","handholding","highfive","hug","initial_d","insult","jojo","kemonomimi","kiss","lewd","lick","megumin","nani","neko","nom","otter","owo","pat","poi","poke","pout","punch","quokka","rem","roll","shrug","slap","sleepy","smile","smug","stare","sumfuk","teehee","thinking","thumbsup","tickle","trap","triggered","waifu","wag","waifu_insult","wasted","wombat","nsfw"])
OWO_STATIC_CATEGORIES = frozenset(["animal_cat","animal_dog","awoo","capybara","delet_this","deredere","discord_memes","gaming","insult","kemonomimi","lewd","megumin","neko","nsfw","otter","owo","quokka","rem","trap","waifu","waifu_insult","wombat"])
OWO_CUSTOM_CATEGORIES = frozenset(["bang","banghead","clagwimoth","dab","delet_this","deredere","gaming","greet","initial_d","insult","jojo","lewd","nani","owo","poi","quokka","rem","roll","sumfuk","teehee","thinking","triggered","waifu_insult","wasted","wombat"])
OWO_ACTIONS = OWO_CATEGORIES | {"waifu"}
ASH_ACTIONS = ASH_ACTIONS | OWO_ACTIONS
ASH_HELP_CATEGORIES = ASH_HELP_CATEGORIES + (("OwO Images & Waifu", "image", tuple(sorted(OWO_ACTIONS))),)
CUSTOM_GIFS_PATH = Path(__file__).resolve().parent.parent / "custom_gifs.json"
CUSTOM_GIFS_STARTER = {tag: [] for tag in sorted(OWO_CUSTOM_CATEGORIES)}
CUSTOM_GIFS: dict[str, list[str]] = {}
OWO_PICS_TAGS = frozenset({"awoo", "megumin", "trap", "waifu", "neko", "blush", "cry", "cuddle", "dance", "highfive", "hug", "kiss", "lick", "nom", "pat", "poke", "slap", "smile", "smug", "tickle"})
NEKOS_BEST_TAGS = frozenset({"baka", "bite", "blush", "cry", "cuddle", "dance", "facedesk", "handholding", "highfive", "hug", "kiss", "lick", "neko", "nom", "pat", "poke", "pout", "punch", "shrug", "slap", "sleepy", "smile", "smug", "stare", "thumbsup", "tickle", "wag", "waifu"})
NEKOS_BEST_ENDPOINTS = {"facedesk": "facepalm", "handholding": "handhold", "sleepy": "sleep"}
WAIFU_IM_TAGS = frozenset({"waifu", "neko", "megumin", "kemonomimi", "lewd"})
AVAILABLE_IMAGE_TYPES = "Available Image Types:\n" + ", ".join(f"`{tag}`" for tag in ["animal_cat","animal_dog","awoo","baka","bang","banghead","bite","blush","capybara","clagwimoth","cry","cuddle","dab","dance","delet_this","deredere","discord_memes","facedesk","gaming","greet","handholding","highfive","hug","initial_d","insult","jojo","kemonomimi","kiss","lewd","lick","megumin","nani","neko","nom","otter","owo","pat","poi","poke","pout","punch","quokka","rem","roll","shrug","slap","sleepy","smile","smug","stare","sumfuk","teehee","thinking","thumbsup","tickle","trap","triggered","waifu","wag","waifu_insult","wasted","wombat","nsfw"]) + chr(10) + "*Some types will not work on pic*"
NSFW_CHANNEL_MESSAGE = "🔞 This command can only be used in an Age-Restricted (NSFW) channel."

def load_custom_gifs() -> dict[str, list[str]]:
    global CUSTOM_GIFS
    try:
        if not CUSTOM_GIFS_PATH.exists():
            CUSTOM_GIFS_PATH.write_text(json.dumps(CUSTOM_GIFS_STARTER, indent=2) + chr(10), encoding="utf-8")
        raw = json.loads(CUSTOM_GIFS_PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("custom_gifs.json must contain an object")
        loaded = {}
        for tag, values in raw.items():
            if tag not in OWO_CUSTOM_CATEGORIES or not isinstance(values, list):
                continue
            loaded[tag] = [v.strip() for v in values if isinstance(v, str) and v.strip().startswith("https://") and len(v) <= 2048][:50]
        CUSTOM_GIFS = loaded
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        log.warning("custom GIF config load failed error=%s", type(exc).__name__)
        CUSTOM_GIFS = {}
    return CUSTOM_GIFS

def _nsfw_channel_allowed(channel) -> bool:
    if isinstance(channel, discord.TextChannel):
        return bool(channel.is_nsfw())
    if isinstance(channel, discord.Thread):
        parent = getattr(channel, "parent", None)
        return bool(parent and parent.is_nsfw())
    return False

async def _get_json(session, url, *, params=None):
    async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10), allow_redirects=False) as response:
        if response.status != 200:
            raise RuntimeError(f"image API HTTP {response.status}")
        data = await response.json(content_type=None)
        if not isinstance(data, (dict, list)):
            raise ValueError("image API returned invalid JSON")
        return data

def _image_from_payload(data, path="url"):
    value = data
    if isinstance(value, list):
        value = value[0] if value else None
    for part in path.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, dict):
        value = value.get("url")
    if not isinstance(value, str) or len(value) > 2048:
        return None
    parsed = urlsplit(value)
    return value if parsed.scheme == "https" and parsed.hostname else None

async def _fetch_owo_image(tag, session, *, nsfw=False, prefer_static=False):
    if nsfw:
        if random.choice((True, False)):
            endpoint = random.choice(("waifu", "neko", "trap", "blowjob"))
            return _image_from_payload(await _get_json(session, f"https://api.waifu.pics/nsfw/{endpoint}"))
        data = await _get_json(session, "https://api.waifu.im/search", params={"is_nsfw": "true"})
        return _image_from_payload(data, "images")
    if tag == "animal_cat":
        return _image_from_payload(await _get_json(session, "https://api.thecatapi.com/v1/images/search"))
    if tag == "animal_dog":
        return _image_from_payload(await _get_json(session, "https://dog.ceo/api/breeds/image/random"), "message")
    if tag == "capybara":
        data = await _get_json(session, "https://api.capy.lol/v1/capybara", params={"json": "true"})
        return _image_from_payload(data, "data.url") or _image_from_payload(data)
    if tag == "discord_memes":
        return _image_from_payload(await _get_json(session, "https://meme-api.com/gimme/discordapp"))
    if tag == "otter":
        data = await _get_json(session, "https://some-random-api.com/animal/raccoon")
        return _image_from_payload(data, "image") or _image_from_payload(data)
    if tag in WAIFU_IM_TAGS and (prefer_static or tag == "waifu" or random.choice((True, False))):
        data = await _get_json(session, "https://api.waifu.im/search", params={"included_tags": tag, "is_nsfw": "false"})
        return _image_from_payload(data, "images")
    if tag in OWO_PICS_TAGS and (prefer_static or tag not in NEKOS_BEST_TAGS or random.choice((True, False))):
        return _image_from_payload(await _get_json(session, f"https://api.waifu.pics/sfw/{tag}"))
    if tag in NEKOS_BEST_TAGS:
        endpoint = NEKOS_BEST_ENDPOINTS.get(tag, tag)
        return _image_from_payload(await _get_json(session, f"https://nekos.best/api/v2/{endpoint}"), "results")
    choices = CUSTOM_GIFS.get(tag, [])
    return random.choice(choices) if choices else None

def _owo_embed(tag, image_url, message, rest=""):
    author = _author_name(message)
    target = _target_from_rest(rest, message)
    label = tag.replace("_", " ")
    caption = f"**{author}** shares a **{label}** moment with **{target}**!" if target else f"**{author}** enjoys **{label}**!"
    embed = discord.Embed(description=caption[:4000], color=EMBER_COLOR)
    embed.set_image(url=image_url)
    return embed

async def _handle_owo_image(message, tag, rest, session, *, nsfw=False, prefer_static=False):
    if nsfw and not _nsfw_channel_allowed(message.channel):
        await _reply(message, NSFW_CHANNEL_MESSAGE)
        return
    session_ready = session is not None and not getattr(session, "closed", True)
    if not session_ready and (nsfw or not CUSTOM_GIFS.get(tag)):
        await _reply(message, "The image service is temporarily unavailable. Please try again.")
        return
    try:
        try:
            url = await _fetch_owo_image(tag, session, nsfw=nsfw, prefer_static=prefer_static) if session_ready else None
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, RuntimeError) as api_exc:
            fallback_urls = CUSTOM_GIFS.get(tag, []) if not nsfw else []
            if not fallback_urls:
                raise api_exc
            log.info("ash image API fallback to custom GIF tag=%s", tag)
            url = random.choice(fallback_urls)
        if not url and not nsfw:
            fallback_urls = CUSTOM_GIFS.get(tag, [])
            url = random.choice(fallback_urls) if fallback_urls else None
        if not url:
            await _reply(message, f"No image is configured for {tag} yet. Please try another type.")
            return
        await message.channel.send(embed=_owo_embed(tag, url, message, rest), allowed_mentions=discord.AllowedMentions.none(), reference=message, mention_author=False)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, RuntimeError) as exc:
        log.warning("ash image API failed tag=%s error=%s", tag, type(exc).__name__)
        await _reply(message, "The image service is unavailable right now. Please try again.")

async def handle_ash_message(
    message: discord.Message,
    client: Client,
    session: aiohttp.ClientSession | None = None,
    bot=None,
) -> None:
    """Handle one `ash <action>` message using the shared bot HTTP session."""
    if getattr(getattr(message, "author", None), "bot", False):
        return
    content = (getattr(message, "content", None) or "").strip()
    match = ASH_TRIGGER_RE.match(content)
    if match is None:
        if content.lower() == "ash":
            await _reply(
                message,
                "Try `ash dance`, `ash hug`, `ash pat`, `ash wave`, "
                "`ash wink`, or `ash help` for every action.",
            )
        return

    action = match.group("action").lower()
    rest = (match.group("rest") or "").strip()
    if action in {"gif", "pic"}:
        parts = rest.split(maxsplit=1)
        if not parts or parts[0].lower() not in OWO_ACTIONS:
            await _reply(message, AVAILABLE_IMAGE_TYPES)
            return
        tag, target_rest = parts[0].lower(), parts[1] if len(parts) > 1 else ""
        if action == "pic" and tag not in OWO_STATIC_CATEGORIES:
            await _reply(message, f"`{tag}` does not work on pic. Use ash gif {tag} instead.")
            return
        await _handle_owo_image(message, tag, target_rest, session, nsfw=(tag == "nsfw"), prefer_static=(action == "pic"))
        return
    if action == "reloadgifs":
        try:
            is_owner = await bot.is_owner(message.author) if bot is not None else False
        except Exception:
            is_owner = False
        if not is_owner:
            await _reply(message, "Only the bot owner can reload custom GIFs.")
            return
        loaded = load_custom_gifs()
        await _reply(message, f"Reloaded custom GIF configuration ({sum(map(len, loaded.values()))} URLs across {len(loaded)} tags).")
        return
    if action == "nsfw":
        await _handle_owo_image(message, "nsfw", rest, session, nsfw=True)
        return
    if action == "help":
        log.info("ash help requested user_id=%s channel_id=%s", getattr(message.author, "id", None), getattr(message.channel, "id", None))
        try:
            await message.channel.send(
                view=AshHelpView(message.author.id),
                reference=message,
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            log.info("ash help Components V2 card sent")
        except Exception as exc:  # noqa: BLE001 - always provide a usable help response
            log.exception("ash help card failed; using text fallback error=%s", type(exc).__name__)
            fallback = (
                "**AshenAI - Ash Actions**\n"
                f"**{len(ASH_ACTIONS)} actions** across {len(ASH_HELP_CATEGORIES)} categories.\n"
                + "\n".join(
                    f"**{name}** ({len(actions)}): " + ", ".join(actions)
                    for name, _asset, actions in ASH_HELP_CATEGORIES
                )
                + "\n\nExamples: ash headpat @friend | ash ship @friend | ash hug @friend / hi"
            )
            try:
                await _reply(message, fallback[:1900])
            except Exception:
                log.exception("ash help text fallback also failed")
        return
    if action in AVATAR_ACTIONS:
        await handle_avatar_action(message, action, rest, bot)
        return
    if action in OWO_ACTIONS and action not in ASH_REACTION_ACTIONS and action not in AVATAR_ACTIONS:
        await _handle_owo_image(message, action, rest, session)
        return
    if action not in ASH_ACTIONS:
        log.info("ash GIF unknown action action=%s", action)
        await _reply(
            message,
            f"Unknown `ash` action `{action}`. "
            "Try `ash dance`, `ash hug`, `ash pat`, `ash wave`, "
            "`ash wink`, or `ash help`.",
        )
        return

    category = resolve_action(action)
    log.info("ash GIF trigger accepted action=%s", action)
    try:
        # Prefer configured action-specific/shared GIFs; keep nekos.best as fallback.
        gif_bytes = await load_configured_action_gif(action, session)
        if gif_bytes:
            result = None
            embed = build_gif_embed(action, rest, result, message=message, image_url="attachment://ashenai-reaction.gif")
        else:
            result = await client.get_image(category)
            if isinstance(result, list):
                if not result:
                    raise NotFound()
                result = result[0]
            if not getattr(result, "url", None):
                await _reply(message, "The GIF service returned no GIF. Try again.")
                return
            log.info("ash GIF retrieved action=%s", action)
            gif_bytes = await download_reaction_gif(session, result.url) if session is not None else None
            attachment_url = "attachment://ashenai-reaction.gif" if gif_bytes else None
            embed = build_gif_embed(action, rest, result, message=message, image_url=attachment_url)
    except NotFound:
        await _reply(message, "I couldn't find a GIF for that action. Try again.")
        return
    except APIError:
        await _reply(message, "The GIF service returned an API error. Try again.")
        return
    except ClientError:
        await _reply(message, "The GIF service connection failed. Try again.")
        return
    except Exception as exc:  # noqa: BLE001 - a GIF trigger must never crash on_message
        log.warning("ash GIF failed action=%s error=%s", action, type(exc).__name__)
        await _reply(message, "The GIF service had a problem. Try again.")
        return

    try:
        caption = embed.author.name or f"{_author_name(message)} reacts!!"
        media_url = "attachment://ashenai-reaction.gif" if gif_bytes else (getattr(result, "url", None) or "")
        card = EffectCard(caption, media_url)
        if not media_url:
            await _reply(message, "The GIF service returned no GIF. Try again.")
            return
        send_kwargs = {
            "view": card,
            "allowed_mentions": discord.AllowedMentions(replied_user=False),
            "reference": message,
            "mention_author": False,
        }
        if gif_bytes:
            send_kwargs["file"] = discord.File(
                io.BytesIO(gif_bytes), filename="ashenai-reaction.gif"
            )
        try:
            await message.channel.send(**send_kwargs)
            log.info("ash GIF delivered as Components V2 card action=%s", action)
        except Exception as exc:  # noqa: BLE001 - fall back if Components V2 is unavailable
            log.warning(
                "ash GIF Components V2 delivery failed action=%s error=%s status=%s; trying embed fallback",
                action,
                type(exc).__name__,
                getattr(exc, "status", None),
            )
            fallback_kwargs = {
                "embed": embed,
                "allowed_mentions": discord.AllowedMentions.none(),
                "reference": message,
                "mention_author": False,
            }
            if gif_bytes:
                fallback_kwargs["file"] = discord.File(
                    io.BytesIO(gif_bytes), filename="ashenai-reaction.gif"
                )
            try:
                await message.channel.send(**fallback_kwargs)
                log.info("ash GIF delivered with embed fallback action=%s", action)
            except Exception as fallback_exc:  # noqa: BLE001 - provide a safe final reply
                log.warning(
                    "ash GIF embed fallback failed action=%s error=%s status=%s",
                    action,
                    type(fallback_exc).__name__,
                    getattr(fallback_exc, "status", None),
                )
                await _reply(message, "I found the GIF, but Discord couldn't display it. Please try again.")
    except Exception as exc:  # noqa: BLE001 - GIF output must not crash on_message
        log.warning(
            "ash GIF delivery failed action=%s error=%s status=%s",
            action,
            type(exc).__name__,
            getattr(exc, "status", None),
        )


class NekosCog(commands.Cog):
    """Reaction-GIF and avatar-effect trigger cog."""

    def __init__(self, bot, client: Client):
        self.bot = bot
        self.client = client

    async def cog_unload(self):
        # Close only the private fallback session; the bot's shared session is owned by main.py.
        session = getattr(self.bot, "_owo_effect_session", None)
        if session is not None and not session.closed:
            await session.close()
        if hasattr(self.bot, "_owo_effect_session"):
            self.bot._owo_effect_session = None

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if getattr(getattr(message, "author", None), "bot", False):
            return
        try:
            await handle_ash_message(
                message, self.client, getattr(self.bot, "http_session", None), self.bot
            )
        except Exception as exc:  # noqa: BLE001 - a GIF trigger must never break other listeners
            log.warning("ash GIF handler failed error=%s", type(exc).__name__)


async def setup(bot):
    load_custom_gifs()
    client = getattr(bot, "nekos_client", None) or Client()
    await bot.add_cog(NekosCog(bot, client))
