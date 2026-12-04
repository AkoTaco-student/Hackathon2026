# Components – member web app

Every component of the member app, with the CSS class used in the reference file `screens/member-chat-flow-v7.html`. Open that file in a browser and use the developer tools to read exact values. Tokens are in `tokens/tokens.css`, icons in `icons/`.

Phone frame used for the mock-ups: 375 × 812. The real app is a responsive web page: keep these sizes, centre the content in a column of max 480 px on desktop.

---

## 1. Yellow header · `.hdr`

| | |
|---|---|
| Height | 88 px including the 40 px phone status area (in a browser: 48 px bar) |
| Background | `--tcs-yellow` |
| Left | TCS badge `assets/tcs-logo.png`, 42 px, radius 6 · title **TCS Digital Assistance** (Roboto Slab 700, 16 px) · subtitle **Scam check** (Nunito Sans 600, 12 px, `#3A3A3A`) |
| Right | `menu-burger.svg`, 26 px, in a 40 px tap target. Opens the Menu (component 9) |
| Always visible | Yes, on every screen |

## 2. Wave bar with pins · `.top`

| | |
|---|---|
| Appears | **Only after the member's first message.** Before that, the header sits directly on the chat |
| Background | White. Flat 52 px; under the open pin a hump 48 px wide that goes down to 64 px. Path: `waveBarPath()` in `code/gauge.js` |
| Shadow | `filter: var(--shadow-wave)` on the **whole bar** so the shadow follows the hump |
| Items | 3 pins, evenly spaced: **Diagnosis** (`tab-diagnosis`), **Help** (`tab-help-sos`, 30 px), **What's next** (`tab-whats-next`) |
| Rest state | Icon only, vertically centred in the 52 px bar. No label |
| Open state | Label above (Roboto Slab 700, 12 px) + icon below, filled yellow (`-active` file). The label+icon group is centred between the header and the tip of the hump (label 10–26 px, icon 28–54 px) |
| No pin open | Chat view: flat bar, no hump |
| Update dot | 10 px red `--risk-high` dot with 2 px white ring, top-right of the icon, when the pinned card changed since last opened |
| Tap | Opens that pin as a pop-up (component 6). Tapping the open pin again closes it |

## 3. Chat bubbles

| Element | Class | Spec |
|---|---|---|
| Member message | `.me` | Right, max 82 % width, `#1A1A1A` background, white text 16 px, radius 18 18 4 18, padding 10/14. Can contain an image thumbnail |
| Assistant message | `.bot` | Left, no bubble, text 16 px. Above: 18 px yellow dot + **TCS assistant** (Roboto Slab 700, 13 px, muted) |
| Time stamp | `.time` | Centred, 12 px muted, e.g. “Today 14:21” |

## 4. Pinned card in the chat · `.card` + `.pin`

The assistant's diagnosis, help and next steps arrive as cards. Each carries a pin chip so the member (and the wave bar) always know which one is current.

| | |
|---|---|
| Card | `--box` background, no border, radius 16, padding 12/14, full width |
| Pin chip | Yellow pill, `pin.svg` 14 px + label: **Latest diagnosis**, **Latest help**, **Latest next steps** (Roboto Slab 700, 12 px) |
| Replaced card | When new context produces a newer card: old card opacity 0.55, chip grey `--pin-replaced` with text **Replaced · 14:21**, compact content |
| Diagnosis card content | Mini gauge 110 px (`gauge()`), level icon + level name, headline (Roboto Slab 700, 17 px) e.g. “Don't click or pay.”, footer row **See diagnosis ›** above a 1 px divider |
| Help card content | Short instruction + footer **Open help and SOS ›** |
| Next-steps card content | Short instruction + yellow pill button to the official channel |
| Rule | Only one “Latest” per kind. The newest replaces the previous one; the wave bar always opens the newest |

## 5. Close-case row · `.closerow`

Shown under the last assistant message **only once a diagnosis exists**. Never blocks typing.
Dashed 1 px border `#CFCCC5`, radius 14, text: **All sorted?** You can close this case. Right: small outline pill **Close case** (38 px, yellow 2 px border).

## 6. Pin pop-up · `.pop` + `.popf`

