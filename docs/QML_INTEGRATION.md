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
