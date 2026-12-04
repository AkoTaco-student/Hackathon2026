# Pictograms

All UI pictograms share one style so they read as a family:

- 24 × 24 grid (alerts on 48, hand-stop on 40, SOS glyph on its own disc)
- line style, stroke `#1A1A1A`, width **1.7**, round caps and joins
- no fill at rest; **active state = inner fill `#FFEB00`** (yellow), stroke unchanged
- rendered at 26 px in the wave bar (Help: 30 px), 22–24 px in lists and menus
- always paired with a text label somewhere on screen (members are 50+)

The `-active` files are the yellow-filled versions for the open pin.

| Preview | File | Used for | Size and states |
|---|---|---|---|
| <img src="alert-no-indications.svg" width="28"> | `alert-no-indications.svg` | Risk level 0–30 % “No indications found” | 28–30 px next to the level name |
| <img src="alert-suspicious.svg" width="28"> | `alert-suspicious.svg` | Risk level 30–70 % “Suspicious” | 28–30 px |
| <img src="alert-very-likely.svg" width="28"> | `alert-very-likely.svg` | Risk level 70–100 % “Very likely a scam” (no-entry sign, same size as the triangles) | 28–30 px |
| <img src="archive.svg" width="28"> | `archive.svg` | Menu · My cases | — |
| <img src="case-letter.svg" width="28"> | `case-letter.svg` | My cases · letter / invoice case | — |
| <img src="case-sms.svg" width="28"> | `case-sms.svg` | My cases · SMS case | — |
| <img src="close-case.svg" width="28"> | `close-case.svg` | Menu · Close this case | — |
| <img src="close-x.svg" width="28"> | `close-x.svg` | Menu · close | — |
| <img src="composer-mic.svg" width="28"> | `composer-mic.svg` | Composer · speak (inside the text field, right) | 22 px |
| <img src="composer-plus.svg" width="28"> | `composer-plus.svg` | Composer · add a photo or file | In 44 px circle #F3F2EF |
| <img src="composer-send.svg" width="28"> | `composer-send.svg` | Composer · send | In 44 px circle #FFEB00 |
| <img src="external.svg" width="28"> | `external.svg` | Link row · opens outside | — |
| <img src="headset.svg" width="28"> | `headset.svg` | Menu · Technical help | — |
| <img src="link-app.svg" width="28"> | `link-app.svg` | What’s next · official app | — |
| <img src="link-website.svg" width="28"> | `link-website.svg` | What’s next · official website / Menu · Language | — |
| <img src="lock.svg" width="28"> | `lock.svg` | Menu · How your data is protected / “Sign in” badge | — |
| <img src="menu-burger.svg" width="28"> | `menu-burger.svg` | Yellow header, right · opens the menu | Stroke #000, width 1.9, 26 px |
| <img src="menu-new-case.svg" width="28"> | `menu-new-case.svg` | Menu · New case | — |
| <img src="phone.svg" width="28"> | `phone.svg` | What’s next · Call TCS / Menu · Call TCS | — |
| <img src="pin.svg" width="28"> | `pin.svg` | Pin chip on pinned chat cards (“Latest diagnosis”…) | 14 px, inside yellow pill; grey pill when replaced |
| <img src="reason-ai-checked.svg" width="28"> | `reason-ai-checked.svg` | Why list · checked by Apertus + confidence | — |
| <img src="reason-card-asked.svg" width="28"> | `reason-card-asked.svg` | Why list · page asks for card details | — |
| <img src="reason-community.svg" width="28"> | `reason-community.svg` | Why list · reported by other members | — |
| <img src="reason-fake-link.svg" width="28"> | `reason-fake-link.svg` | Why list · link is not the official site | — |
| <img src="reason-time-pressure.svg" width="28"> | `reason-time-pressure.svg` | Why list · urgency / deadline | — |
| <img src="sos-button-glyph.svg" width="28"> | `sos-button-glyph.svg` | White glyph inside the pink SOS button (radio arcs: small inside, large outside) | Fills the 96–110 px disc |
| <img src="suggest-paste.svg" width="28"> | `suggest-paste.svg` | Welcome chip · Paste a message | — |
| <img src="suggest-photo.svg" width="28"> | `suggest-photo.svg` | Welcome chip · Take a photo | — |
| <img src="tab-diagnosis.svg" width="28"> | `tab-diagnosis.svg` | Top wave bar · Diagnosis pin | Active: fill the gauge arc area #FFEB00 (see tab-diagnosis-active) |
| <img src="tab-diagnosis-active.svg" width="28"> | `tab-diagnosis-active.svg` | Top wave bar · Diagnosis pin, active | — |
| <img src="tab-help-sos.svg" width="28"> | `tab-help-sos.svg` | Top wave bar · Help pin (SOS inside open circle, handset along the bottom-left of the circle) | Rendered 30 px (others 26 px). Active: inner circle #FFEB00 |
| <img src="tab-help-sos-active.svg" width="28"> | `tab-help-sos-active.svg` | Top wave bar · Help pin, active | — |
| <img src="tab-whats-next.svg" width="28"> | `tab-whats-next.svg` | Top wave bar · What’s next pin (bulb with small rays) | Active: bulb #FFEB00 |
| <img src="tab-whats-next-active.svg" width="28"> | `tab-whats-next-active.svg` | Top wave bar · What’s next pin, active | — |
| <img src="tip-doc.svg" width="28"> | `tip-doc.svg` | Good to know list · document | — |
| <img src="warning-hand-stop.svg" width="28"> | `warning-hand-stop.svg` | “Don’t click or pay” warning card | 36–40 px |
| <img src="app-pictogram-gauge.svg" width="28"> | `app-pictogram-gauge.svg` | Black line meter on the splash screen and the app icon | Same diameter as the white ring of the TCS badge on the splash |
