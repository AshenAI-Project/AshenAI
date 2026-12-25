# Discord Components V2 implementation guide

This guide records AshenAI's message-layout conventions and the regression checks required when changing Discord command UX.

## Source of truth

- [Discord Component Reference](https://docs.discord.com/developers/components/reference)

- [Discord: Using Message Components](https://docs.discord.com/developers/components/using-message-components)

Discord Components V2 messages use the IS_COMPONENTS_V2 flag. Once that flag is set, the message cannot be converted back to a legacy content/embed message. Components V2 replaces ordinary message content and embeds with components such as TextDisplay, Container, Section, MediaGallery, and File.

## AshenAI layout conventions

- Use discord.ui.LayoutView for V2 message layouts.
- Use discord.ui.Container to group related content into a card.
- Use discord.ui.TextDisplay for all visible text inside a V2 message.
- Use discord.ui.ActionRow for buttons and select menus.
- Keep personal configuration, key-management, budget, privacy and account diagnostics ephemeral.
- Keep long-running work behind an initial defer; Discord interactions have a short initial-response deadline.
- Check the invoking user's ownership in every interactive view callback. A private initial response does not replace callback authorization.
- Use discord.AllowedMentions.none() for user-generated content unless mentions are intentionally required.
- Never put API keys, OAuth tokens, private prompts, or provider response bodies into a card or diagnostic.

## Editing and cancellation rules

A V2 message remains a V2 message for its lifetime. Do not edit a V2 message by setting legacy content or embed fields. To cancel or finish a V2 flow, replace its LayoutView with a small terminal V2 view or remove the components while leaving the message in the V2 format.

The privacy panel follows this rule: its Cancel action replaces the privacy card with a terminal LayoutView containing a cancellation message. It does not attempt to turn the message back into legacy content.

## Content and layout limits

Keep the Discord component limits in mind when composing cards:

- A message can contain at most 40 components.
- The combined content across all TextDisplay components in one message or modal may total up to 4,000 characters.
- A Section can contain up to three TextDisplay children and requires an accessory.
- A Thumbnail can only be used as a Section accessory.
- A MediaGallery can contain up to 10 media items.
- An Action Row can contain up to five buttons/overflow menus, or one select component.
- Interactive custom_id values must be unique within the message and contain 1–100 characters.
- Interactive component custom_id values must be unique within the message and fit Discord's documented length limit.

Prefer short, scannable cards over deeply nested or oversized layouts. Keep a fallback/empty state for missing provider credentials, no usage history, no saved notes, and empty leaderboards.

## Test expectations

When a command is migrated from plain text or embeds to Components V2:

1. Update tests to inspect the LayoutView component tree and collect TextDisplay.content; do not keep asserting against a positional send_message text argument.
2. Exercise the view's owner/permission checks.
3. Exercise button/select callbacks, including cancel, timeout and error states.
4. Assert that V2 callbacks do not send legacy content or embed fields.
5. Run the complete Python suite, Worker typecheck/tests, dashboard JavaScript syntax checks and static website validation.

Relevant coverage includes tests/test_free_defaults.py, tests/test_status_extras.py, tests/test_unified_games_status.py, tests/test_privacy_components_v2.py, tests/test_voice_branding.py, and tests/test_wiring.py.

## Global-route privacy boundary

/status may show a user's own provider and general gateway health. Details about the operator's global Discord free route, including its configured provider/model and shared caps, are owner-only. Dashboard inference remains BYOK and must never be described as using the operator's global Discord key.

## Single-card /setup flow — PR #43 review notes

PR #43 proposes an owner-scoped ephemeral Components V2 `LayoutView` with overview, category, provider, model/key and completion states.

The branch preserves the Free/Paid safety boundary: `SetupModal.on_submit` reads the user's billing mode and calls `ai_policy.model_allowed` before testing or saving a chat provider key. A paid model is rejected in Free mode before any connection test or credential save. Keep this guard and its regression test.

The branch also wires OpenRouter OAuth connect/disconnect controls into the single-card AI model step, and owner-only shared-default toggles into the image and Great Sage Voice categories. Media credentials are tested with a real image/audio payload before encryption and persistence. The shared-default path is restricted to the configured bot owner and stores image/voice credentials in distinct owner-scoped credential namespaces.

**Discord modal limitation:** a modal is not attached to a message; submitting it creates a new interaction. Do not assume the modal-submit interaction always contains the ephemeral setup card's message. The current helper edits a message only when Discord supplies one; otherwise it sends a separate ephemeral result card. This is an intentional safe fallback, not proof that the original setup card was replaced. Keep this behavior explicit in UX copy and tests. See [Discord's Components & Modals guide](https://docs.discord.com/developers/platform/components) and [interaction response documentation](https://docs.discord.com/developers/interactions/receiving-and-responding).

Before merge, verify owner-only shared image and voice defaults, user isolation, OpenRouter OAuth lifecycle, modal success/failure/duplicate-key paths, timeout behavior, and the full CI suite on the final PR head.


## Reply-rating interaction acknowledgement

The persistent Good/Bad rating buttons acknowledge their component interaction
before calling `record_rating()`. That helper performs SQLite reads and writes,
so database contention must not consume Discord's initial acknowledgement window.
After deferring, the bot sends the result or a safe failure through an ephemeral
follow-up. Database exception details remain server-side. Regression coverage is
in `tests/test_discord_reliability.py` for both controls, acknowledgement order,
missing metadata and database failures.


## Regenerate and Shorter replace the existing answer

Regenerate and Shorter edit the message they are attached to instead of
creating a second public reply. Generation runs in an ephemeral staging
response so the current answer remains visible and survives provider failures
or cancellation. Each new public reply is linked to its exact assistant-history row.
Regenerate and Shorter build context from that specific turn, even when newer
messages exist in the same channel; only that row is replaced. Legacy replies
created before turn-link metadata existed are matched only when their Discord
timestamp identifies exactly one assistant row in that user's same conversation;
ambiguous or expired history receives a private explanation instead of risking
edits to the wrong turn. The Shorter instruction is
transient and is not stored as a separate user turn.
Continue intentionally remains a new reply. Regression coverage lives in
 tests/test_discord_reliability.py and tests/test_core.py.


## Multi-message answer replacement

The persistent controls on the final chunk resolve the entire original answer
from durable answer metadata. Replacement edits the first chunk, publishes new
continuation chunks, then removes the old continuation chunks. If any known
chunk cannot be fetched, the operation fails closed and leaves the answer
unchanged. Legacy replies without group metadata retain the single-message
fallback. The additive `answer_meta.message_ids_json` migration is covered by
schema and callback regression tests.
