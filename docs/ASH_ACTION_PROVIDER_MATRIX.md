# AshenAI Ash Actions — Provider and Action Matrix

**Scope:** default branch `main`, source audit of `bot/nekos.py` and `bot/owo_effects.py`.
**Purpose:** record what the implementation actually accepts and calls. This is not a claim that every third-party endpoint is currently healthy or supports every requested tag.

## 1. Runtime routing

| Entry point | Runtime handler | Provider behavior |
|---|---|---|
| `ash <reaction>` | `handle_ash_message` | First checks local/remote configured GIFs; then calls `_fetch_owo_image`; if no URL is returned, falls back to the installed `nekosbest.Client`. |
| `ash gif <type>` | `_handle_owo_image` | Calls `_fetch_owo_image` for the requested type; then configured custom GIF fallback. |
| `ash pic <type>` | `_handle_owo_image(prefer_static=True)` | Same router with static-image preference; restricted to `OWO_STATIC_CATEGORIES`. |
| `ash nsfw` / `ash gif nsfw` / `ash pic nsfw` | `_handle_owo_image(nsfw=True)` | Age-restricted channel check, then only the waifu.pics NSFW waifu endpoint. No multi-provider NSFW fallback. |
| Avatar/effect action | `handle_avatar_action` | Uses the endpoint assigned to the action in `bot/owo_effects.py`. |
| `ash random`, `combo`, `rate`, `vs` | `handle_ash_message` | Random/combo select reaction actions; rate/vs are locally generated text cards. |

## 2. Providers wired into the code

### Anime/reaction image router

The live router uses four anime providers with separate tag allowlists: nekos.best, waifu.pics, PurrBot, and OtakuGIFs. PurrBot's exact SFW routes were checked against its live `/v2` path catalogue; OtakuGIFs' accepted reaction list and GIF format parameter were checked against its API documentation.

| Provider | Request shape in source | Payload field | Notes |
|---|---|---|---|
| nekos.best | `GET https://nekos.best/api/v2/{tag}` | `results[0].url` | Attempted only for `NEKOS_BEST_TAGS` and the explicitly listed character/static tags. Aliases are normalized through `NEKOS_BEST_ENDPOINTS`. |
| waifu.pics | `GET https://api.waifu.pics/sfw/{tag}` | `url` | Current code attempts the tag without a provider-specific allowlist. Unsupported tags simply fall through on errors or invalid payloads. |
| PurrBot | `GET https://api.purrbot.site/v2/img/sfw/{tag}/gif` or `/img` (documented per-tag routes only) | `link` | Current code attempts the tag without a provider-specific allowlist. |
| OtakuGIFs | `GET https://api.otakugifs.xyz/gif?reaction={tag}` | `url` | Current code attempts the tag without a provider-specific allowlist. |
| Kawaii API | Disabled | — | Removed from runtime routing because a current trustworthy API contract could not be verified. |
| Custom GIF configuration | `custom_gifs.json` | URL list | Last fallback for configured tags. URLs are restricted to HTTPS and bounded in count/length when loaded. |
| nekos.best Python client | `Client.get_image(category)` | result.url | Final legacy fallback for the normal `ash <reaction>` path; not used by `ash gif` / `ash pic`. |

### Specialized image sources

| Input tag | Provider | Request |
|---|---|---|
| `animal_cat` | The Cat API | `GET https://api.thecatapi.com/v1/images/search` |
| `animal_dog` | Dog CEO | `GET https://dog.ceo/api/breeds/image/random` |
| `capybara` | Capybara API | `GET https://api.capy.lol/v1/capybara?json=true` |
| `discord_memes` | Meme API | `GET https://meme-api.com/gimme/discordapp` |
| `nsfw` | waifu.pics | `GET https://api.waifu.pics/nsfw/waifu` |

The specialized routes return directly when successful; they do not currently proceed through the generic anime-provider chain after failure.

### Avatar/effect endpoints

All requests below are fetched and validated by `bot/owo_effects.py`.

