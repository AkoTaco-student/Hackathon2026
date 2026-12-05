"""TCS Intelligence Desk view-model (Qt).

Snapshot and actions go over HTTPS with the tcs-desk client certificate and
signed requests; live updates arrive on the Desk event stream (Server-Sent
Events). All network and crypto work runs on worker threads; results come back
through queued Qt signals, so QML never blocks.
"""
from __future__ import annotations

import logging
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from app.backend.hub_session import DeskSession, local_time, media_module_dir
from core.config import get_settings

LOG = logging.getLogger("sentinel.bridge")
ACTIVITY_LIMIT = 40


class DeskBridge(QObject):
    connectionChanged = Signal()
    noticeChanged = Signal()
    pageChanged = Signal()
    snapshotChanged = Signal()
    selectedReportChanged = Signal()
    selectedCampaignChanged = Signal()
    evidenceChanged = Signal()
    activityChanged = Signal()
    scenarioChanged = Signal()
    traceChanged = Signal()
    analystChanged = Signal()
    themeChanged = Signal()
    # worker thread -> GUI thread
    _snapshotReady = Signal(object)
    _reportReady = Signal(object)
    _campaignReady = Signal(object)
    _evidenceReady = Signal(object)
    _analystReady = Signal(object)
    _failed = Signal(str)
    _notice = Signal(str)
    _streamEvent = Signal(object)
    _streamState = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.settings = get_settings()
        self._page = "Overview"
        self._notice_text = "Connecting to the hub…"
        self._snapshot: dict[str, Any] = {}
        self._report: dict[str, Any] = {}
        self._campaign: dict[str, Any] = {}
        self._report_id = ""
        self._campaign_id = ""
        self._evidence: dict[str, Any] = {}
        self._evidence_state = "idle"
        self._activity: list[dict] = []
        self._trace: dict[str, list[dict]] = {}
        self._analyst: dict[str, Any] = {}
        self._analyst_state = "idle"
        self._dark = False
        self._connection = {"hub": "connecting", "stream": "connecting", "last_update": "—", "error": ""}
        self._dirty = threading.Event()
        self._stop = threading.Event()
        self._pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="desk")
        self._session: DeskSession | None = None
        self._fetching = False

        self._snapshotReady.connect(self._apply_snapshot)
        self._reportReady.connect(self._apply_report)
        self._campaignReady.connect(self._apply_campaign)
        self._evidenceReady.connect(self._apply_evidence)
        self._analystReady.connect(self._apply_analyst)
        self._failed.connect(self._on_failed)
        self._notice.connect(self._set_notice)
        self._streamEvent.connect(self._on_stream_event)
        self._streamState.connect(self._on_stream_state)

        try:
            self._session = DeskSession(self.settings)
        except Exception as exc:  # identities not provisioned
            self._connection.update(hub="error", stream="offline", error=str(exc))
            self._notice_text = f"Desk identity missing: {exc}. Run: python scripts/pki.py bootstrap"
            return

        self._debounce = QTimer(self)
        self._debounce.setInterval(600)
        self._debounce.timeout.connect(self._refresh_if_dirty)
        self._debounce.start()
        self._poll = QTimer(self)
        self._poll.setInterval(max(3, self.settings.dashboard_poll_seconds) * 1000)
        self._poll.timeout.connect(self.refresh)
        self._poll.start()
        threading.Thread(target=self._stream_loop, daemon=True, name="desk-stream").start()
        self.refresh()

    # ================================================================ background work
    def _run(self, fn: Callable[[], Any], on_ok: Signal | None, error_prefix: str) -> None:
        def work() -> None:
            try:
                result = fn()
                if on_ok is not None:
                    on_ok.emit(result)
            except Exception as exc:  # noqa: BLE001
                LOG.warning("%s: %s", error_prefix, exc)
                self._failed.emit(f"{error_prefix}: {exc}")
        self._pool.submit(work)

    def _stream_loop(self) -> None:
        while not self._stop.is_set():
            try:
                for event in self._session.events(self._stop.is_set):
                    self._streamEvent.emit(event)
            except Exception as exc:  # noqa: BLE001
                LOG.info("event stream: %s", exc)
            if self._stop.is_set():
                break
            self._streamState.emit("reconnecting")
            time.sleep(2)

    @Slot(object)
    def _on_stream_event(self, event: dict) -> None:
        kind = event.get("type")
        if kind == "hello":
            self._on_stream_state("live")
            return
        if kind == "agent":
            subject, step = event.get("subject", ""), event.get("event", {})
            step = {**step, "time_label": time.strftime("%H:%M:%S"),
                    "text": step.get("detail") or (f"{step.get('tool')}({', '.join(f'{k}={v}' for k, v in (step.get('args') or {}).items())})"
                                                   if step.get("kind") == "tool_call" else f"{step.get('tool', '')} -> {step.get('chars', 0)} chars")}
            self._trace.setdefault(subject, []).append(step)
            if subject == self._campaign_id:
                self.traceChanged.emit()
            if step.get("kind") not in {"started", "completed"}:
                return
            event = {"type": "investigation", "campaign_id": subject, "status": step.get("kind")}
        self._dirty.set()
        text = {
            "report": lambda e: f"Report {e.get('report_id')} {e.get('change')}" + (f" · {e.get('band')}" if e.get("band") else ""),
            "campaign": lambda e: f"Campaign {e.get('campaign_id')} is now {e.get('level')}",
            "rescored": lambda e: f"Learning: {e.get('count')} open report(s) rescored",
            "message": lambda e: f"New message on {e.get('report_id')}",
            "rejection": lambda e: "Rejected request (see Security)",
            "investigation": lambda e: f"Investigator: {e.get('status', 'update')} on {e.get('campaign_id')}",
        }.get(kind, lambda e: kind or "update")(event)
        self._activity.insert(0, {"time_label": time.strftime("%H:%M:%S"), "type": kind, "text": text,
                                  "report_id": event.get("report_id") or "", "campaign_id": event.get("campaign_id") or "",
                                  "urgent": bool(event.get("urgent"))})
        del self._activity[ACTIVITY_LIMIT:]
        self.activityChanged.emit()

    @Slot(str)
    def _on_stream_state(self, state: str) -> None:
        self._connection["stream"] = state
        self.connectionChanged.emit()

    def _refresh_if_dirty(self) -> None:
        if self._dirty.is_set() and not self._fetching:
            self._dirty.clear()
            self.refresh()
            if self._report_id:
                self._load_report(self._report_id)
            if self._campaign_id:
                self._load_campaign(self._campaign_id)

    # ================================================================ GUI-thread appliers
    @Slot(object)
    def _apply_snapshot(self, data: dict) -> None:
        self._fetching = False
        self._snapshot = data
        self._connection.update(hub="connected", error="", last_update=local_time(data.get("generated_at")))
        if self._notice_text.startswith(("Connecting", "Hub unreachable")):
            self._notice_text = "Connected to the hub over mutual TLS as tcs-desk."
            self.noticeChanged.emit()
        self.connectionChanged.emit()
        self.snapshotChanged.emit()
        self.scenarioChanged.emit()

    @Slot(object)
    def _apply_report(self, data: dict) -> None:
        if data.get("report_id") == self._report_id:
            self._report = data
            self.selectedReportChanged.emit()

    @Slot(object)
    def _apply_campaign(self, data: dict) -> None:
        if data.get("campaign_id") == self._campaign_id:
            self._campaign = data
            self.selectedCampaignChanged.emit()

    @Slot(object)
    def _apply_analyst(self, data: dict) -> None:
        if data.get("_report_id") == self._report_id:
            self._analyst = {k: v for k, v in data.items() if k != "_report_id"}
            self._analyst_state = "ready"
            self.analystChanged.emit()

    @Slot(object)
    def _apply_evidence(self, data: dict) -> None:
        self._evidence = data
        self._evidence_state = "ready"
        self.evidenceChanged.emit()

    @Slot(str)
    def _on_failed(self, message: str) -> None:
        self._fetching = False
        if message.startswith("snapshot"):
            self._connection.update(hub="unreachable", error=message)
            self.connectionChanged.emit()
            message = f"Hub unreachable at {self.settings.desk_url} - is scripts/sentinel.sh running? ({message[:120]})"
        if message.startswith("analyst"):
            self._analyst_state = "error"
            self.analystChanged.emit()
        if message.startswith("evidence"):
            self._evidence = {"error": message.split(": ", 1)[-1]}
            self._evidence_state = "error"
            self.evidenceChanged.emit()
        self._set_notice(message)

    @Slot(str)
    def _set_notice(self, text: str) -> None:
        self._notice_text = text
        self.noticeChanged.emit()

    # ================================================================ properties
    def _part(self, key: str, default: Any) -> Any:
        return self._snapshot.get(key, default)

    @Property("QVariantMap", notify=connectionChanged)
    def connection(self):
        return self._connection

    @Property(str, notify=noticeChanged)
    def notice(self):
        return self._notice_text

    @Property(str, notify=pageChanged)
    def page(self):
        return self._page

    @Property("QVariantMap", notify=snapshotChanged)
    def queues(self):
        return self._part("queues", {"new": [], "disputed": [], "emerging": [], "confirmed": []})

    @Property("QVariantMap", notify=snapshotChanged)
    def queueCounts(self):
        return self._part("queue_counts", {})

    @Property("QVariantList", notify=snapshotChanged)
    def reports(self):
        return self._part("reports", [])

    @Property("QVariantList", notify=snapshotChanged)
    def campaigns(self):
        queues = self.queues
        return list(queues.get("emerging", [])) + list(queues.get("confirmed", [])) + list(self._part("campaigns", []))

    @Property("QVariantMap", notify=snapshotChanged)
    def metrics(self):
        return self._part("metrics", {})

    @Property("QVariantMap", notify=snapshotChanged)
    def learning(self):
        return self._part("learning", {"log": [], "rules": [], "reputation": []})

    @Property("QVariantList", notify=snapshotChanged)
    def rejections(self):
        return self._part("rejections", [])

    @Property("QVariantMap", notify=snapshotChanged)
    def pipeline(self):
        return self._part("pipeline", {})

    @Property("QVariantMap", notify=snapshotChanged)
    def channels(self):
        return self._part("channels", {"scam_types": [], "organisations": []})

    @Property("QVariantMap", notify=snapshotChanged)
    def overview(self):
        return self._part("overview", {})

    @Property("QVariantList", notify=snapshotChanged)
    def evidenceList(self):
        return self._part("evidence", [])

    @Property("QVariantList", notify=snapshotChanged)
    def events(self):
        return self._part("events", [])

    @Property("QVariantMap", notify=analystChanged)
    def analyst(self):
        return self._analyst

    @Property(str, notify=analystChanged)
    def analystState(self):
        return self._analyst_state

    @Property(bool, notify=themeChanged)
    def darkMode(self):
        return self._dark

    @Property(str, notify=selectedReportChanged)
    def selectedReportId(self):
        return self._report_id

    @Property("QVariantMap", notify=selectedReportChanged)
    def selectedReport(self):
        return self._report

    @Property(str, notify=selectedCampaignChanged)
    def selectedCampaignId(self):
        return self._campaign_id

    @Property("QVariantMap", notify=selectedCampaignChanged)
    def selectedCampaign(self):
        return self._campaign

    @Property("QVariantList", notify=traceChanged)
    def investigatorTrace(self):
        return self._trace.get(self._campaign_id, [])[-30:]

    @Property("QVariantMap", notify=evidenceChanged)
    def currentEvidence(self):
        return self._evidence

    @Property(str, notify=evidenceChanged)
    def evidenceState(self):
        return self._evidence_state

    @Property("QVariantList", notify=activityChanged)
    def activity(self):
        return self._activity

    @Property(bool, notify=scenarioChanged)
    def scenarioRunning(self):
        return bool(self._session and self._session.scenario_running())

    @Property(bool, constant=True)
    def mediaModuleAvailable(self):
        return media_module_dir(self.settings) is not None

    @Property(str, constant=True)
    def deskUrl(self):
        return self.settings.desk_url

    @Property(str, constant=True)
    def memberUrl(self):
        return self.settings.member_public_url

    # ================================================================ slots
    @Slot()
    def refresh(self) -> None:
        if not self._session or self._fetching:
            return
        self._fetching = True
        self._run(self._session.snapshot, self._snapshotReady, "snapshot")

    @Slot(str)
    def setPage(self, page: str) -> None:
        if page != self._page:
            self._page = page
            self.pageChanged.emit()

    def _load_report(self, report_id: str) -> None:
        self._run(lambda: self._session.report(report_id), self._reportReady, "report")

    def _load_campaign(self, campaign_id: str) -> None:
        self._run(lambda: self._session.campaign(campaign_id), self._campaignReady, "campaign")

    @Slot(str)
    def selectReport(self, report_id: str) -> None:
        if not self._session:
            return
        changed = report_id != self._report_id
        if changed:
            self._report_id, self._report = report_id, {}
            self._evidence, self._evidence_state = {}, "idle"
            self._analyst, self._analyst_state = {}, "idle"
            self.selectedReportChanged.emit()
            self.evidenceChanged.emit()
            self.analystChanged.emit()
        if report_id:
            self._load_report(report_id)
            if changed:
                self._run_analyst(False)

    @Slot()
    def runAnalyst(self) -> None:
        """Ask Apertus (structured facts only) for a recommendation and a draft reply."""
        self._run_analyst(True)

    def _run_analyst(self, use_ai: bool) -> None:
        """Selecting a case shows the quick rules recommendation; the ↻ button asks Apertus."""
        report_id = self._report_id
        if not report_id or not self._session:
            return
        self._analyst_state = "loading"
        self.analystChanged.emit()
        self._run(lambda: {**self._session.analyst(report_id, use_ai), "_report_id": report_id}, self._analystReady, "analyst")

    @Slot(str, result=str)
    def templateText(self, kind: str) -> str:
        from hub.analyst import reply_template
        lang = "fr" if (self._report or {}).get("language") == "fr" else "en"
        return reply_template(kind, lang)

    @Slot(bool)
    def setDarkMode(self, dark: bool) -> None:
        if dark != self._dark:
            self._dark = dark
            self.themeChanged.emit()

    @Slot(str)
    def selectCampaign(self, campaign_id: str) -> None:
        if not self._session:
            return
        if campaign_id != self._campaign_id:
            self._campaign_id, self._campaign = campaign_id, {}
            self.selectedCampaignChanged.emit()
            self.traceChanged.emit()
        if campaign_id:
            self._load_campaign(campaign_id)

    @Slot(str, int, str, str, str, str)
    def review(self, verdict: str, risk: int, scam_type: str, brand: str, note: str, reply: str) -> None:
        report_id = self._report_id
        if not report_id:
            return

        def work() -> dict:
            result = self._session.review(report_id, verdict, risk if risk >= 0 else None, scam_type or None, brand or None,
                                          note or None, reply or None)
            learned = ", ".join(result.get("learned", [])[:3]) or "nothing new"
            self._notice.emit(f"Review saved: {verdict} → {result['assessment']['risk_percent']}%. Learned: {learned}. "
                              f"{len(result.get('rescored', []))} open report(s) rescored; the member was notified.")
            return self._session.report(report_id)
        self._run(work, self._reportReady, "review")
        self._dirty.set()

    @Slot(str)
    def reply(self, text: str) -> None:
        report_id = self._report_id
        if not report_id or not text.strip():
            return

        def work() -> dict:
            self._session.reply(report_id, text.strip())
            self._notice.emit("Reply sent - encrypted to the member's browser key.")
            return self._session.report(report_id)
        self._run(work, self._reportReady, "reply")

    @Slot(str, str, str)
    def decideCampaign(self, campaign_id: str, decision: str, note: str) -> None:
        def work() -> dict:
            result = self._session.campaign_decision(campaign_id, decision, note or None)
            self._notice.emit(f"Campaign {campaign_id} {result['level']}: {result['members_alerted']} member(s) alerted, "
                              f"{len(result['rescored'])} report(s) rescored.")
            return self._session.campaign(campaign_id)
        self._run(work, self._campaignReady, "campaign decision")
        self._dirty.set()

    @Slot(str)
    def investigate(self, campaign_id: str) -> None:
        self._trace[campaign_id] = []
        self.traceChanged.emit()

        def work() -> None:
            result = self._session.investigate(campaign_id)
            self._notice.emit("Campaign Investigator started (Apertus)." if result.get("started")
                              else "The Campaign Investigator needs the local Apertus model server (scripts/sentinel.sh model); the rules engine keeps working without it.")
        self._run(work, None, "investigate")

    @Slot()
    def openEvidence(self) -> None:
        report_id = self._report_id
        if not report_id or not self._session:
            return
        self._evidence_state = "loading"
        self._evidence = {}
        self.evidenceChanged.emit()
        expected = (self._report or {}).get("evidence") or {}
        self._run(lambda: self._session.fetch_evidence(report_id, expected), self._evidenceReady, "evidence")

    @Slot(float, bool)
    def startScenario(self, speed: float, auto_expert: bool) -> None:
        if self._session:
            self._set_notice(self._session.start_scenario(speed, auto_expert))
            self.scenarioChanged.emit()

    @Slot()
    def stopScenario(self) -> None:
        if self._session:
            self._session.stop_scenario()
            self._set_notice("Scenario stopped.")
            self.scenarioChanged.emit()

    @Slot()
    def openMemberApp(self) -> None:
        webbrowser.open(self.settings.member_public_url)

    @Slot()
    def shutdown(self) -> None:
        self._stop.set()
        if self._session:
            self._session.purge_cache()   # decrypted evidence never outlives the Desk session
        self._pool.shutdown(wait=False, cancel_futures=True)
