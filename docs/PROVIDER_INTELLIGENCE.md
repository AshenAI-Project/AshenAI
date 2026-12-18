# Provider Intelligence and Automatic Updates

AshenAI maintains a discovery-only snapshot of provider and model information from two upstream community catalogs.

## Automatic refresh

GitHub Actions runs `.github/workflows/provider-intelligence.yml` every six hours at minute 23 (UTC) and supports manual dispatch. It retrieves:

- [open-free-llm-api status.json](https://github.com/open-free-llm-api/awesome-freellm-apis/blob/main/status.json): provider health observations, protocol claims, aggregate model counts and provider endpoints.
- [mnfst data.json](https://github.com/mnfst/awesome-free-llm-apis/blob/main/data.json): provider metadata and model IDs, context, modalities and rate-limit descriptions.
- [mnfst sources.json](https://github.com/mnfst/awesome-free-llm-apis/blob/main/sources.json): links to the evidence cited by that catalog.

The updater writes `data/provider-intelligence.json`. It validates the upstream envelope, de-duplicates model IDs, preserves source links and refuses to replace the snapshot with an empty or malformed catalog. The generated file is committed to `main` only when it changes.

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
- The updater never modifies `core.models.FREE_MODELS`, provider credentials, user billing mode or routing priority.
- A newly discovered provider does not become connectable until a native adapter, credential handling, error handling, provider icon and regression tests are implemented.
- Health status in a community catalog is an observation from that source, not AshenAI's own availability guarantee.

Free-mode eligibility remains controlled by the explicit `FREE_MODELS` allow-list and `core.ai_policy`. The final billing authority is the provider's own current official documentation and account-specific billing terms. Where the provider's account tier cannot be inspected, the model must remain conditional or unverified and must not be enrolled in Free mode.

## Local validation

```bash
python scripts/refresh_provider_intelligence.py
python -m unittest discover -s tests -p 'test_provider_intelligence.py' -v
```

The runtime reader in `core/provider_intelligence.py` is read-only and has a safe empty fallback if the generated snapshot is missing or invalid. The Discord bot does not need to poll upstream sources at startup, keeping runtime traffic and memory overhead low on constrained hosting.