| | |
|---|---|
| Opens | From a wave-bar pin or a card footer link |
| Position | Drops from under the wave bar (top 140 px in the mock-up) down to above the composer; chat behind dimmed with `--scrim-popup` |
| Shape | White, radius 0 0 26 26, shadow `--shadow-popup`, padding 14/18 |
| Header | Title (Roboto Slab 700, 24 px) + version line: yellow `v2` badge + “Updated 14:32 after your message · before: 62% Suspicious” (13 px muted) |
| Footer | 3 dots (current = 18 px dark pill), grab bar 44 × 5, hint “Swipe up to close · sideways for the next pin” (11 px) |
| Gestures | Swipe up = close. Swipe left/right = previous/next pin; past the first or last = close. **Also close on tap on the dimmed area and on the open pin** (members 50+ don't all swipe) |
| Diagnosis content | Gauge 150 px in a `--box` box + level name and icon · warning card (`warning-hand-stop`, title 18 px, text 15 px) · **How we reached this** list with `reason-*` icons (22 px) |
| Help content | **Do this now**: numbered steps (black 26 px circles, yellow numbers) · SOS box (component 8) |
| What's next content | Link rows (white, 1 px border, radius 16): icon 28 px, title (Roboto Slab 700, 16 px), subtitle 13 px, `external.svg` right · **Good to know** list. Only official channels from `tcs-official-channels.json`, never a link from the suspicious message |

## 7. Composer · `.comp`

Fixed at the bottom, white, shadow `--shadow-composer`, height 96 px (incl. home indicator area).
`[+]` round 44 px `--box` (attach photo or file) · text field `--box`, height 44, radius 22, placeholder **Describe, paste or ask…** with `composer-mic` inside on the right · send 44 px round `--tcs-yellow` with `composer-send`.
After closing a case the placeholder becomes **Write to reopen this case…**

## 8. SOS help button · `.helpbox` + `.pink`

Copy of the TCS app “Panne ou accident” button.
Disc 96–110 px, `--sos-gradient`, `--sos-shadow` (pale pink ring + soft shadow). White glyph `sos-button-glyph.svg` (two radio arcs each side: small inside, large outside, stroke 1.4). Under it: **I paid or gave my details** (16 px, 600) and **A TCS expert calls you back** (13 px muted). Box `--box`, 24 px padding above and below.
Tap → choice **I already paid** / **I gave my codes or card details** (maps to the two existing feedback types `already_paid` / `gave_codes`). Never behind a login.

## 9. Menu · `.menu`

Opens from the burger, slides in from the right under the yellow header, 86 % width, scrim `--scrim-sheet`.
Title **Menu** + `close-x`. Signed out: yellow box **Sign in with your TCS account** – “Optional. Keeps your cases and lets you call a TCS expert.”
Items (56 px rows, icon 24 px, Roboto Slab 700, 16 px): New case · My cases (lock) · Language (English) · How your data is protected · Call TCS (lock) · Technical help (lock) · Close this case. (lock) = small grey pill with `lock.svg` + “Sign in”.
Bottom box: **Your case number** `TCS-7F3K-2Q9M` (monospace 17 px) – “Anonymised before it is stored. Quote it if you call TCS.”

## 10. Bottom sheets · `.sheet`

White, radius 24 24 0 0, grab bar, title 22 px, text 15 px muted, two full-width pills: primary yellow + outline.
- **Close this case?** “We keep an anonymised copy for TCS. You can reopen it at any time by writing again.” → **Yes, close the case** / **No, keep talking**
- **Sign in to call a TCS expert** → **Sign in with TCS** / **Not now** + “Not a member? Become a TCS member”

## 11. Case closed · `.closed`

`--box` card, centred: **Case closed · 14:40** (Roboto Slab 700, 17 px), “TCS-7F3K-2Q9M · anonymised copy sent to TCS”. Writing reopens the case under the same number.

## 12. “What did you do?” (optional) · `.chips`

After closing. Multi-select chips (border 1.5 px ink, radius pill; selected = yellow fill): Deleted it · Blocked my card · Called my bank · Reported to police · I paid · Nothing yet. Note: “Anonymous. It helps TCS learn which advice works and warn other members.” Buttons **Send** / **Skip**.

## 13. Welcome (before the first message)

Assistant intro: **Received something suspicious?** (Roboto Slab 700, 22 px) + text 16 px. Suggestion chips with icons: Take a photo · Paste a message · Describe a call. No wave bar yet.

## 14. My cases (signed in) · `.contrib` + `.case`

Contribution card: dark `#1A1A1A`, radius 18, “Members warned thanks to your reports”, big number in yellow (Roboto Slab 700, 40 px) + chip **+12 this week**, mini bar chart (last bar yellow). Case rows: white, 1 px border, radius 16, kind icon (`case-sms`, `case-letter`, `phone`), title, “date · status · level”, right: number + “warned”.

## 15. Scam Meter (gauge) · `code/gauge.js`

270° arc, three segments 16 px wide with small gaps: grey `#BFC3C9` 0–30 %, yellow `#FFEB00` 30–70 %, Swiss red `#DA291C` 70–100 %. Inner ticks every 5 % (longer every 10 %). Needle: thin (3.5), square tip, stops before the ticks; round hub r 8. Percentage small, just under the hub.
“Can't judge yet”: whole arc `#D3D5D9`, ticks kept, **no needle**, large “?” in the centre, no level icon, subtitle “An expert is checking”.
Level row under the gauge: level name (Roboto Slab 700, 16 px) + level icon 28 px, centred together.

| Band | Range | Title | Icon |
|---|---|---|---|
| no_indications | 0–30 % | No indications found | `alert-no-indications.svg` (grey outline triangle) |
| suspicious | 30–70 % | Suspicious | `alert-suspicious.svg` (red filled triangle) |
| very_likely | 70–100 % | Very likely a scam | `alert-very-likely.svg` (red no-entry sign) |
| new | – | Can't judge yet | none |

The meter never says “safe”.
