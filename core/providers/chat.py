"""Chat provider adapter: keeps provider testing behind one stable interface."""
from core import gateway

async def test_connection(session, provider: str, model: str, api_key: str, billing_mode: str = "free"):
    text, usage = await gateway.complete(
        session, provider, model, api_key,
        [{"role": "user", "content": "Reply with the single word OK."}],
        billing_mode=billing_mode,
    )
    if not text.strip():
        raise gateway.GatewayError("The provider returned an empty test response.")
    return usage
