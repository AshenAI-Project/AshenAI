# Provider Intelligence and Automatic Updates

AshenAI maintains a discovery-only snapshot of provider and model information from multiple upstream community catalogs. Imported records are untrusted discovery data, not billing authority.

## Automatic refresh

GitHub Actions runs `.github/workflows/provider-intelligence.yml` every six hours at minute 23 (UTC) and supports manual dispatch. It retrieves:

- [open-free-llm-api status.json](https://github.com/open-free-llm-api/awesome-freellm-apis/blob/main/status.json): provider health observations, protocol claims, aggregate model counts and provider endpoints.
- [mnfst data.json](https://github.com/mnfst/awesome-free-llm-apis/blob/main/data.json): provider metadata and model IDs, context, modalities and rate-limit descriptions.
- [mnfst sources.json](https://github.com/mnfst/awesome-free-llm-apis/blob/main/sources.json): links to the evidence cited by that catalog.\n- [freellm-apis providers.json](https://github.com/khushaljethava/freellm-apis/blob/main/data/providers.json) and [models.json](https://github.com/khushaljethava/freellm-apis/blob/main/data/models.json): a third-party structured provider/model directory. Its source repository is MIT-licensed; AshenAI records attribution and preserves its free-tier/card/verification claims as untrusted metadata only.\n- [FreeLLMAPI](https://github.com/tashfeenahmed/freellmapi) and its [public model catalog](https://freellmapi.co/models.html): tracked as a research reference. Its README describes a signed catalog feed with free-build publication delays and a live-feed paid tier; AshenAI does not scrape or redistribute that feed, install its router, or treat its claims as billing evidence.

The updater writes `data/provider-intelligence.json`. The generated `sources` object identifies the MIT-licensed `freellm-apis` repository and the FreeLLMAPI reference policy. Duplicate provider/model records are merged by provider ID and model ID; the existing native adapter mapping is retained. It validates the upstream envelope, de-duplicates model IDs, preserves source links and refuses to replace the snapshot with an empty or malformed catalog. The generated file is committed to `main` only when it changes.

## Evidence-gated verification

`core/provider_verification.py` evaluates every discovered provider against the reviewed registry in `data/provider-verification.json`. The registry is intentionally empty until official provider billing documentation has been reviewed and recorded. Each provider is labeled with its adapter availability, billing verification state, evidence URLs and review date.

A billing classification is trusted only when a reviewer explicitly marks the entry reviewed and supplies HTTPS official documentation, a billing evidence URL and a review date. A `permanent_free` candidate additionally requires explicit confirmation that no payment method is required and paid overage is not possible. Conditional free tiers, renewable credits, trials and Paid plans are separate classifications.

This is an evidence/review gate, not an automatic live billing probe. Provider API calls that consume quota or require personal credentials are never made by the scheduled refresh. The verification engine does not read credentials. Even a verified permanent-Free candidate is **not** routable until separately and deliberately added to `core.models.FREE_MODELS` with regression tests.

The dashboard displays the integration and billing verification states. Native OpenAI-compatible adapters now include Chutes.ai, SiliconFlow, Z AI (Zhipu AI) and LLM7.io. These providers are connectable with each user's own key, but every model remains PAID or UNVERIFIED until its own billing classification is reviewed and any required consent is granted. Chutes requires prepaid credits, and LLM7 documents paid model tiers, so provider compatibility must never be presented as free inference. New providers without a native adapter remain discovery-only.

## What updates automatically

- Newly listed providers and model IDs become visible in the discovery snapshot.
- Provider metadata, reported model counts, protocol claims and source evidence are refreshed.
- Each refresh compares the new snapshot with the last committed snapshot and records added/removed providers, added/removed model IDs, and provider metadata changes in the snapshot's `changes` object.
- The dashboard displays the change counts alongside the sync timestamp, while retaining separate upstream publication dates so stale upstream data is visible.
- Model discovery IDs are merged into `core.models.catalog()` for providers that already have a native AshenAI adapter. This makes the refreshed IDs available to model pickers and autocomplete.
- The dashboard's **My AI Providers → Provider & model discovery** panel displays the latest snapshot, supports search and distinguishes existing native adapters from providers that are not integrated.

## What does not happen automatically

- An upstream free-tier claim does not make a model Free in AshenAI.
- Imported models are marked `billing_classification: unverified` and `routable: false`.
- The updater never modifies `core.models.FREE_MODELS`, provider credentials, per-model consent or routing priority.
- Verification annotations come only from the explicit reviewed registry; community claims cannot set a verified billing class.
- A newly discovered provider does not become connectable until a native adapter, credential handling, error handling, provider icon and regression tests are implemented.
- Health status in a community catalog is an observation from that source, not AshenAI's own availability guarantee.

FREE eligibility remains controlled by the explicit `FREE_MODELS` allow-list, reviewed billing classifications and `core.ai_policy.model_allowed_for_user`. The final billing authority is the provider's own current official documentation and account-specific billing terms. Where the provider's account tier cannot be inspected, the model must remain CONDITIONAL FREE or UNVERIFIED and must not be auto-authorized.

### Account-tier-dependent free plans require per-user attestation

The current AshenAI API key flow cannot inspect the user's provider billing tier. Therefore, models from these providers are labelled CONDITIONAL FREE rather than automatically FREE. During /setup, users must confirm that their provider account is still on the eligible Free plan, or explicitly authorize the exact model as PAID if their account may incur charges:

- **Groq:** its Free tier has capped limits; upgrading to Developer tier requires a valid payment method and changes the service to pay-as-you-go token billing. AshenAI offers its reviewed conditional-CONDITIONAL FREE models only after per-user account-tier confirmation during `/setup`; a user on a billable tier can instead authorize the exact model as paid. See [Groq Billing FAQs](https://console.groq.com/docs/billing-faqs) and [rate limits](https://console.groq.com/docs/rate-limits).
- **Gemini:** free-tier eligibility is evaluated per account/project; paid-tier use requires Cloud Billing and is billed. Google support confirms some projects are not eligible for Free tier and must upgrade to paid access. AshenAI cannot inspect this project-level state. See [Gemini API billing](https://ai.google.dev/gemini-api/docs/billing) and [Google's free-tier eligibility response](https://discuss.ai.google.dev/t/ai-studio-shows-free-tier-but-gemini-api-generation-returns-http-403/211152).
- **SambaNova:** its Free tier applies only when no payment method is linked; linking a payment method selects Developer tier. AshenAI offers its reviewed conditional-CONDITIONAL FREE models only after per-user account-tier confirmation during `/setup`; a user on a billable tier can instead authorize the exact model as paid. See [SambaNova rate-limit tiers](https://docs.sambanova.ai/docs/en/models/rate-limits).

OpenRouter's `openrouter/free` and explicit `:free` variants are account-independent free routes. Groq and SambaNova are conditional-Free routes: their models are explicitly allow-listed, but every user must first confirm the provider's Free account state in Discord setup. That confirmation is stored per user and checked on primary requests, fallback routes and Dashboard inference. Gemini remains excluded until project-level eligibility can be verified.

## Local validation

```bash
python scripts/refresh_provider_intelligence.py
python -m unittest discover -s tests -p 'test_provider_intelligence.py' -v
python -m unittest discover -s tests -p 'test_provider_verification.py' -v
```

The runtime reader in `core/provider_intelligence.py` is read-only and has a safe empty fallback if the generated snapshot is missing or invalid. The Discord bot does not need to poll upstream sources at startup, keeping runtime traffic and memory overhead low on constrained hosting.


## Additional OpenAI-compatible adapters

The in-process gateway includes direct Chat Completions adapters for:

| Provider | Base URL | Billing treatment |
|---|---|---|
| Chutes.ai | `https://llm.chutes.ai/v1` | Paid/credit-funded; no Free allow-list enrollment |
| SiliconFlow | `https://api.siliconflow.com/v1` | Account/model pricing varies; PAID / UNVERIFIED until separately reviewed; exact-model consent required |
| Z.AI | `https://api.z.ai/api/paas/v4` | text-model candidates remain billing-unverified; GLM-Image image generation is paid and requires exact provider consent for personal keys |
| LLM7.io | `https://api.llm7.io/v1` | Model tiers/pricing vary; PAID / UNVERIFIED until separately reviewed; exact-model consent required |

These adapters reuse AshenAI's native streaming parser, timeout handling, per-user credential storage, redacted errors and circuit health tracking. They add no dependency or external gateway. The endpoint and protocol are documented by the respective providers; model availability, account billing and key validity are tested only when a user explicitly connects their own credential.


The four newly added PNG assets are compact AshenAI monogram fallback marks (CH, SF, ZA and L7), not official provider artwork. They keep Discord's provider picker complete while official logo licensing and source verification are handled separately.


## Personal provider connection diagnostics

When a user connects a provider in the dashboard, AshenAI sends one minimal, single-turn streaming inference request to the selected model using only the key submitted by that user. The key is tested before encrypted storage and is never returned to the browser. The dashboard reports the adapter protocol, measured round-trip time, whether usage metadata was returned, and whether that specific model produced a response.

Failed tests are classified into safe categories: authentication rejected (401/403), billing or credits required (402), model/endpoint not found (404), quota/rate limited (429), timeout, provider unavailable (5xx), or request/model rejected (400). Raw provider response bodies and credentials are not included in diagnostic output.

A successful test proves only that one request worked at that moment. It does **not** prove the account is free, has no payment method, has no paid overage, that every model is available, or that future requests will succeed. The test itself is an inference request and may consume provider quota or incur charges; the exact provider/model must be explicitly authorized before a potentially billable test request. Dashboard diagnostics never change the Free allow-list.


## Dashboard live model discovery

The dashboard's **Discover models with my key** action sends the submitted personal credential to AshenAI's authenticated backend and uses it only for a provider model-list request. It does not save the key, send an inference prompt, or consult the global Discord credential. The browser receives model IDs and source labels only.

- OpenAI-compatible providers use their configured API base URL with `GET /models`; Anthropic uses its native `GET /v1/models` endpoint and authentication headers.
- Cloudflare live listing is intentionally not enabled until its account-scoped model-list contract is verified. The UI falls back to the curated catalog rather than guessing an endpoint.
- Results are cached in memory for five minutes using a one-way credential fingerprint. The cache is bounded to 128 provider/credential entries and stores model IDs only.
- A provider's model-list endpoint may be unsupported, rate-limited, or temporarily unavailable. In those cases the dashboard shows the curated catalog with an explanatory message.
- Live discovery means only that the provider listed a model at that time. It does not establish price, free-tier status, quota, context size, modalities, or future availability.
- The server marks a model Free-eligible only when it already exists in AshenAI's separately maintained allow-list. Live discovery never mutates that list. The normal billing-mode policy remains enforced by the API when saving or using a model.
- Discovery does not send a test prompt and does not intentionally consume inference tokens. Provider API requests may still be subject to that provider's account-level API limits.


## Dashboard model selection and billing safeguards

The **My AI Providers** catalog includes search plus filters for AshenAI Free eligibility, reported modality and minimum context size. Filters use only fields actually present in the discovery snapshot; missing capability values are not inferred. The picker shows only model IDs from the discovery feed, while its selectable-provider list comes from an authenticated backend endpoint built from native adapters and AshenAI's maintained model catalog.

A model is labeled **Free allow-listed** only when its exact provider/model ID is present in `core.models.FREE_MODELS`. Every other model is labeled **Not on AshenAI Free allow-list**; this is not a claim that the provider charges for it, because account-specific and model-specific billing may remain unknown. The UI never promotes upstream `free` claims or the discovery registry into routing permission.

Selecting a model displays its FREE, CONDITIONAL FREE, PAID or UNVERIFIED label. Conditional Free requires account-tier confirmation; PAID and UNVERIFIED models require explicit consent for that exact provider/model before testing, saving or inference. The backend enforces `core.ai_policy.model_allowed_for_user`; the picker is convenience UI, not a security boundary. Paid provider charges may apply.

The model-picker endpoint requires a signed-in Discord session and returns model IDs and allow-list booleans only. It never returns stored credentials or consults the global Discord provider key. Discovery-only providers remain visible for research but cannot be selected until AshenAI has a native adapter.

## Model capability metadata in the dashboard

The Provider & model discovery panel displays source-reported model context size, maximum output, modality and rate-limit notes when those fields are present in the refreshed community catalog. Search matches these fields as well as provider and model names. The display is deliberately labeled as catalog information: values may be stale, incomplete or expressed in provider-specific formats.

A model appearing in the catalog means only that an upstream source listed its ID. It does not prove that the provider currently serves the model, that the user's account can access it, or that a particular API protocol supports every modality. AshenAI does not infer unsupported capabilities or retirement status from missing metadata. Unknown fields remain absent rather than being guessed.

Billing remains a separate evidence-gated state. Model metadata marked `unverified` is not an approved Free route. The dashboard's existing Free allow-list and `core.ai_policy` remain the only routing authorization; catalog discovery and model capability display never change them.


## Model favorites, history and comparison

The dashboard stores each signed-in user's model favorites (up to 20) and recently selected models (up to 10) in the existing metadata store, keyed by Discord user ID. The preference API requires a valid Discord session; writes additionally require the dashboard CSRF token. Stored entries contain only provider and model IDs—never API keys, prompts or inference data.

The picker can filter to favorites or recently used models. Selecting a model adds it to the recent list. Favorites can be toggled without changing the selected model or its per-model authorization. A side-by-side comparison tray supports up to three models and displays only available catalog metadata (provider, allow-list status, context, maximum output and modalities). Missing metadata remains unknown. Comparison is a local UI operation and never changes routing.

The backend revalidates provider IDs and model IDs against AshenAI's current native provider catalog before persisting preferences. Stale or unsupported entries are discarded when preferences are read, so removed models do not remain actionable in the picker. These preferences do not affect provider priority, automatic fallback, Free eligibility or Paid opt-in.


## Catalog-based model fit suggestions

The dashboard includes a lightweight **Model fit suggestions** panel. Users can choose general chat, coding, reasoning, vision, or long-context work and optionally require a minimum reported context window. Suggestions are limited to providers with native AshenAI adapters and model IDs present in the authenticated model catalog.

The matching is deliberately conservative and explainable:

- Vision suggestions use catalog modality metadata or an explicit vision-related model-ID marker.
- Coding and reasoning suggestions use model-ID markers only; these are hints, not evidence of benchmark performance.
- Long-context suggestions require a reported context value that meets the user's selected minimum.
- General chat lists selectable catalog models without asserting a quality ranking.
- Models are displayed with their per-model billing label. Only FREE, attested CONDITIONAL FREE, or explicitly consented PAID / UNVERIFIED models are eligible for a user's requests.

When multiple candidates match, the list is ordered first by Free allow-list eligibility and then by reported context size where available. This ordering is a catalog-fit heuristic only. AshenAI does not invent speed, latency, quality, cost, uptime or benchmark scores. Unknown capability metadata remains unknown. The user must still explicitly select a suggestion; a suggestion never changes provider credentials, per-model consent, model routing or fallback policy. Provider charges remain possible when the user has explicitly consented to that exact model.

No inference request is made to generate these suggestions. They are computed from the local provider catalog and the signed-in user's per-model eligibility and consent.


## Per-user provider health in the dashboard

The **Connection health** panel reads observations already recorded by AshenAI's native gateway while the signed-in user's saved credentials are used. Metrics are filtered by one-way credential fingerprints matched against that user's own saved keys; the API does not return credentials or fingerprints and does not expose global Discord-key health. The panel reports request, success and failure counts, observed success percentage, last request latency/status and circuit cooldown state.

Health observations are held in process memory only and reset when the bot restarts. They are not a durable uptime monitor, provider-wide status page, latency benchmark or prediction of future availability. A provider with no observed requests is labeled **not tested**. Refreshing the panel is read-only and makes no provider request. It cannot verify account billing, Free eligibility or paid-overage settings, and it never changes routing, provider priority or per-model consent.


## Approval-only provider fallback insights

The dashboard can generate alternatives after a provider failure. Recommendations are limited to providers for which the signed-in user has at least one saved credential and a model permitted by the user's exact model consent. A provider is recommended only when the user has a saved credential and at least one model that is FREE, conditionally attested, or explicitly authorized as PAID / UNVERIFIED.

Candidates are ordered using the user's own in-process gateway observations: previously successful connections first, then untested, then degraded, then cooling down. An untested connection is explicitly labeled unknown, not healthy. These are historical observations, not live probes or availability guarantees. The user must press **Review this provider** and then separately save/test the connection. Dashboard recommendations are advisory and do not change credentials or model selection; live Discord routing can fail over only to models already authorized for the user.


## Per-key connection management

The dashboard connection list represents each saved API key independently. It exposes only opaque credential IDs and non-secret metadata; decrypted key material is never returned to the browser. Users can test one selected saved key, make it the preferred key for that provider, disable it without deleting it, or remove that one key. A disabled key is excluded from the normal credential list and automatic fallback order but remains encrypted at rest until explicitly removed.

Making a key primary raises its priority within that user's provider credentials. It does not change per-model consent, select a paid model, or test the key. The explicit Test key action sends one small inference request through the native gateway using only the selected key and a model already authorized for that user; it does not fall back to another credential. The test may consume provider quota or incur charges, and a successful request does not verify free-tier status.

All management writes require the authenticated dashboard session and CSRF token. Every credential lookup and mutation is scoped by Discord user ID, provider, and credential ID. API responses contain no key values, ciphertext, nonce, or credential fingerprints. Existing legacy credentials are preserved; if a legacy entry cannot be managed individually, the dashboard requires reconnecting it rather than silently migrating or deleting it.


## Per-key connection health and backup visibility

The dashboard's connection list now shows observed health separately for each saved credential, not only a provider-wide aggregate. The signed-in user's authenticated health request maps the gateway's one-way in-memory credential fingerprints back to the user's own saved credential IDs server-side. The response contains only the opaque credential ID, provider, request/success/failure counts, last observed latency and HTTP status, last success time, cooldown state and a success percentage. It never returns the key or its fingerprint.

A key with no recorded request is labeled **not tested**. A key with recent authentication, billing, quota or availability failures may show **cooling down** with the remaining cooldown estimate. A provider aggregate remains available for the existing connection-health and fallback-insight panels, but it must not be interpreted as the health of every key belonging to that provider.

Health is recorded by the native gateway when a key is used by normal streaming or dashboard inference, including explicit per-key tests. Observations remain process-memory-only and reset on restart. Disabled saved keys can still be shown as not tested or with their previous in-process observations; they are excluded from normal credential selection. The health display does not automatically reorder, enable, disable, delete or switch credentials, and does not alter per-model billing authorization or provider/model selection. Users retain explicit control through Make primary and Enable/Disable.
## Intelligent backup-key selection

When a request uses a provider with multiple enabled saved credentials, AshenAI attempts credentials in the user's saved priority order. The explicitly promoted **primary** key is tried first; legacy `/setup` credentials remain supported as the final compatibility fallback because they have no independently configurable priority.

- A credential currently in its gateway cooldown is skipped so an eligible backup can be tried without waiting for the cooldown to expire.
- Retryable authentication, billing/credit, quota, timeout and upstream availability failures can move the request to the next saved key for the same provider and model.
- The retry path does not change the selected model or its per-model authorization. Eligibility and consent checks still happen before inference; a backup key cannot authorize a PAID or UNVERIFIED model.
- Streaming Discord responses are never restarted after a non-empty response delta has been emitted. This prevents duplicate or mixed answers.
- Dashboard Playground/template generation buffers the complete answer before returning it, and uses the same provider/model across that provider's saved keys. A failed key is recorded in its own health history; a successful key clears its error state.
- Credentials remain server-side and scoped to the signed-in user. No global Discord key is used for dashboard BYOK, and no key material or fingerprints are returned to the browser.

This is credential resilience, not provider/model selection intelligence: key rotation does not silently change the selected provider, model, or per-model billing authorization. Provider-level alternatives remain a separate route decision and must continue to respect the current billing policy.
### User-controlled automatic backup-key attempts

The My AI Providers dashboard includes a per-user **Automatically try backup keys** preference. It defaults to enabled to preserve existing behavior. When disabled, AshenAI tries only the first enabled saved credential in priority order for each provider; it does not attempt the next saved credential after a retryable failure.

The preference is stored in the backend `meta` table under a user-scoped key, read and written through authenticated dashboard endpoints, and writes require the session CSRF token. The browser receives only the boolean preference, never credential material.

This setting controls additional credentials within a provider. It does not alter the user's provider order, selected model, or per-model billing authorization, and it does not disable the separate provider-level fallback behavior. per-model eligibility and consent enforcement remain authoritative. The default is enabled for existing users; users can opt out at any time.
## Dashboard provider attempt history

My AI Providers includes a **Recent AI request attempts** panel for dashboard Playground and Template Studio model calls. Each event records the requested provider/model, the provider/model that ultimately returned a response, and the ordered credential attempts with opaque credential IDs, HTTP status (when available), latency, and success/failure outcome.

The history is scoped to the authenticated Discord user and retains at most the latest 20 dashboard AI requests. It is stored in the existing `meta` table; it does not store API keys, credential fingerprints, prompts, generated responses, or raw provider error text. Credential IDs are management identifiers, not secret material. The authenticated read endpoint is `GET /api/v1/dashboard/provider-attempt-history`.

This history is separate from gateway circuit health. Gateway health remains process-memory-only and covers gateway inference; the request history persists across restarts for dashboard BYOK requests. Neither is a provider availability guarantee or billing verification. Discord global-key requests are not included in this dashboard history.
## Dashboard AI usage analytics

The My AI Providers page includes usage analytics for dashboard Playground and Template Studio inference. Successful requests contribute provider-reported input/output token counts only when both values are valid non-negative integers. Missing usage remains unreported; AshenAI does not estimate tokens from prompt length or invent values.

Usage is stored as compact UTC daily aggregates in the existing `meta` table under a per-user key. The aggregate includes request/success/failure counts, provider and model totals, credential attempt/success/failure counts, and provider-reported token totals. It retains at most 90 days and bounds the number of model/credential dimensions per day. No prompts, completions, API keys, fingerprints, or raw provider errors are stored in usage analytics.

Authenticated endpoint: `GET /api/v1/dashboard/provider-usage`. It returns current-month totals, last-30-day provider/model/credential breakdowns, and daily totals. The endpoint is scoped to the signed-in dashboard user; it does not include Discord global-key traffic, provider connection tests, model discovery calls, or other non-dashboard inference.

Cost estimates and spending alerts are intentionally not presented in this phase. AshenAI does not have verified, current, account-specific provider pricing or billing-plan data, so token counts must not be represented as currency or as a guarantee of provider charges. Any future cost display must use explicit pricing provenance and clearly identify estimates.


## User-controlled dashboard AI usage limits

My AI Providers lets each signed-in user set optional daily and monthly limits for dashboard Playground and Template Studio requests and provider-reported tokens. A value of zero disables that individual limit. Warning thresholds are shown at 50%, 75%, 90% and 100%; users can separately choose whether AshenAI blocks new dashboard inference requests after a configured threshold is reached.

Settings are stored in the existing `meta` table under a Discord-user-scoped key. The authenticated API is `GET/PUT /api/v1/dashboard/usage-limits`; writes require the dashboard CSRF token. Limits are evaluated centrally before the personal-key completion path, so both Playground and Template Studio use the same per-user settings. They do not affect Discord global-key inference, credential connection tests, provider model discovery, or other non-dashboard provider calls. They do not change provider order, credentials, model selection, per-model billing authorization, or fallback policy.

Request counts use completed dashboard inference attempts, including failed attempts that AshenAI records. Token counts include only valid input and output token totals reported by a provider after successful inference; AshenAI never estimates missing tokens. This means a provider that omits usage cannot contribute to token-limit accounting. A token limit is checked before a new request against already reported usage, so the in-flight request can take the total over the threshold. Concurrent requests may also pass the same pre-request threshold before either finishes. The control is therefore a best-effort dashboard usage guard, not a strict concurrency-safe quota, provider-side hard cap, or guarantee against provider charges.

Daily and monthly periods use UTC. The limits are independent of the analytics retention window and are private to the signed-in dashboard account. No currency budgets or spending estimates are included because provider pricing and account-specific billing are not verified.


## Provider quota signals and credential awareness

My AI Providers exposes `GET /api/v1/dashboard/provider-quota-status`, authenticated to the signed-in user. It derives the latest observed signal for each provider/credential pair from the latest 20 dashboard AI request events. HTTP 429 is shown as rate-limited, HTTP 402 as credits/billing required, and HTTP 401/403 as credential rejected. A later successful request clears the prior warning for that credential in this recent-history view.

The gateway captures only a narrow allow-list of numeric response headers when providers return them: request/token limits, remaining request/token counts, reset values, and numeric `Retry-After`. Header names and formats vary by provider, so AshenAI does not claim that missing fields mean quota is unlimited or healthy. Reset values are displayed as provider-supplied values rather than converted into an assumed timestamp. Remaining quota is displayed only when a recognized provider response header supplied it.

Quota metadata is attached to the failed credential attempt and stored in the per-user, latest-20 request history. Arbitrary headers, response bodies, account identifiers, authorization data, API keys, prompts, and responses are not persisted. No quota polling requests are sent; refresh reads the existing local history and does not consume provider quota. The dashboard's existing alternative finder can be used to review other configured providers, but this feature never switches provider, credential, model, or per-model authorization automatically. A provider whose observed credentials are all in active gateway cooldown is omitted from fallback suggestions until the cooldown expires or a later successful request establishes recovery; it remains visible in health diagnostics.

These are observations from recent requests, not guaranteed live balances, complete provider quota APIs, billing verification, or a prediction of future availability. The panel does not affect Discord inference or the global Discord key.


## Recovery-aware health state

Health observations are process-memory-only and are reset when the bot process restarts. The current health state is based on the latest credential condition rather than lifetime failure totals: a successful request resets consecutive failures and cooldown, so a recovered credential returns to `healthy` while its historical failure counter remains available for diagnostics. For providers with multiple saved credentials, the aggregate provider state is `healthy` when at least one observed credential is healthy; individual cooling credentials remain visible in the per-credential view.


## Scheduled refresh PR fallback

The provider-intelligence workflow pushes a snapshot branch and attempts to open a review PR. If the repository's GitHub Actions token is not permitted to create pull requests, the job emits a warning and a compare URL in the workflow summary, then still dispatches exact-branch validation. This fallback must never auto-merge the snapshot or grant Free eligibility/routability; provider and model policy remains manual-review only.
