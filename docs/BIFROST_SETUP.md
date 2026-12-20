# Bifrost setup for AshenAI

AshenAI can optionally route Chat requests through an owner-configured Bifrost
gateway while each user supplies their own Bifrost virtual key.

## Operator configuration

Set the following environment variable on the AshenAI runtime:

```env
BIFROST_URL=https://your-bifrost-host.example
BIFROST_ALLOW_INSECURE_HTTP=0
```

Use the gateway origin or deployment base path, not `/openai` or `/openai/v1`.
AshenAI appends `/openai/v1/chat/completions`, `/openai/v1/models`, and
`/openai/v1/images/generations`.

HTTPS is required by default. HTTP is accepted only for loopback development
hosts, unless the operator explicitly sets `BIFROST_ALLOW_INSECURE_HTTP=1`
for a trusted private network deployment. Do not expose an insecure HTTP
gateway to the public internet.

If `BIFROST_URL` is empty or invalid, Bifrost is not advertised as a
connectable provider.

## User connection

1. Create a Bifrost virtual key in the user's Bifrost environment.
2. Enable AshenAI Paid mode before selecting Bifrost. AshenAI cannot infer
   whether a Bifrost virtual key's upstream providers or budgets are free.
3. Open the AshenAI dashboard provider setup or Discord `/setup`.
4. For Chat in the dashboard, choose Bifrost, paste the user's own
   `sk-bf-*` virtual key, discover models, choose the intended model, and run
   the connection test. In Discord `/setup`, enter the exact Chat model ID
   manually. For Imagine, enter the exact image model ID and run the real
   generation test.
5. Save the connection. The key is encrypted and stored under that AshenAI
   user's provider credentials; it is not shared with other users.

AshenAI rejects keys that do not start with `sk-bf-`. A Bifrost virtual key
is an inference credential, not a Bifrost management/admin credential.

## Security and boundaries

- AshenAI does not accept an arbitrary Bifrost URL from a dashboard user.
  The endpoint is owner-controlled through `BIFROST_URL`.
- Never put a Bifrost management token or provider master key in
  `BIFROST_URL`, `.env`, or a user's credential field.
- Model discovery is performed against the configured endpoint using only
  the signed-in user's supplied virtual key. Billing and quota are not
  independently verified by model discovery.
- Bifrost Chat and Imagine image generation are integrated. For Imagine, enter
  the exact model ID exposed by your Bifrost gateway; the setup test performs
  one real generation and requires a base64 image response. AshenAI deliberately
  refuses provider-returned image URLs rather than fetching an untrusted URL.
- Bifrost image editing, TTS, and STT are not connected. Great Sage remains the
  fixed Deepgram Flux Cliff voice; no Bifrost voice silently replaces it.
- Great Sage remains the fixed Deepgram Flux Cliff voice. No Bifrost voice
  silently replaces it.
- Bifrost is not added to AshenAI's verified Free allowlist. The user must
  explicitly enable Paid mode before saving or using a Bifrost model.

## Official documentation

- [Bifrost OpenAI-compatible API](https://docs.getbifrost.ai/providers/supported-providers/openai)
- [Bifrost Create Image API](https://docs.getbifrost.ai/api-reference/openai-integration/create-image)
- [Bifrost virtual keys](https://docs.getbifrost.ai/features/governance/virtual-keys)
- [Bifrost multimodal support](https://docs.getbifrost.ai/quickstart/gateway/multimodal)
