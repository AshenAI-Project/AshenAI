"""Single-engine adapter for AshenAI's fixed Great Sage voice."""
from core import media


async def synthesize(session, provider: str, model: str, text: str, credential: str, speed: float = 1.0) -> bytes:
    if provider != "deepgram":
        raise media.MediaError("AshenAI uses one fixed Deepgram Great Sage voice. Reconnect it in /setup.")
    return await media.synthesize_speech(session, text, credential, model=model, speed=speed)


async def test_connection(session, provider: str, model: str, credential: str) -> None:
    await synthesize(session, provider, model, "Hello. I am AshenAI, your Great Sage.", credential)
