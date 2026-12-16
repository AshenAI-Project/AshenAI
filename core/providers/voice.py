"""TTS provider adapters for the single Great Sage voice experience."""
from core import media

async def synthesize(session, provider: str, model: str, text: str, credential: str) -> bytes:
    if provider == "cloudflare":
        account_id, token = credential.split("|", 1) if "|" in credential else ("", "")
        return await media.synthesize_cloudflare_aura(session, text, account_id, token, model=model)
    if provider == "google":
        return await media.synthesize_gemini_tts(session, text, credential, model=model)
    if provider == "deepgram":
        return await media.synthesize_speech(session, text, credential, model=model)
    raise media.MediaError("That voice provider is not supported by this AshenAI build.")

async def test_connection(session, provider: str, model: str, credential: str) -> None:
    await synthesize(session, provider, model, "Hello. I am AshenAI, your Great Sage.", credential)
