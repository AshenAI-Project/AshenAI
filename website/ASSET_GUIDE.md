# AshenAI website and dashboard asset guide

This catalog is based on the current `main` tree and a visual review of every PNG in `images/` and `brand/`. Keep original artwork intact; prefer the brand SVG for UI marks and use the PNGs as approved variants or visual references.

## Brand system

- `brand/ashenai-icon-512.svg` — primary scalable mark (ember/flame inside a hexagon); use for favicon, navigation and compact app identity.
- `brand/ashenai-icon-transparent-512.png` — transparent full icon for overlays and dark/light backgrounds.
- `brand/ashenai-icon-on-dark-512.png` — icon on the dark charcoal background.
- `brand/ashenai-icon-on-light-512.png` — icon on warm paper background.
- `brand/ashenai-ember-mascot-transparent-512.png` — standalone ember mascot.
- `brand/ashenai-ember-mascot-on-dark-512.png` — standalone mascot on dark background.
- `brand/ashenai-favicon-32.png` — small favicon raster.
- `brand/ashenai-social-preview-1200x630.png` — social card / Open Graph preview.
- `ashen-sprite.svg` and `ashen-icons.css` — reusable SVG sprite and CSS icon set. Prefer these over emoji for UI iconography.

## Design references in images/

These PNGs are reference screenshots, mockups, diagrams or visual design guidance. They are not current live dashboard data. Do not embed screenshot values as real usage metrics.

| File | Reference content | Appropriate use |
|---|---|---|
| `163cc466b679ad0ad1a471bc9b10bb6eb9002d10.png` | Server settings and channel persona screen | Server settings layout reference |
| `18c300a889c79e7386e05e47b0dd71f17e102170.png` | Light dashboard overview | Light-theme dashboard reference |
| `19a3a3f8fa89bc1b3769d43f0346049313806c23.png` | Discord /setup provider selection and private key modal | Setup and credential-entry flow reference |
| `19c322a3bc4361eee8405f47f169fbf049fd7ddf.png` | Dark hero/banner artwork | Landing-page composition reference |
| `27ba3f9ff0625cbe716006fc523085a93f76ae69.png` | Provider keys dashboard | Provider connection layout reference |
| `31f80f13c0440c774bbd8dca079211915e89cf24.png` | Three mobile dashboard screens | Mobile navigation and responsive layout reference |
| `3812d6844909560abd038c3ab3bb9d802aab2051.png` | Bot, gateway, provider, database and web dashboard architecture | Architecture documentation |
| `3f5246a0bfb0e811ae9b2fccf8054fe0e569c24d.png` | Dark usage insights screen | Insights visual reference only |
| `48551ac76637e608d7eb2bc96332ace15382da8b.png` | Privacy center screen | Privacy UX reference only |
| `4f889e9d1358b767cdbf0c69ee4ce72a7a62fab4.png` | Feature highlights, FAQ and BYOK panel | Landing-page feature/FAQ reference |
| `5db3b922f570341185d452c3afd484dd6dbeb567.png` | Discord model comparison response | Compare feature reference |
| `66a5627c6a80a3ef6a19e2446c776b973a8c5fec.png` | Character cards and character editor | Character feature reference |
| `710c43ded85a7c345d94ff3f07d60b4be809ce0e.png` | Mobile sign-in, setup and keys screens | Mobile auth/setup flow reference |
| `80b0b5a8bb99e6182791bf7343af04c927b6f045.png` | Dark dashboard overview | Dark-theme dashboard reference |
| `86c88fd9d0d1ef0278ba5145aee37214f6993d82.png` | Public pages and signed-in dashboard information architecture | Navigation / sitemap reference |
| `8841fd23d858b64acfb5953291f37c480844f0a8.png` | Eight-step provider onboarding flow | Setup flow documentation |
| `8adf32664a1c1f50dbbca6edb907f64a484d0bbe.png` | Chat, response controls and usage response | Discord interaction reference |
| `8c4883fe79543574cc464f57592c1f20e88d3858.png` | Help command and privacy explanation | Help content reference |
| `96602825f342c6071686049d5a32990cb7786544.png` | Buttons, inputs, badges and cards in light/dark themes | Component style reference |
| `9686cac1758fc90c66ab769ef9efbd3301ea9f73.png` | Full dark landing-page concept | Landing page layout reference |
| `980e44be2a58f0212e30f101a7b2f3de66873751.png` | Landing hero, setup steps and feature benefits | Landing-page composition reference |
| `99f7270bbff6966f3cc06cf1081ea8c02e094db9.png` | Model selection screen | Model configuration reference |
| `9ca0fec7c2936a46fbca7e4792751a7684d9610c.png` | Full light landing-page concept | Light-theme landing reference |
| `c3210c434f1bca538390968cec09257baa29dc5b.png` | Owner analytics screen | Owner dashboard reference only |
| `d53e60049290a4892920a1a15b08e69a3d35408d.png` | Insights response in Discord | Usage insights copy/layout reference |
| `e85ad4d14c16f1a4c16293f7a594b14813afd411.png` | Warm ember palette | Color token reference |
| `f949d05fd33a90dd2db216889a38bb4a25640901.png` | Flame-in-hexagon logo concept and app icon scale | Brand identity reference |
| `fe08ef9f8c5ad7a7bb676cf04fa4ef669f22c894.png` | Discord community server layout | Community onboarding/support reference |

## Core visual tokens

The landing page and dashboard share the same intended visual language:

- Ember orange: `#E8590C`; deeper ember: `#C2410C`.
- Ash black: `#121212`; charcoal surface: `#1E1E22`; raised surface: `#26262B`.
- Primary text: `#E9ECEF`; muted text: `#ADB5BD`; border: `#2B2D31`.
- Warm light mode: `#FFF9F4` background, white cards, dark text.
- Status colors: success `#51CF66`, warning `#FFD43B`, danger `#FF6B6B`, info `#74C0FC`.
- Typography: Inter with system fallbacks; monospace for code/model IDs.

## Usage rules

1. Use one shared brand mark, color palette, typography, navigation language and interaction style across the landing page, public docs and dashboard.
2. Keep the ember/hexagon mark intact; do not redraw or stretch it.
3. Use dark and light brand variants only on their intended backgrounds.
4. Use design screenshots as references, never as a source of live values or functional UI.
5. Dashboard actions must remain disabled or clearly unavailable until a real authenticated API route exists.
6. Keep the site mobile-first and honor `prefers-reduced-motion`.
