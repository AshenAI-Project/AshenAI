# Dashboard Usage Insights

## Scope

The Usage Insights page reads the authenticated endpoint:

- `GET /api/v1/dashboard/provider-usage`

The response is scoped to the signed-in Discord account and is derived from the existing daily aggregates in the SQLite `meta` table. The page is read-only and makes no provider inference, quota polling, or model-discovery requests.

## What is included

- Dashboard Playground and Template Studio inference requests using the signed-in user's saved provider credentials.
- Request, success, and failure counts.
- Provider-reported input/output token totals when the provider returned valid usage values.
- UTC daily totals for the latest 30-day window and current-month aggregates.
- At most 90 days of retained daily aggregates.

## What is excluded

- Discord bot inference, including the operator's optional global Discord-only OpenRouter route.
- Provider connection tests, model discovery, and other non-dashboard inference.
- Estimated token counts, estimated currency costs, provider account billing status, and unreported usage.

The page must never label these dashboard-only aggregates as total AshenAI usage or actual provider spend. For actual charges, users must consult the provider's own billing dashboard.

## UI behavior

- Uses text nodes and DOM APIs for all dynamic values; no provider data is inserted as HTML.
- Handles missing usage as zero only for display totals; it does not fabricate missing provider usage events.
- Uses an accessible daily bar visualization plus a tabular breakdown.
- Displays an empty state when no usage has been recorded.
- Refresh is a read-only authenticated GET and does not consume AI quota.
