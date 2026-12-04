# TCS Intelligence Desk: bridge contract

`app/backend/live_bridge.py` (`DeskBridge`) is the QML context property `bridge`. All network and crypto work runs on worker threads, and results arrive through queued signals.

**Properties**

| Property | Content |
|---|---|
| `connection` | `{hub, stream, last_update, error}` |
| `notice`, `page` | Status line text and the current page |
| `queues` | `{new, disputed, emerging, confirmed}` |
| `queueCounts`, `reports`, `campaigns` | Queue sizes, report rows, campaign rows |
| `metrics`, `learning`, `rejections`, `pipeline`, `channels` | Snapshot sections |
| `selectedReportId`, `selectedReport` | Full report detail |
| `selectedCampaignId`, `selectedCampaign` | Campaign view, including the investigation |
| `investigatorTrace` | Live agent steps for the selected campaign |
| `currentEvidence`, `evidenceState` | Decrypted image (`path`, `url`, `verification[]`) and `idle` / `loading` / `ready` / `error` |
| `activity` | Live event feed |
| `scenarioRunning`, `mediaModuleAvailable`, `deskUrl`, `memberUrl` | Status flags and URLs |

**Slots**

| Slot | Effect |
|---|---|
| `refresh()`, `setPage(name)` | Reload the snapshot; switch page |
| `selectReport(id)`, `selectCampaign(id)` | Load a report or campaign detail |
| `review(verdict, risk, scamType, brand, note, reply)` | Record an expert review. `risk = -1` keeps the engine score |
| `reply(text)` | Send a reply to the member |
| `decideCampaign(id, "confirm"\|"reject", note)` | Confirm or reject a campaign |
| `investigate(id)` | Run the Campaign Investigator |
| `openEvidence()` | Download, verify and decrypt the selected report's image with the `tcs-desk` key |
| `startScenario(speed, autoExpert)`, `stopScenario()` | Control the demo scenario |
| `openMemberApp()`, `shutdown()` | Open the member app; shut down (wipes the decrypted-evidence cache) |

The Qt-free part, `app/backend/hub_session.py` (`DeskSession`), can be used from scripts and tests.


## v4 additions (design handoff)

New bridge properties:

| Property | Type | Content |
|---|---|---|
| `overview` | map | `reports_hour`, `reports_prev_hour`, `reports_delta`, `waiting_expert`, `urgent`, `paid`, `emerging`, `confirmed`, `members_warned`, `corrections_week`, `agreement_last_100`, `reviews_counted`, `member_actions[] {action,label,count}`, `member_actions_total`, `languages[] {language,count}`, `graph {campaigns[] {campaign_id,title,level,report_count,cases[] {report_id,band}}, singles[]}`, `incoming[]` (report rows) |
| `evidenceList` | list | `{report_id, case_id, filename, size_bytes, sha256, created_at, expires_at, codec, recipient, band}` |
| `events` | list | audit log `{at, actor, action, case_id, report_id, detail}` |
| `analyst` / `analystState` | map / str | `{recommendation: scam\|legit\|unsure, confidence, rationale, source: ai\|rules, model, template, draft_reply, trace[] {step, detail}}`; state idle / loading / ready / error |
| `darkMode` | bool | bound to `Theme.dark` in `Main.qml` |

`queues` gains `expert`, `disputed_cases`, `all` (sorted by triage). Every report row gains `case_id`, `member_actions[]`, `version`, `display_status` (Urgent · paid / Urgent / Expert / Open / Closed), `needs_expert`, `disputed`, `paid`, `tags[]` (URGENT, CAN'T JUDGE, DISPUTED), `triage {score, level: HIGH|MEDIUM|LOW, parts[] {key,label,value,weight,points}}`, `campaign_level`, `campaign_title`, `campaign_reports`. `selectedReport` also has `versions[]`, `member_online`, `last_message_at`, `analyst`.

New slots: `runAnalyst()` (also runs automatically when a case is selected), `templateText(kind) → str` (paid / scam / legit / unsure, EN or FR after the message language), `setDarkMode(bool)`.

Pages and their `bridge.page` names: Overview, Cases, Event stream, Campaigns, Learning, Evidence, Security ("Desk queue" is still accepted and shows Cases).

Fonts: `app/qml/assets/fonts/*.woff2` (copied from `design/assets/fonts`). Qt loads WOFF2 only when built with brotli support; otherwise `Theme.slab` / `Theme.sans` fall back to Georgia / the system sans. For guaranteed fonts, add the TTF versions of Roboto Slab and Nunito Sans to the same folder and point the `FontLoader`s at them.
