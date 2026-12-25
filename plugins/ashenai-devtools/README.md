# AshenAI Dev Tools

A skills-only ChatGPT/Codex plugin package for repository-aware AshenAI engineering workflows.

## Included Skills

- `ashenai-repo-maintainer`: project-specific engineering, testing, PR, security, and release workflow.
- `host-workspace-operator`: portable host-native read/list/search/grep/write/patch/shell/Python discipline.

The Skills describe workflows; they do not grant GitHub, shell, filesystem, or deployment permissions. Those capabilities depend on the connected host and the user's authorizations.

## Local testing

The repository marketplace is declared in `.agents/plugins/marketplace.json`. Current OpenAI documentation says repo marketplaces are read by the ChatGPT desktop app and supported Codex clients. Availability in ChatGPT Android is not guaranteed.

## Distribution status

This is a repository-local development package. It has not been submitted to or approved by the public OpenAI Plugin Directory. Public submission requires a separate review of listing details, publisher verification, brand assets, privacy/terms URLs, and reviewer evidence.
