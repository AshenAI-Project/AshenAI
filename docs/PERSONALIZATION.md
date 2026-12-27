# Personalization

Use `/personalize` to open the private navigation center for saved profiles and response preferences.

## Saved profiles
- `/profile create` saves a named provider, model, and personality combination.
- `/profile list` lists profiles belonging to the invoking user.
- `/profile use` activates one of that user's saved profiles.

## Personalities
- `/personality` selects a built-in personality or custom instructions.
- `/build-personality` creates a saved custom personality.
- `/list-personalities` lists saved custom personalities.

## Reply preferences
- `/style` saves short, normal, or detailed reply length.
- `/language` saves a preferred language name or code (up to 35 characters).
- Both preferences are added to the user's chat system prompt in direct messages and server conversations. They do not change the selected provider, model, or billing route.

## Privacy
Profile and preference data are associated with the invoking Discord user. The existing privacy export and deletion workflows remain the controls for reviewing or removing stored account data.
