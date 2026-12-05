import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// Cases (design desk-02): queue (Expert / Disputed / All, sorted by triage) | case detail + review | AI analyst + evidence.
Item {
    id: page
    property string tab: "expert"
    property string verdict: ""
    property bool setRisk: false
    readonly property var q: bridge.queues || {}
    readonly property var list: page.tab === "expert" ? (q.expert || []) : page.tab === "disputed" ? (q.disputed_cases || []) : (q.all || [])
    readonly property var rep: bridge.selectedReport || {}
    readonly property var tri: page.rep.triage || ({parts: []})
    readonly property var ai: bridge.analyst || {}
    readonly property var aiInfo: (page.rep.assessment || {}).ai || {}
    readonly property var aiNote: page.rep.ai || {}
    readonly property var img: page.rep.image || null

    property string lastReportId: ""
    Connections {
        target: bridge
        function onSelectedReportChanged() {
            if (bridge.selectedReportId === page.lastReportId) return
            page.lastReportId = bridge.selectedReportId
            page.verdict = ""; page.setRisk = false; noteField.text = ""; replyField.text = ""
        }
    }
    Component.onCompleted: if (!bridge.selectedReportId && page.list.length) bridge.selectReport(page.list[0].report_id)

    RowLayout {
        anchors.fill: parent
        anchors.margins: 18; anchors.leftMargin: 24; anchors.rightMargin: 24
        spacing: 16

        // ---------------------------------------------------------------- queue
        ColumnLayout {
            Layout.preferredWidth: 310; Layout.maximumWidth: 310; Layout.fillWidth: false
            Layout.fillHeight: true
            spacing: 8
            RowLayout {
                spacing: 6
                Repeater {
                    model: [{key: "expert", label: "Expert " + (page.q.expert || []).length},
                            {key: "disputed", label: "Disputed " + (page.q.disputed_cases || []).length},
                            {key: "all", label: "All " + (page.q.all || []).length}]
                    delegate: Rectangle {
                        readonly property bool on: page.tab === modelData.key
                        implicitWidth: tabText.implicitWidth + 22; implicitHeight: 28; radius: 14
                        color: on ? Theme.tcsYellow : "transparent"
                        border.width: 1.5; border.color: on ? Theme.tcsYellow : Theme.border
                        Text { id: tabText; anchors.centerIn: parent; text: modelData.label; color: parent.on ? Theme.onYellow : Theme.text; font.family: Theme.slab; font.pixelSize: 12; font.weight: Font.Bold }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: page.tab = modelData.key }
                    }
                }
            }
            Text { text: "Sorted by triage priority (not a probability)"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12 }
            ListView {
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true; spacing: 8
                model: page.list
                delegate: CaseCard {
                    width: ListView.view.width
                    item: modelData
                    selected: modelData.report_id === bridge.selectedReportId
                    onPicked: (id) => bridge.selectReport(id)
                }
                Text {
                    anchors.centerIn: parent; width: parent.width - 20; visible: !page.list.length
                    horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                    text: page.tab === "expert" ? "No case is waiting for an expert." : "Nothing here."
                    color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13
                }
            }
        }

        // ---------------------------------------------------------------- case detail
        Panel {
            Layout.fillWidth: true; Layout.fillHeight: true
            padding: 18
            ScrollView {
                anchors.fill: parent
                contentWidth: availableWidth
                clip: true
                visible: !!page.rep.report_id
                ColumnLayout {
                    width: parent.width
                    spacing: 10

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Text { text: (page.rep.scam_type_label || "Unknown pattern") + (page.rep.brand_name ? " · " + page.rep.brand_name : ""); color: Theme.text; font.family: Theme.slab; font.pixelSize: 22; font.weight: Font.Bold; elide: Text.ElideRight; Layout.fillWidth: true }
                        Repeater { model: page.rep.tags || []; delegate: StatusBadge { label: modelData; tone: modelData === "URGENT" ? "red" : modelData === "DISPUTED" ? "yellow" : "grey" } }
                    }
                    Text {
                        Layout.fillWidth: true; wrapMode: Text.WordWrap
                        text: page.rep.case_id + " · opened " + Theme.clock(page.rep.created_at) + " · last message " + Theme.ago(page.rep.last_message_at)
                              + " · member " + (page.rep.member_online ? "online" : "signed out") + " · " + Theme.label(page.rep.channel) + " · " + String(page.rep.language || "?").toUpperCase()
                        color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13
                    }

                    // priority
                    Rectangle {
                        Layout.fillWidth: true
                        radius: 12; color: Theme.panelSoft
                        implicitHeight: prioCol.implicitHeight + 24
                        ColumnLayout {
                            id: prioCol
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 12
                            spacing: 4
                            RowLayout {
                                spacing: 10
                                Text { text: (page.tri.score || 0) + "/100"; color: Theme.text; font.family: Theme.slab; font.pixelSize: 26; font.weight: Font.Bold }
                                Text { text: "priority (triage score, not a probability)"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13; Layout.fillWidth: true }
                                StatusBadge { label: page.tri.level || "LOW"; tone: Theme.triageTone(page.tri.level) }
                            }
                            SectionLabel { text: "Why this priority"; Layout.topMargin: 4 }
                            Repeater {
                                model: page.tri.parts || []
                                delegate: HBar {
                                    Layout.fillWidth: true
                                    labelWidth: 210; barHeight: 8
                                    label: modelData.label
                                    value: modelData.value
                                    valueText: "+" + modelData.points
                                    barColor: modelData.key === "harm" && modelData.value > 0 ? Theme.red : Theme.text
                                }
                            }
                        }
                    }

                    // diagnosis
                    SectionLabel { text: "Diagnosis history" }
                    Flow {
                        Layout.fillWidth: true; spacing: 8
                        Repeater {
                            model: page.rep.versions || []
                            delegate: Rectangle {
                                readonly property bool cur: index === (page.rep.versions || []).length - 1
                                implicitWidth: vText.implicitWidth + 20; implicitHeight: 34; radius: 10
                                color: "transparent"; border.width: cur ? 2 : 1; border.color: cur ? Theme.tcsYellow : Theme.border
                                Text {
                                    id: vText; anchors.centerIn: parent
                                    text: "v" + modelData.version + "  " + Theme.bandShort(modelData.band) + (modelData.band === "new" ? "" : " " + modelData.risk + "%") + " · " + modelData.by + " " + Theme.clock(modelData.at)
                                    color: Theme.text; font.family: Theme.sans; font.pixelSize: 12
                                }
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 14
                        RiskMeter {
                            Layout.preferredWidth: 170; Layout.preferredHeight: 104
                            riskPercent: page.rep.risk_percent || 0; band: page.rep.band || "new"; needle: page.rep.show_needle !== false
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 3
                            Text { text: (page.rep.band_title || "") + " · " + Math.round((page.rep.reliability || 0) * 100) + "% sure"; color: Theme.text; font.family: Theme.slab; font.pixelSize: 16; font.weight: Font.Bold }
                            Repeater {
                                model: ((page.rep.assessment || {}).reasons || []).slice(0, 3)
                                delegate: Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "• " + modelData.text; color: Theme.text; font.family: Theme.sans; font.pixelSize: 13 }
                            }
                            Text {
                                visible: !!page.img
                                Layout.fillWidth: true; wrapMode: Text.WordWrap
                                text: page.img ? ("Image reader: " + Theme.label(page.img.doc_type) + (page.img.rotation ? " · rotated " + page.img.rotation + "°" : "") + (page.img.flattened ? " · flattened" : "")
                                                  + " · OCR " + (page.img.ocr_confidence === null || page.img.ocr_confidence === undefined ? "—" : Math.round(page.img.ocr_confidence) + "%")
                                                  + ((page.img.repairs || []).length ? " · " + page.img.repairs.length + " repair(s)" : "") + " · the AI reads the extracted text, never the picture") : ""
                                color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12
                            }
                        }
                    }

                    // where the AI made its risk assessment, and what the rules did with it
                    Rectangle {
                        Layout.fillWidth: true
                        radius: 12; color: Theme.purpleBg; border.color: Theme.purple; border.width: 1.5
                        implicitHeight: aiCol.implicitHeight + 20
                        ColumnLayout {
                            id: aiCol
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10
                            spacing: 3
                            RowLayout {
                                spacing: 8
                                Text { text: "Engine decision"; color: Theme.purple; font.family: Theme.slab; font.pixelSize: 14; font.weight: Font.Bold }
                                StatusBadge {
                                    label: page.aiNote.used ? (page.aiInfo.used ? (page.aiNote.label || "Apertus fine-tune") + " decided first" : "AI not used") : "AI off · rules only"
                                    tone: page.aiNote.used && page.aiInfo.used ? "ai" : "grey"
                                }
                            }
                            Text {
                                Layout.fillWidth: true; wrapMode: Text.WordWrap
                                visible: !!page.aiNote.used
                                text: "1  Apertus: " + page.aiNote.risk_percent + "% · " + (page.aiNote.verdict || "") + (page.aiNote.p_scam !== null && page.aiNote.p_scam !== undefined ? " (P(scam) " + Math.round(page.aiNote.p_scam * 100) + "% from its token probabilities)" : "")
                                      + " · " + Math.round((page.aiNote.confidence || 0) * 100) + "% sure" + (page.aiNote.latency_ms ? " · " + (page.aiNote.latency_ms / 1000).toFixed(1) + " s" : "")
                                color: Theme.text; font.family: Theme.sans; font.pixelSize: 13
                            }
                            Text {
                                Layout.fillWidth: true; wrapMode: Text.WordWrap
                                visible: !!page.aiNote.used && (page.aiNote.tactics || []).length > 0
                                text: "    noticed: " + (page.aiNote.tactics || []).join(", ") + (page.aiNote.rationale ? " — “" + page.aiNote.rationale + "”" : "")
                                color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12
                            }
                            Text {
                                Layout.fillWidth: true; wrapMode: Text.WordWrap
                                text: (page.aiNote.used ? "2  " : "") + "Rules: " + ((page.rep.assessment || {}).rules_percent || 0) + "%"
                                      + (page.aiInfo.used ? " · hard-evidence floor " + Math.round(page.aiInfo.floor || 0) + "% · ceiling " + Math.round(page.aiInfo.ceiling || 99) + "%" : "")
                                color: Theme.text; font.family: Theme.sans; font.pixelSize: 13
                            }
                            Text {
                                Layout.fillWidth: true; wrapMode: Text.WordWrap
                                text: (page.aiNote.used ? "3  " : "") + "Member sees: " + Theme.riskText(page.rep) + " " + (page.rep.band_title || "") + " — "
                                      + (!page.aiNote.used ? (page.aiNote.off === "scenario" ? "AI skipped for scenario reports (AI_ON_SCENARIO=false)" : page.aiNote.off === "offline" ? "model server offline" : page.aiNote.off === "error" ? "model error: " + (page.aiNote.error || "") : "AI disabled")
                                         : page.aiInfo.ignored ? "AI ignored (" + page.aiInfo.ignored + ")"
                                         : page.aiInfo.bounded_by === "floor" ? "rules raised the AI's score (hard evidence)"
                                         : page.aiInfo.bounded_by === "ceiling" ? "rules capped the AI's score (genuine evidence)"
                                         : "the AI's score, within the rules' bounds")
                                color: Theme.purple; font.family: Theme.sans; font.pixelSize: 13; font.weight: Font.DemiBold
                            }
                        }
                    }

                    // member actions
                    SectionLabel { text: "What the member did" }
                    Flow {
                        Layout.fillWidth: true; spacing: 6
                        Repeater {
                            model: page.rep.member_actions || []
                            delegate: StatusBadge { label: Theme.label(modelData); tone: modelData === "paid" || modelData === "gave_details" ? "red" : "outline" }
                        }
                        Text { visible: !(page.rep.member_actions || []).length; text: "No answer yet"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13 }
                    }

                    // shared indicators
                    SectionLabel { text: "Shared indicators" }
                    GridLayout {
                        Layout.fillWidth: true; columns: 2; columnSpacing: 12; rowSpacing: 4
                        Repeater {
                            model: (page.rep.indicators || []).concat(page.rep.campaign ? [{type: "campaign", value: (page.rep.campaign.title || page.rep.campaign.campaign_id) + " · " + page.rep.campaign.report_count + " reports"}] : [])
                            delegate: Item {
                                Layout.columnSpan: 2; Layout.fillWidth: true; implicitHeight: 22
                                RowLayout {
                                    anchors.fill: parent
                                    Text { text: String(modelData.type).toUpperCase(); color: Theme.muted; font.family: Theme.sans; font.pixelSize: 11; font.weight: Font.Bold; Layout.preferredWidth: 90 }
                                    Text { text: modelData.value; color: Theme.text; font.family: Theme.mono; font.pixelSize: 12; elide: Text.ElideMiddle; Layout.fillWidth: true }
                                }
                            }
                        }
                    }

                    // conversation
                    SectionLabel { text: "Conversation (personal data masked)" }
                    Repeater {
                        model: page.rep.messages || []
                        delegate: Item {
                            Layout.fillWidth: true
                            implicitHeight: bubble.height + 2
                            readonly property bool mine: modelData.role === "member"
                            Rectangle {
                                id: bubble
                                anchors.right: parent.mine ? parent.right : undefined
                                anchors.left: parent.mine ? undefined : parent.left
                                width: Math.min(parent.width * 0.85, msg.implicitWidth + 22)
                                height: msg.implicitHeight + 14
                                radius: 12
                                color: parent.mine ? Theme.text : modelData.role === "expert" ? Theme.riskMidBg : Theme.panelSoft
                                Text {
                                    id: msg
                                    x: 11; y: 7; width: Math.min(page.width * 0.4, implicitWidth)
                                    wrapMode: Text.WordWrap
                                    color: parent.parent.mine ? Theme.panel : Theme.text
                                    font.family: Theme.sans; font.pixelSize: 13
                                    text: (modelData.role === "member" ? "" : Theme.label(modelData.role) + (modelData.source ? " · " + modelData.source : "") + ": ")
                                          + (modelData.text || (modelData.kind === "emergency_plan" ? "Emergency plan sent: " + ((modelData.plan || {}).title || "")
                                             : modelData.kind === "campaign_match" ? "Campaign match notice" : modelData.kind === "action_recorded" ? "Member answered: " + Theme.label(modelData.action)
                                             : modelData.kind === "diagnosis_card" ? ("Diagnosis card v" + modelData.version + ": " + (modelData.band_title || "") + (modelData.show_needle === false ? "" : " " + modelData.risk_percent + "%") + " · " + (modelData.headline || ""))
                                             : modelData.kind === "help_card" ? ("Help card v" + modelData.version + " (" + Theme.label(modelData.action) + ")")
                                             : modelData.kind === "next_card" ? ("Next-steps card v" + modelData.version)
                                             : modelData.kind === "case_closed" ? "Member closed the case"
                                             : modelData.kind === "case_reopened" ? "Member reopened the case" : (modelData.kind || "")))
                                }
                            }
                        }
                    }

                    // review
                    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border; Layout.topMargin: 6 }
                    Text { text: "Expert review"; color: Theme.text; font.family: Theme.slab; font.pixelSize: 17; font.weight: Font.Bold }
                    Text {
                        visible: !!page.rep.expert; Layout.fillWidth: true; wrapMode: Text.WordWrap
                        text: page.rep.expert ? ("Reviewed by " + page.rep.expert.by + ": " + page.rep.expert.verdict + ", " + page.rep.expert.risk_percent + "%" + (page.rep.expert.note ? " — " + page.rep.expert.note : "")) : ""
                        color: Theme.green; font.family: Theme.sans; font.pixelSize: 13
                    }
                    Flow {
                        Layout.fillWidth: true; spacing: 8
                        ActionButton { text: "Scam"; kind: page.verdict === "scam" ? "danger" : "outline"; onClicked: page.verdict = "scam" }
                        ActionButton { text: "Genuine"; kind: page.verdict === "legit" ? "ok" : "outline"; onClicked: page.verdict = "legit" }
                        ActionButton { text: "Unsure"; kind: page.verdict === "unsure" ? "primary" : "outline"; onClicked: page.verdict = "unsure" }
                        ActionButton { text: page.setRisk ? "Risk " + Math.round(riskSlider.value) + "%" : "Set risk…"; onClicked: page.setRisk = !page.setRisk }
                    }
                    Slider { id: riskSlider; visible: page.setRisk; Layout.fillWidth: true; from: 0; to: 99; value: page.rep.risk_percent || 50 }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 8
                        ComboBox {
                            id: typeBox; Layout.fillWidth: true; textRole: "label"; valueRole: "id"
                            model: [{id: "", label: "Scam type: keep " + (page.rep.scam_type_label || "—")}].concat((bridge.channels || {}).scam_types || [])
                        }
                        ComboBox {
                            id: brandBox; Layout.fillWidth: true; textRole: "name"; valueRole: "id"
                            model: [{id: "", name: "Organisation: keep " + (page.rep.brand_name || "none")}].concat((bridge.channels || {}).organisations || [])
                        }
                    }
                    TextField { id: noteField; Layout.fillWidth: true; placeholderText: "Internal note (why) – never sent to the member"; font.family: Theme.sans; font.pixelSize: 13 }
                    RowLayout {
                        spacing: 6
                        Text { text: "Template:"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13 }
                        Repeater {
                            model: [["Paid", "paid"], ["Scam", "scam"], ["Genuine", "legit"], ["Unsure", "unsure"]]
                            delegate: ActionButton { compact: true; text: modelData[0]; onClicked: replyField.text = bridge.templateText(modelData[1]) }
                        }
                        ActionButton { compact: true; kind: "ai"; text: "AI draft"; enabled: !!page.ai.draft_reply; onClicked: replyField.text = page.ai.draft_reply }
                    }
                    TextArea {
                        id: replyField
                        Layout.fillWidth: true; Layout.preferredHeight: 86
                        wrapMode: TextEdit.Wrap
                        placeholderText: "Reply to the member (encrypted to their browser key)"
                        font.family: Theme.sans; font.pixelSize: 13; color: Theme.text
                        background: Rectangle { radius: 10; color: Theme.panelSoft; border.color: Theme.border }
                    }
                    RowLayout {
                        spacing: 8
                        ActionButton {
                            text: "Save review & notify member"; kind: "primary"; enabled: page.verdict !== ""
                            onClicked: bridge.review(page.verdict, page.setRisk ? Math.round(riskSlider.value) : -1, typeBox.currentValue || "", brandBox.currentValue || "",
                                                     noteField.text, replyField.text)
                        }
                        ActionButton { text: "Reply only"; enabled: replyField.text.trim() !== ""; onClicked: { bridge.reply(replyField.text); replyField.text = "" } }
                    }
                    Item { Layout.preferredHeight: 8 }
                }
            }
            Text { anchors.centerIn: parent; visible: !page.rep.report_id; text: "Select a case in the queue."; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 14 }
        }

        // ---------------------------------------------------------------- AI analyst + evidence
        ColumnLayout {
            Layout.preferredWidth: 340; Layout.maximumWidth: 340; Layout.fillWidth: false
            Layout.fillHeight: true
            spacing: 16
            Panel {
                Layout.fillWidth: true; Layout.fillHeight: true
                title: "AI analyst (Apertus)"
                subtitle: "Reads the case facts, never the member's identity"
                headerExtras: ActionButton { compact: true; kind: "ai"; text: "↻"; enabled: !!page.rep.report_id; onClicked: bridge.runAnalyst() }
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    Text {
                        visible: bridge.analystState !== "ready"
                        text: bridge.analystState === "loading" ? "Analysing the case facts…" : bridge.analystState === "error" ? "The analyst is unavailable; the rules engine keeps working." : "Select a case."
                        color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true
                    }
                    Rectangle {
                        visible: bridge.analystState === "ready"
                        Layout.fillWidth: true
                        radius: 12; color: Theme.purpleBg; border.color: Theme.purple; border.width: 1.5
                        implicitHeight: recoCol.implicitHeight + 20
                        ColumnLayout {
                            id: recoCol
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10
                            spacing: 4
                            Text {
                                text: "Recommends: " + (page.ai.recommendation === "legit" ? "Genuine" : Theme.label(page.ai.recommendation)) + " · " + Math.round((page.ai.confidence || 0) * 100) + "% confident"
                                color: Theme.purple; font.family: Theme.slab; font.pixelSize: 14; font.weight: Font.Bold
                            }
                            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: page.ai.rationale || ""; color: Theme.text; font.family: Theme.sans; font.pixelSize: 13 }
                            Text { text: page.ai.source === "ai" ? ("model " + (page.ai.model || "Apertus")) : "rules recommendation · press ↻ to ask Apertus"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 11 }
                        }
                    }
                    SectionLabel { visible: bridge.analystState === "ready"; text: "Agent trace" }
                    ListView {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true
                        model: bridge.analystState === "ready" ? (page.ai.trace || []) : []
                        delegate: Rectangle {
                            width: ListView.view.width; height: traceText.implicitHeight + 10; color: "transparent"
                            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.borderSoft }
                            RowLayout {
                                anchors.fill: parent
                                Text { text: modelData.step; color: Theme.muted; font.family: Theme.mono; font.pixelSize: 11; Layout.preferredWidth: 80; Layout.alignment: Qt.AlignTop }
                                Text { id: traceText; text: modelData.detail; color: Theme.text; font.family: Theme.sans; font.pixelSize: 12; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            }
                        }
                    }
                }
            }
            Panel {
                Layout.fillWidth: true; Layout.preferredHeight: 330
                title: "Evidence"
                subtitle: page.rep.evidence ? ("WebP " + Theme.kb(page.rep.evidence.size_bytes) + " · metadata removed · sha256 " + String(page.rep.evidence.sha256 || "").slice(0, 10) + "…")
                                            : "No image stored (no consent or expired)"
                EvidenceViewer { anchors.fill: parent; reportEvidence: page.rep.evidence || null }
            }
        }
    }
}
