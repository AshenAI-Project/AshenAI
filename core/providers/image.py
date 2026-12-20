"""Image provider adapters. Provider-specific HTTP details stay in core.media."""
from core import media

async def generate(session, provider: str, model: str, prompt: str, credential: str) -> bytes:
    if provider == "bifrost":
        return await media.generate_bifrost_image(session, prompt, credential, model=model)
    if provider == "fal":
        return await media.generate_fal_image(session, prompt, credential, model=model)
    if provider == "cloudflare":
        account_id, token = credential.split("|", 1) if "|" in credential else ("", "")
        return await media.generate_image(session, prompt, account_id, token, model=model)
    if provider == "zhipu":
        return await media.generate_zhipu_image(session, prompt, credential, model=model)
    if provider == "aihorde":
        return await media.generate_ai_horde_image(session, prompt, credential or "0000000000", model=model)
    raise media.MediaError("That image provider is not supported by this AshenAI build.")

async def test_connection(session, provider: str, model: str, credential: str) -> None:
    await generate(session, provider, model, "A small orange flame on a dark background", credential)