| Actions | Provider / endpoint |
|---|---|
| `headpat` (aliases `pet`, `petpet`) | Popcat `/pet?image=` |
| `wanted` | Popcat `/wanted?image=` |
| `jail` | Popcat `/jail?image=` |
| `drip` | Popcat `/drip?image=` |
| `clown` | Popcat `/clown?image=` |
| `trash` | Popcat `/trash?image=` |
| `gun` | Popcat `/gun?image=` |
| `uncover` | Popcat `/uncover?image=` |
| `ship` | Popcat `/ship?user1=&user2=` |
| `triggered` | Some Random API `/canvas/overlay/triggered?avatar=` |
| `wasted` | Some Random API `/canvas/overlay/wasted?avatar=` |
| `simpcard` (alias `simp`) | Some Random API `/canvas/misc/simpcard?avatar=` |
| `horny` | Some Random API `/canvas/misc/horny?avatar=` |
| `lgbt` | Some Random API `/canvas/overlay/lgbt?avatar=` |
| `comrade` | Some Random API `/canvas/overlay/comrade?avatar=` |
| `passed` (alias `pass`) | Some Random API `/canvas/overlay/passed?avatar=` |
| `heart` | Some Random API `/canvas/overlay/heart?avatar=` |
| `sepia` | Some Random API `/canvas/filter/sepia?avatar=` |
| `circle` | Some Random API `/canvas/overlay/circle?avatar=` |
| `biden` | Some Random API `/canvas/misc/biden?avatar=` |
| `facts` | Some Random API `/canvas/misc/facts?avatar=` |
| `alert` | Some Random API `/canvas/overlay/alert?avatar=` |
| `oogway` | Some Random API `/canvas/misc/oogway?avatar=` |
| `blur` | Some Random API `/canvas/filter/blur?avatar=` |
| `invert` | Some Random API `/canvas/filter/invert?avatar=` |
| `greyscale` (alias `gray`) | Some Random API `/canvas/filter/greyscale?avatar=` |
| `pixelate` | Some Random API `/canvas/filter/pixelate?avatar=` |
| `tweet` | Some Random API `/canvas/misc/tweet?avatar=&displayname=&username=&comment=` |
| `quote` | Some Random API `/canvas/misc/oogway?quote=` |

The configured host allowlist is currently `api.popcat.xyz` and `api.some-random-api.com`. The code enforces HTTPS, no redirects, image MIME, image signature, response-size limits, and request timeout.

## 3. Action catalogues and command families

### Native reaction actions

The base `GIF_CATEGORIES` are:
`angry`, `baka`, `bite`, `bleh`, `blowkiss`, `blush`, `bonk`, `bored`, `carry`, `clap`, `confused`, `cry`, `cuddle`, `dance`, `facepalm`, `feed`, `handhold`, `handshake`, `happy`, `highfive`, `hug`, `kabedon`, `kick`, `kiss`, `lappillow`, `laugh`, `lurk`, `nod`, `nom`, `nope`, `nya`, `pat`, `peck`, `poke`, `pout`, `punch`, `run`, `salute`, `shake`, `shocked`, `shoot`, `shrug`, `sip`, `slap`, `sleep`, `smile`, `smug`, `spin`, `stare`, `tableflip`, `teehee`, `think`, `thumbsup`, `tickle`, `wag`, `wave`, `wink`, `yawn`, `yeet`.

Additional accepted aliases in `ACTION_ALIASES`:
`boop`, `bully`, `deredere`, `greet`, `grin`, `handholding`, `hold`, `insult`, `kill`, `lewd`, `lick`, `pats`, `scoff`, `sleepy`, `snuggle`, `thonking`, `thumbs`, `thinking`, `triggered`.

Additional reaction actions in `NEW_REACTION_ACTIONS`:
`airkiss`, `brofist`, `comfort`, `fluff`, `glomp`, `love`, `nuzzle`, `protect`, `purr`, `uwu`, `celebrate`, `cheers`, `no`, `ok`, `party`, `slowclap`, `sorry`, `yay`, `angrystare`, `cool`, `cringe`, `disappointed`, `drool`, `evillaugh`, `lonely`, `mad`, `nervous`, `nosebleed`, `nyah`, `peek`, `puke`, `sad`, `scared`, `scream`, `shame`, `shy`, `sigh`, `sweat`, `tired`, `woah`, `alarm`, `chase`, `coffee`, `destroy`, `dodge`, `facedesk`, `headbang`, `hide`, `money`, `pinch`, `roll`, `splash`, `stomp`, `wasted`.

### `ash gif` and `ash pic` types

