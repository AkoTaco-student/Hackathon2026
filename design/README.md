# TCS Digital Assistance – design handoff

Everything needed to rebuild the member web app and the expert desk in code, without guessing. Written for developers and for coding assistants (Claude, Copilot…). **All interface text is in English** for the hackathon.

## Read in this order

1. **This file**: principles, rules, mapping to the existing code.
2. `tokens/tokens.css` (+ `tokens.json`): colours, fonts, sizes, radii, shadows. Use these variables, never raw values.
3. `COMPONENTS.md`: every component, its anatomy, sizes, states and behaviour.
4. `SCREENS.md`: the 12 member screens and the case lifecycle; the expert desk.
5. `icons/README.md`: every pictogram, with preview, use and states.
6. `code/gauge.js`: drawing code for the Scam Meter, the splash pictogram and the wave bar shape (static examples: `screens/gauge-*.svg`).
7. `screens/*.html`: the clickable reference mock-ups. When in doubt, the HTML is the truth: inspect it.

## The product in one paragraph

A member who received something suspicious (SMS, e-mail, letter, QR code, phone call) talks to the TCS assistant in a chat. The assistant answers with **pinned cards** (Diagnosis, Help, What's next) that are always one tap away in the wave bar, even after a long conversation, and are replaced (not duplicated) when new context changes them. A human TCS expert can take over. Each case is anonymised and archived for TCS; members can optionally sign in to keep their history and reach TCS.

## Design principles

- **For members aged 50+**: body text 16 px minimum, tap targets 44 px minimum, every icon has a text label somewhere, plain words (never “phishing”, “URL”, “domain”).
- **The meter never says “safe”.** Lowest band is “No indications found”.
- **Uncertainty is used, not shown off**: confidence lives in the Diagnosis details. Rule for the engine (to validate with the backend): low confidence never makes a message look safer. Reliability < 35 % → “Can't judge yet” + expert. Low score with medium confidence → raise the floor, e.g. `risk = max(risk, (1 − reliability) × 60)`. High scores are never lowered.
- **Colour means something**: TCS yellow = brand and actions; grey / yellow / Swiss red = risk only; pink gradient = SOS help only.
- **Same family as the official TCS app**: yellow pills, borderless light-grey boxes, slab titles, line pictograms, wave bar with a hump on the active item.

## Typography

| Use | Font | Weight | Size |
|---|---|---|---|
| Page / pop-up title | Roboto Slab | 700 | 24 px |
| Card title, warning title | Roboto Slab | 700 | 17–18 px |
| Labels, pins, menu items, tab label | Roboto Slab | 700 | 12–16 px |
| Body, chat, buttons | Nunito Sans | 400 / 600 | 16 px |
| Secondary | Nunito Sans | 400 | 13–15 px |
| Case number | monospace | 700 | 17 px |

Fonts are bundled in `assets/fonts/` (Roboto Slab: Apache 2.0; Nunito Sans: OFL). Do not load them from Google: the app must work offline and must not call third parties. The official TCS fonts are Museo Slab / Museo Sans (licensed); if TCS provides them, put them first in the font stack.

## Mapping to the existing code

| Existing | What to do |
|---|---|
| `app/member/css/app.css` variables `--yellow --ink --muted --line --bg --card --red --grey…` | Replace values with `tokens.css` (`--yellow` → `--tcs-yellow #FFEB00`, `--ink` → `#1A1A1A`, `--muted` → `#5A5A5A`, `--line` → `#E4E2DD`, `--bg` → `#FFFFFF`, `--card` → `#F3F2EF`, `--red` → `#DA291C`, `--grey` → `#BFC3C9`) |
| `app/member/js/meter.js` hard-coded band colours | Replace the drawing with `gauge()` from `code/gauge.js` |
| `app/member/index.html` single result screen | Becomes the chat layout: header → wave bar → feed → composer (`COMPONENTS.md` 1–7) |
| Feedback buttons “I already paid” / “I gave my codes” | Kept as the two choices behind the SOS button |
| `app/qml/components/Theme.qml` | Use `tokens.json` → `desk_light`; **`bandColor()` / `bandTone()` must return grey for the low band, never green** |

## Assets

- `assets/app-icon-1024.png`: app / home-screen icon (also for `manifest.json` 192 and 512, `apple-touch-icon`, favicon).
- `assets/tcs-logo.png`: TCS badge used in the header. **Use of the official TCS logo is subject to TCS approval** (to confirm with the challenge contact).
- `icons/app-pictogram-gauge.svg`: black meter for the splash (same diameter as the white ring of the TCS badge).

## Open points

1. TCS approval for the logo.
2. Optional e-mail at onboarding: no backend yet; if kept, privacy text becomes “No account needed. E-mail only if you want a notification.”
3. Pop-up gestures (swipe) are specified, not animated in the mock-up.
4. Expert desk: Campaigns, Learning and Security pages to restyle with the same tokens.
