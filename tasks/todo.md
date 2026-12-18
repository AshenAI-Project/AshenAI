# AshenAI task index

`tasks/plan.md` is the single authoritative active checklist for engineering, release acceptance, legacy infrastructure retirement and repository hygiene.

This file intentionally replaces the older phase-by-phase v2 task list, which duplicated completed work and retained stale test counts. Historical decisions and implementation details remain available in Git history and the dated audit/changelog documents.

Before closing the project, complete every unchecked item in `tasks/plan.md`. In particular, do not mark live `/imagine`, `/speak`, authenticated dashboard, Wispbyte deployment, restart-persistence or backup/restore checks complete without direct evidence.

Owner approval is required for legal publication, legacy Cloudflare Worker/D1/KV retirement, production data changes, `MASTER_KEY` changes, and any manual production restart/deploy.