The complete `OWO_CATEGORIES` source set is:
`animal_cat`, `animal_dog`, `awoo`, `baka`, `bang`, `banghead`, `bite`, `blush`, `capybara`, `clagwimoth`, `cry`, `cuddle`, `dab`, `dance`, `delet_this`, `deredere`, `discord_memes`, `facedesk`, `gaming`, `greet`, `handholding`, `highfive`, `hug`, `initial_d`, `insult`, `jojo`, `kemonomimi`, `kiss`, `lewd`, `lick`, `megumin`, `nani`, `neko`, `nom`, `otter`, `owo`, `pat`, `poi`, `poke`, `pout`, `punch`, `quokka`, `rem`, `roll`, `shrug`, `slap`, `sleepy`, `smile`, `smug`, `stare`, `sumfuk`, `teehee`, `thinking`, `thumbsup`, `tickle`, `trap`, `triggered`, `waifu`, `wag`, `waifu_insult`, `wasted`, `wombat`, `nsfw`, `eevee`, `holo`, `husbando`, `kitsune`, `okami`, `senko`, `shinobu`, `shiro`, `tail`, `airkiss`, `brofist`, `comfort`, `fluff`, `glomp`, `love`, `nuzzle`, `protect`, `purr`, `uwu`, `celebrate`, `cheers`, `no`, `ok`, `party`, `slowclap`, `sorry`, `yay`, `angrystare`, `cool`, `cringe`, `disappointed`, `drool`, `evillaugh`, `lonely`, `mad`, `nervous`, `nosebleed`, `nyah`, `peek`, `puke`, `sad`, `scared`, `scream`, `shame`, `shy`, `sigh`, `sweat`, `tired`, `woah`, `alarm`, `chase`, `coffee`, `destroy`, `dodge`, `headbang`, `hide`, `money`, `pinch`, `splash`, `stomp`.

`OWO_STATIC_CATEGORIES` (the types accepted by `ash pic`) are now limited to documented image routes: `animal_cat`, `animal_dog`, `capybara`, `discord_memes`, `neko`, `waifu`, `eevee`, `holo`, `kitsune`, `okami`, `senko`, and `shiro`. GIF-only or unverified tags are not advertised as static image actions.

### Avatar actions

Canonical actions in `EFFECTS`:
`headpat`, `triggered`, `wanted`, `jail`, `wasted`, `drip`, `clown`, `simpcard`, `horny`, `lgbt`, `comrade`, `passed`, `trash`, `heart`, `sepia`, `circle`, `biden`, `facts`, `alert`, `oogway`, `gun`, `uncover`, `blur`, `invert`, `greyscale`, `pixelate`.

Aliases: `pet`, `petpet`, `gray`, `simp`, `pass`.

Text/card actions: `tweet`, `quote`, `ship`.

### Utility/meta actions

`random`, `combo`, `rate`, `vs`, `help`, `gif`, `pic`, `nsfw`, `reloadgifs`.

## 4. nekos.best allowlist currently encoded in source

`NEKOS_BEST_TAGS`:
`baka`, `bite`, `blush`, `cry`, `cuddle`, `dance`, `facedesk`, `handholding`, `highfive`, `hug`, `kiss`, `lick`, `neko`, `nom`, `pat`, `poke`, `pout`, `punch`, `shrug`, `slap`, `sleepy`, `smile`, `smug`, `stare`, `thumbsup`, `tickle`, `wag`, `waifu`.

Endpoint aliases: `facedesk -> facepalm`, `handholding -> handhold`, `sleepy -> sleep`.

The router now keeps provider capability sets separate from `OWO_CATEGORIES`. PurrBot uses its documented `/v2/img/sfw/{tag}/gif` and `/img` paths; OtakuGIFs is restricted to its published reaction list; waifu.pics is restricted to a conservative explicit tag set; nekos.best uses its existing endpoint allowlist. Kawaii is no longer probed because a current, trustworthy API contract could not be verified. Provider-returned media URLs are checked against the provider's expected CDN host before use. The command-input catalogue remains broader than any individual provider's compatibility set.

## 5. Known engineering gaps to close before expanding provider coverage

1. Add per-provider tag allowlists backed by provider documentation or live capability endpoints; never infer support from AshenAI's accepted tags.
2. Add provider health/latency/error metrics and a bounded short-lived capability cache.
3. Static `ash pic` requests now use only known static-image routes and never fall back to a GIF-only provider or custom GIF.
4. Specialized animal/meme routes remain isolated to their matching source and configured custom media; they do not substitute unrelated anime reactions.
5. Keep NSFW isolated from SFW providers, enforce the age-restricted channel check before every network request, and define an intentional NSFW fallback policy.
6. Continue extending CDN validation as providers change their delivery hosts; the image router now validates HTTPS URLs and provider-specific CDN hosts for the anime providers.
7. Add/maintain mocked tests for provider request URLs, response schemas, timeout, malformed payload, unsupported tags, CDN validation, and fallback ordering.
8. Make `ash help` list actual accepted actions and explain the separate `ash gif` / `ash pic` catalogues, without inflating category counts with utility commands.

## 6. Verification notes

- This file records the current source behavior on `main`; it does not certify third-party uptime.
- Provider documentation and category lists change independently of AshenAI. Compatibility should be refreshed from official provider docs/endpoints and tested before enabling a tag.
- No paid keys are required by the currently wired image/GIF URLs. Public endpoints can still impose rate limits, availability constraints, or terms of use.
