"""Chat provider adapter: provider tests use the shared universal request contract."""
from core import gateway
from core.providers.universal import ChatRequest, invoke_chat


async def test_connection(session, provider: str, model: str, api_key: str, billing_mode: str = "free", free_tier_attested: bool = False):
    result = await invoke_chat(
        session, provider,
        ChatRequest(
            model=model,
            credential=api_key,
            messages=({"role": "user", "content": "Reply with the single word OK."},),
            billing_mode=billing_mode,
            free_tier_attested=free_tier_attested,
        ),
    )
    if not result.text.strip():
        raise gateway.GatewayError("The provider returned an empty test response.")
    return result.usage
