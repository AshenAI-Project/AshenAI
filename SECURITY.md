# Security policy

## Reporting a vulnerability

Please do not publish exploitable vulnerabilities, credentials, private user data, or attack instructions in a public issue or pull request.

Use GitHub's **Report a vulnerability** flow in the repository Security tab when private vulnerability reporting is available. If it is not available, contact the repository owner privately through their GitHub profile and ask for a secure reporting channel. Do not send API keys, OAuth tokens, session cookies, database files, or production secrets.

Include:
- A concise description and affected component.
- The impact and realistic preconditions.
- Reproduction steps using a local test environment and synthetic data.
- A suggested mitigation, if known.

Please allow time for triage and a coordinated fix before public disclosure.

## Scope

Security-sensitive areas include:
- Discord command authorization, owner-only controls, and persistent component interactions.
- Dashboard Discord OAuth, session cookies, CSRF protection, and account isolation.
- Encryption and lifecycle of provider credentials, OAuth records, and the master encryption key.
- AI provider routing, Free/Paid billing boundaries, quotas, retries, and credential failover.
- Image URL fetching, redirects, DNS resolution, and attachment validation.
- Marketplace template import, review, installation, rollback, and deletion.
- GitHub Actions, deployment automation, CI permissions, and release workflows.

## Safe testing

- Test only against a local or explicitly authorized preview environment.
- Use synthetic accounts, content, and credentials.
- Do not run destructive tests against production or another user's data.
- Do not attempt to extract, print, or transmit production secrets.
- Do not deploy, restart, migrate, or modify production data as part of vulnerability reproduction.

## Supported release

The main branch is the production release line. Feature branches and pull-request previews are not production releases. A passing CI run or preview deployment does not establish production acceptance.
