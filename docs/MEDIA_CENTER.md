# Media center

Use `/help` → **Media & Creativity** for image generation, Great Sage voice, provider setup, shared-key usage limits, and credential management. Use `/settings panel` to configure or manage provider connections.

## Generate
- `/imagine` generates an image with the configured image provider.
- `/speak` generates speech using AshenAI's fixed Great Sage voice profile.
- `/settings voice` privately changes your Great Sage speaking speed; the default is 1.00x. Voice configuration is part of the unified settings center.
- Video generation is not offered.

## Provider setup
Use `/settings panel` and choose **Image Generation** or **Great Sage Voice**. Setup displays provider availability and billing labels, handles any required paid-use consent, tests credentials, and saves keys through the existing encrypted credential flow. Never share API keys in public channels.

## Shared-key usage
The shared image and voice credentials are limited to 10 generations per user, per service, per UTC day. A separate operator-wide ceiling also protects shared credentials. Personal credentials use the external provider account's quota and do not consume the shared-key user allowance.

## Credential management
Open `/settings panel` → Image Generation or Great Sage Voice, select the connected provider, then choose **Remove connection**. The owner-only shared-key controls remain restricted to the configured bot owner. Removing a stored key does not cancel an external provider subscription or billing relationship.

## Scope
This center is informational navigation. It does not execute generation, change providers, store keys, or bypass the existing setup and billing-consent checks.
