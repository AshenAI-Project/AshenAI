"""Memory-bounded OwO-style avatar and meme effects for the ash message router.

Uses the bot's shared aiohttp session; all image bytes stay in RAM and are
bounded before being attached to Discord.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import io
import logging
import re
from urllib.parse import quote, urlencode, urlsplit

import aiohttp
import discord

from core import icons

log = logging.getLogger("ashen.owo")
MAX_EFFECT_BYTES = 8 * 1024 * 1024
EFFECT_TIMEOUT = aiohttp.ClientTimeout(total=10)
_ALLOWED_HOSTS = {"api.popcat.xyz", "api.some-random-api.com"}
_COOLDOWNS: dict[int, float] = {}
_COOLDOWN_SECONDS = 3.0

# Canonical command -> endpoint, avatar query parameter, filename suffix, caption.
EFFECTS = {
    "headpat": ("https://api.popcat.xyz/pet", "image", "pat.gif", "{author} pats {target}!"),
    "triggered": ("https://api.some-random-api.com/canvas/overlay/triggered", "avatar", "triggered.gif", "{target} is triggered!"),
    "wanted": ("https://api.popcat.xyz/wanted", "image", "wanted.png", "{target} is wanted!"),
    "jail": ("https://api.popcat.xyz/jail", "image", "jail.png", "{target} is behind bars!"),
    "wasted": ("https://api.some-random-api.com/canvas/overlay/wasted", "avatar", "wasted.png", "{target} got wasted!"),
    "drip": ("https://api.popcat.xyz/drip", "image", "drip.png", "{target} got the drip!"),
    "clown": ("https://api.popcat.xyz/clown", "image", "clown.png", "{target}"),
    "simpcard": ("https://api.some-random-api.com/canvas/misc/simpcard", "avatar", "simp.png", "{target}'s Simp License"),
    "horny": ("https://api.some-random-api.com/canvas/misc/horny", "avatar", "horny.png", "{target}'s License"),
    "lgbt": ("https://api.some-random-api.com/canvas/overlay/lgbt", "avatar", "lgbt.png", "{target}"),
    "comrade": ("https://api.some-random-api.com/canvas/overlay/comrade", "avatar", "comrade.png", "Comrade {target}"),
    "passed": ("https://api.some-random-api.com/canvas/overlay/passed", "avatar", "passed.png", "Mission Passed - {target}"),
    "trash": ("https://api.popcat.xyz/trash", "image", "trash.png", "{target} got trashed!"),
    "heart": ("https://api.some-random-api.com/canvas/overlay/heart", "avatar", "heart.png", "Sending love to {target}!"),
    "sepia": ("https://api.some-random-api.com/canvas/filter/sepia", "avatar", "sepia.png", "{target} in sepia!"),
    "circle": ("https://api.some-random-api.com/canvas/overlay/circle", "avatar", "circle.png", "{target} in a circle!"),
    "biden": ("https://api.some-random-api.com/canvas/misc/biden", "avatar", "biden.png", "{target} got Bidened!"),
    "facts": ("https://api.some-random-api.com/canvas/misc/facts", "avatar", "facts.png", "Facts about {target}!"),
    "alert": ("https://api.some-random-api.com/canvas/overlay/alert", "avatar", "alert.png", "Alert: {target}!"),
    "oogway": ("https://api.some-random-api.com/canvas/misc/oogway", "avatar", "oogway.png", "A wise quote for {target}."),
    "gun": ("https://api.popcat.xyz/gun", "image", "gun.png", "{target}"),
    "uncover": ("https://api.popcat.xyz/uncover", "image", "uncover.png", "{target}"),
    "blur": ("https://api.some-random-api.com/canvas/filter/blur", "avatar", "blur.png", "{target}"),
    "invert": ("https://api.some-random-api.com/canvas/filter/invert", "avatar", "invert.png", "{target}"),
    "greyscale": ("https://api.some-random-api.com/canvas/filter/greyscale", "avatar", "gray.png", "{target}"),
    "pixelate": ("https://api.some-random-api.com/canvas/filter/pixelate", "avatar", "pixel.png", "{target}"),
}
ALIASES = {"pet": "headpat", "petpet": "headpat", "gray": "greyscale", "simp": "simpcard", "pass": "passed"}
TEXT_ACTIONS = {"tweet", "quote"}
SHIP_ACTION = "ship"
AVATAR_ACTIONS = frozenset(EFFECTS) | frozenset(ALIASES) | TEXT_ACTIONS | {SHIP_ACTION}
AVATAR_CATEGORY_OVERLAYS = (
    "trash", "heart", "sepia", "circle", "biden", "facts", "alert", "oogway", "simp", "pass",
    "headpat", "triggered", "wanted", "jail", "wasted", "drip", "clown",
    "simpcard", "horny", "lgbt", "comrade", "passed", "gun", "uncover",
)
AVATAR_CATEGORY_MEMES = (
    "blur", "invert", "greyscale", "pixelate", "ship", "tweet", "quote",
)

ASSET_BY_ACTION = {
    "headpat": "animated_heart_eyes", "triggered": "animated_rage", "wanted": "star_fill",
    "jail": "lock", "wasted": "x_circle", "drip": "spark", "clown": "animated_silly",
    "simpcard": "user", "horny": "warn", "lgbt": "heart", "comrade": "flag",
    "passed": "check_circle", "gun": "bolt", "uncover": "eye", "blur": "eye",
    "invert": "refresh", "greyscale": "eyeoff", "pixelate": "image", "ship": "heart",
    "tweet": "chat", "quote": "doc",
}


def _display_name(member) -> str:
    return str(getattr(member, "display_name", None) or getattr(member, "name", None) or "Someone")[:80]


def avatar_url(member) -> str:
    """Return a stable 256px PNG avatar URL, URL-encoded by the caller."""
    asset = member.display_avatar.with_format("png").with_size(256)
    return str(asset.url)


def _safe_filename(name: str, suffix: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")[:48] or "user"
    return f"{slug}_{suffix}"


def _effect_caption(action: str, author, target, *, text: str = "", score: int | None = None) -> str:
    author_name, target_name = _display_name(author), _display_name(target)
    if action == "headpat":
        body = f"{author_name} pats {target_name}!"
    elif action == "ship":
        body = f"{_display_name(author)} x {target_name} - {score}% match!"
    elif action == "tweet":
        body = target_name
    elif action == "quote":
        body = "Master Oogway"
    else:
        body = EFFECTS[action][3].format(author=author_name, target=target_name)
    asset = ASSET_BY_ACTION.get(action)
    prefix = icons.custom(asset, "") if asset else ""
    return f"{prefix} {body}".strip()


class EffectCard(discord.ui.LayoutView):
    """Small Components V2 image card shared by meme and reaction effects."""

    def __init__(self, caption: str, media: str, *, timeout: float = 300):
        super().__init__(timeout=timeout)
        self.add_item(
            discord.ui.Container(
                discord.ui.TextDisplay(caption[:1800]),
                discord.ui.MediaGallery(
                    discord.MediaGalleryItem(media=media)
                ),
            )
        )


def _cooldown_remaining(user_id: int, now: float | None = None) -> float:
    now = asyncio.get_running_loop().time() if now is None else now
    previous = _COOLDOWNS.get(int(user_id), 0.0)
    remaining = _COOLDOWN_SECONDS - (now - previous)
    if remaining > 0:
        return remaining
    _COOLDOWNS[int(user_id)] = now
    # Keep the dictionary bounded in long-running public bots.
    if len(_COOLDOWNS) > 10_000:
        cutoff = now - 60
        for uid, stamp in tuple(_COOLDOWNS.items()):
            if stamp < cutoff:
                _COOLDOWNS.pop(uid, None)
    return 0.0


async def _fetch_image(session: aiohttp.ClientSession, url: str) -> bytes:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in _ALLOWED_HOSTS:
        raise ValueError("Untrusted image service URL")
    async with session.get(url, timeout=EFFECT_TIMEOUT, allow_redirects=False) as response:
        if response.status != 200:
            raise RuntimeError(f"Image service returned HTTP {response.status}")
        host = urlsplit(str(response.url)).hostname
        if host not in _ALLOWED_HOSTS:
            raise ValueError("Image service redirected to an untrusted host")
        mime = (response.headers.get("Content-Type") or "").split(";", 1)[0].lower()
        if not mime.startswith("image/"):
            raise ValueError("Image service returned a non-image response")
        if response.content_length and response.content_length > MAX_EFFECT_BYTES:
            raise ValueError("Image is too large")
        chunks, size = [], 0
        async for chunk in response.content.iter_chunked(64 * 1024):
            size += len(chunk)
            if size > MAX_EFFECT_BYTES:
                raise ValueError("Image is too large")
            chunks.append(chunk)
        data = b"".join(chunks)
    if not data.startswith((b"GIF87a", b"GIF89a", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"RIFF")):
        raise ValueError("Image service returned an invalid image")
    return data


def _leading_target_and_text(rest: str, message):
    rest = (rest or "").strip()
    author = message.author
    if not rest:
        return author, ""
    match = re.match(r"^(?:<@!?(\d+)>|@([\w.-]+))(?:\s+|$)", rest)
    if not match:
        return author, rest
    target = None
    mention_id, handle = match.group(1), match.group(2)
    for member in getattr(message, "mentions", ()) or ():
        if (mention_id and str(getattr(member, "id", "")) == mention_id) or (
            handle and handle.lower() in {
                str(getattr(member, "name", "")).lower(),
                str(getattr(member, "display_name", "")).lower(),
            }
        ):
            target = member
            break
    if target is None:
        return author, rest
    return target, rest[match.end():].strip()


def _ship_score(user_a: int, user_b: int, today: dt.date | None = None) -> int:
    day = (today or dt.date.today()).isoformat()
    low, high = sorted((int(user_a), int(user_b)))
    digest = hashlib.sha256(f"{low}:{high}:{day}".encode()).digest()
    return int.from_bytes(digest[:4], "big") % 101


async def handle_avatar_action(message, action: str, rest: str, bot) -> bool:
    """Handle one avatar/meme action. Returns False only for unrelated actions."""
    canonical = ALIASES.get(action, action)
    if canonical not in AVATAR_ACTIONS:
        return False
    uid = int(message.author.id)
    remaining = _cooldown_remaining(uid)
    if remaining:
        try:
            await message.channel.send(
                f"Please wait {remaining:.1f}s before using another avatar or meme effect.",
                delete_after=3,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException:
            pass
        return True

    session = getattr(bot, "http_session", None) if bot is not None else None
    if session is None or session.closed:
        session = getattr(bot, "_owo_effect_session", None) if bot is not None else None
        if session is None or session.closed:
            if bot is None:
                await message.channel.send(
                    "The image service is temporarily unavailable. Please try again.",
                    delete_after=5,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                return True
            session = aiohttp.ClientSession(timeout=EFFECT_TIMEOUT)
            bot._owo_effect_session = session

    try:
        target, remaining_text = _leading_target_and_text(rest, message)
        if canonical == "ship":
            mentions = list(getattr(message, "mentions", ()) or ())
            if len(mentions) >= 2:
                user1, user2 = mentions[0], mentions[1]
            elif len(mentions) == 1:
                user1, user2 = message.author, mentions[0]
            else:
                user1, user2 = message.author, message.author
            score = _ship_score(user1.id, user2.id)
            params = {
                "user1": quote(avatar_url(user1), safe=""),
                "user2": quote(avatar_url(user2), safe=""),
            }
            url = "https://api.popcat.xyz/ship?user1=" + params["user1"] + "&user2=" + params["user2"]
            filename = "ship.png"
            caption = _effect_caption("ship", user1, user2, score=score)
        elif canonical in {"tweet", "quote"}:
            target, text_value = _leading_target_and_text(rest, message)
            if not text_value:
                await message.channel.send(
                    f"Usage: ash {canonical} [@user] <text>",
                    delete_after=6,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                return True
            if canonical == "tweet":
                params = {
                    "avatar": avatar_url(target),
                    "displayname": _display_name(target),
                    "username": str(getattr(target, "name", _display_name(target))),
                    "comment": text_value,
                }
                url = "https://api.some-random-api.com/canvas/misc/tweet?" + urlencode(params)
                filename = _safe_filename(_display_name(target), "tweet.png")
            else:
                url = "https://api.some-random-api.com/canvas/misc/oogway?" + urlencode({"quote": text_value})
                filename = "quote.png"
            caption = _effect_caption(canonical, message.author, target)
        else:
            endpoint, param, suffix, _ = EFFECTS[canonical]
            params = {param: quote(avatar_url(target), safe="")}
            url = endpoint + "?" + param + "=" + params[param]
            filename = _safe_filename(_display_name(target), suffix)
            caption = _effect_caption(canonical, message.author, target)

        data = await _fetch_image(session, url)
        view = EffectCard(caption, f"attachment://{filename}")
        try:
            await message.channel.send(
                view=view,
                file=discord.File(io.BytesIO(data), filename=filename),
                allowed_mentions=discord.AllowedMentions.none(),
                reference=message,
                mention_author=False,
            )
        except Exception as delivery_error:  # noqa: BLE001 - keep a standard embed fallback
            log.warning(
                "ash avatar Components V2 delivery failed action=%s error=%s; trying embed fallback",
                canonical,
                type(delivery_error).__name__,
            )
            embed = discord.Embed(description=caption[:2000])
            embed.set_image(url=f"attachment://{filename}")
            await message.channel.send(
                embed=embed,
                file=discord.File(io.BytesIO(data), filename=filename),
                allowed_mentions=discord.AllowedMentions.none(),
                reference=message,
                mention_author=False,
            )
    except (aiohttp.ClientError, asyncio.TimeoutError, RuntimeError, ValueError, discord.HTTPException) as exc:
        log.warning("ash avatar effect failed action=%s error=%s", canonical, type(exc).__name__)
        try:
            await message.channel.send(
                "That effect could not be generated right now. Please try again shortly.",
                delete_after=5,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException:
            pass
    except Exception as exc:
        log.warning("ash avatar effect failed action=%s error=%s", canonical, type(exc).__name__)
        try:
            await message.channel.send(
                "That effect could not be generated right now. Please try again shortly.",
                delete_after=5,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException:
            pass
    return True
