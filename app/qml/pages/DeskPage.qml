import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// Expert work queue: NEW ("Can't judge yet"), disputed / urgent, all reports.
// Center: what the member sent and why the engine decided. Right: image + review.
Item {
    id: page
    property string queue: "new"
    readonly property var rep: bridge.selectedReport || ({})
    readonly property var assess: rep.assessment || ({})
    readonly property var queueItems: queue === "all" ? bridge.reports : ((bridge.queues || {})[queue] || [])
    property string verdict: ""
    property bool setRisk: false

    function pickFirst() {
        if (!bridge.selectedReportId && page.queueItems.length > 0)
            bridge.selectReport(page.queueItems[0].report_id)
    }
    Component.onCompleted: pickFirst()
    onQueueItemsChanged: pickFirst()

    property string lastReportId: ""
    Connections {
        target: bridge
        function onSelectedReportChanged() {
            if (bridge.selectedReportId === page.lastReportId) return
            page.lastReportId = bridge.selectedReportId
            page.verdict = ""; page.setRisk = false; noteField.text = ""; replyField.text = ""
        }
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 14

        // ---------------------------------------------------------------- queue list
        Panel {
            Layout.preferredWidth: 360
            Layout.fillHeight: true
            title: "Expert queue"
            subtitle: "Reports the engine could not judge, or members disputed"
            ColumnLayout {
                anchors.fill: parent
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Repeater {
                        model: [
                            {key: "new", label: "Can't judge", count: (bridge.queueCounts || {}).new || 0},
                            {key: "disputed", label: "Disputed", count: (bridge.queueCounts || {}).disputed || 0},
                            {key: "all", label: "All", count: (bridge.reports || []).length}
                        ]
                        delegate: Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 30
                            radius: 6
                            color: page.queue === modelData.key ? "#1b3550" : "#0d1929"
                            border.color: page.queue === modelData.key ? "#2f6487" : Theme.borderSoft
                            Text { anchors.centerIn: parent; text: modelData.label + "  " + modelData.count; color: page.queue === modelData.key ? Theme.text : Theme.muted; font.pixelSize: 10; font.weight: Font.DemiBold }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: page.queue = modelData.key }
                        }
                    }
                }
                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    ListView {
                        id: queueList
                        anchors.fill: parent
                        clip: true
                        spacing: 4
                        model: page.queueItems
                        delegate: ReportRow {
                            width: queueList.width
                            item: modelData
                            selected: bridge.selectedReportId === modelData.report_id
                            onPicked: function(reportId) { bridge.selectReport(reportId) }
                        }
                    }
                    Text {
                        anchors.centerIn: parent
                        visible: queueList.count === 0
                        width: parent.width - 30
                        wrapMode: Text.WordWrap
                        horizontalAlignment: Text.AlignHCenter
                        color: Theme.faint
                        font.pixelSize: 10
                        text: page.queue === "new" ? "Nothing waiting. Unknown patterns land here with no needle on the member's meter."
                            : page.queue === "disputed" ? "No disputes. Members can press 'This analysis seems wrong', 'I already paid' or 'I gave my codes'."
                            : "No reports yet. Start the scenario on the Overview page or open the member app."
                    }
                }
            }
        }

        // ---------------------------------------------------------------- report detail
        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: page.rep.report_id ? ("Report " + page.rep.report_id) : "No report selected"
            subtitle: page.rep.report_id ? (page.rep.created_at_label + " · " + Theme.label(page.rep.channel) + " · language " + (page.rep.language || "?")
                       + " · " + Theme.label(page.rep.status) + (page.rep.processing_ms ? " · analysed in " + page.rep.processing_ms + " ms" : "")) : ""
            ScrollView {
                id: detailScroll
                anchors.fill: parent
                clip: true
                contentWidth: availableWidth
                visible: !!page.rep.report_id

                ColumnLayout {
                    width: detailScroll.availableWidth
                    spacing: 12

                    // verdict row
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 16
                        RiskMeter {
                            Layout.preferredWidth: 180
                            Layout.preferredHeight: 112
                            riskPercent: page.assess.risk_percent || 0
                            band: page.assess.band || "new"
                            needle: page.assess.show_needle !== false
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 5
                            RowLayout {
                                spacing: 6
                                Text { text: page.assess.band_title || ""; color: Theme.bandColor(page.assess.band); font.pixelSize: 18; font.weight: Font.DemiBold }
                                StatusBadge { label: page.assess.source === "expert" ? "expert" : "engine"; tone: page.assess.source === "expert" ? "green" : "blue" }
                                StatusBadge { visible: page.assess.band !== "new"; label: "reliability " + Math.round((page.assess.reliability || 0) * 100) + "%"; tone: "cyan" }
                            }
                            Text { text: (page.rep.scam_type_label || "") + (page.rep.brand_name ? " · impersonates " + page.rep.brand_name : ""); color: Theme.muted; font.pixelSize: 11 }
                            Repeater {
                                model: page.assess.reasons || []
                                delegate: Text { text: "• " + modelData.text; color: Theme.text; font.pixelSize: 11; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            }
                            Text { text: "Member was told: " + ((page.assess.action || {}).text || ""); color: Theme.faint; font.pixelSize: 9; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                    }

                    // member feedback
                    Rectangle {
                        Layout.fillWidth: true
                        visible: (page.rep.feedback || []).length > 0
                        implicitHeight: fbCol.implicitHeight + 16
                        radius: 6; color: "#2a1820"; border.color: "#6b2a33"
                        ColumnLayout {
                            id: fbCol
                            anchors.fill: parent; anchors.margins: 8
                            spacing: 3
                            Repeater {
                                model: page.rep.feedback || []
                                delegate: Text {
                                    text: "Member: " + (modelData.kind === "wrong_assessment" ? "this analysis seems wrong" : modelData.kind === "already_paid" ? "I ALREADY PAID" : "I GAVE MY CODES / CARD")
                                          + (modelData.note ? " — " + modelData.note : "")
                                    color: modelData.kind === "wrong_assessment" ? Theme.amber : Theme.red; font.pixelSize: 11; font.weight: Font.DemiBold
                                    wrapMode: Text.WordWrap; Layout.fillWidth: true
                                }
                            }
                        }
                    }

                    SectionLabel { text: "WHAT THE MEMBER SENT (PERSONAL DATA MASKED BEFORE ANALYSIS)" }
                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: sentCol.implicitHeight + 18
                        radius: 6; color: Theme.panelSoft; border.color: Theme.borderSoft
                        ColumnLayout {
                            id: sentCol
                            anchors.fill: parent; anchors.margins: 9
                            spacing: 6
                            Text { visible: !!page.rep.text; text: page.rep.text || ""; color: Theme.text; font.pixelSize: 11; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            Text { visible: !!page.rep.link; text: "Link: " + (page.rep.link || ""); color: Theme.cyan; font.pixelSize: 10; font.family: Theme.mono; wrapMode: Text.WrapAnywhere; Layout.fillWidth: true }
                            Text { visible: !!page.rep.ocr_text; text: "Text read from the image (OCR):\n" + (page.rep.ocr_text || ""); color: Theme.muted; font.pixelSize: 10; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            Repeater {
                                model: page.rep.qr || []
                                delegate: Text {
                                    Layout.fillWidth: true
                                    wrapMode: Text.WrapAnywhere
                                    color: Theme.amber; font.pixelSize: 10; font.family: Theme.mono
                                    text: modelData.kind === "swiss_qr_bill"
                                          ? ("Swiss QR-bill → " + modelData.bill.creditor.name + ", " + modelData.bill.iban + (modelData.bill.qr_iban ? " (QR-IBAN)" : "") + ", " + (modelData.bill.amount === null ? "no amount" : modelData.bill.currency + " " + modelData.bill.amount))
                                          : ("QR code → " + (modelData.payload || ""))
                                }
                            }
                            Text {
                                visible: !!page.rep.image
                                text: page.rep.image ? ("Image: " + (page.rep.image.mode || "") + " " + (page.rep.image.codec || "") + " " + page.rep.image.width + "×" + page.rep.image.height + ", "
                                       + Math.round((page.rep.image.bytes || 0) / 1024) + " KB (original " + Math.round(((page.rep.image.original || {}).bytes || 0) / 1024) + " KB) · classifier: "
                                       + ((page.rep.image.classifier || {}).reason || "?") + " · encoder " + (page.rep.image.encoder || "?") + " · " + (page.rep.image.masked_regions || 0) + " region(s) masked for AI") : ""
                                color: Theme.faint; font.pixelSize: 9; wrapMode: Text.WordWrap; Layout.fillWidth: true
                            }
                            Text {
                                text: "Masked: " + (((page.rep.privacy || {}).text_redactions || []).join(", ") || "nothing needed") + " · " + ((page.rep.privacy || {}).analysis_copy || "")
                                color: Theme.faint; font.pixelSize: 9; wrapMode: Text.WordWrap; Layout.fillWidth: true
                            }
                        }
                    }

                    SectionLabel { text: "WHY THE ENGINE DECIDED (AI FIRST, BOUNDED BY RULE EVIDENCE)" }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        font.pixelSize: 10
                        color: (page.assess.ai || {}).used ? Theme.cyan : Theme.muted
                        text: {
                            const ai = page.assess.ai || {}
                            if (ai.risk_percent === undefined) return "Rules only (no AI estimate): " + (page.assess.rules_percent || page.assess.risk_percent) + "%"
                            if (!ai.used) return "AI estimate " + ai.risk_percent + "% ignored (" + (ai.ignored || "") + "); rules " + ai.rules_percent + "%"
                            return "AI estimate " + ai.risk_percent + "% (confidence " + Math.round(ai.confidence * 100) + "%) · rules " + ai.rules_percent
                                   + "% · floor " + ai.floor + "% · ceiling " + ai.ceiling + "%" + (ai.bounded_by ? " · held at the " + ai.bounded_by : "")
                                   + (ai.disagreement >= 45 ? " · large disagreement" : "")
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        visible: !!page.rep.image && !!page.rep.image.doc_type
                        wrapMode: Text.WordWrap
                        font.pixelSize: 9
                        color: Theme.faint
                        text: page.rep.image ? ("Image reader: " + (page.rep.image.doc_type || "") + (page.rep.image.rotation ? ", rotated " + page.rep.image.rotation + "°" : "")
                              + (page.rep.image.flattened ? ", page flattened" : "") + ", OCR confidence " + (page.rep.image.ocr_confidence === null || page.rep.image.ocr_confidence === undefined ? "—" : page.rep.image.ocr_confidence + "%")
                              + (page.rep.image.sender ? ", sender \"" + page.rep.image.sender + "\"" : "")
                              + ((page.rep.image.repairs || []).length ? ", repaired: " + page.rep.image.repairs.join("; ") : "")
                              + (page.rep.image.image_sent_to_ai === false ? ", image not sent to AI (text only)" : "")) : ""
                    }
                    Repeater {
                        model: page.assess.contributions || []
                        delegate: RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Text { text: modelData.key; color: Theme.text; font.pixelSize: 10; font.family: Theme.mono; Layout.preferredWidth: 190; elide: Text.ElideRight }
                            Rectangle {
                                Layout.preferredWidth: 110; Layout.preferredHeight: 8; radius: 2; color: "#0b1626"
                                Rectangle { width: parent.width * (modelData.strength || 0); height: parent.height; radius: 2; color: modelData.source === "community" ? Theme.purple : modelData.source === "expert" ? Theme.tcsYellow : modelData.source === "ai" ? Theme.cyan : Theme.amber }
                            }
                            Text { text: Math.round((modelData.strength || 0) * 100) + "%"; color: Theme.muted; font.pixelSize: 9; Layout.preferredWidth: 32 }
                            StatusBadge { label: modelData.source || "rules"; tone: modelData.source === "community" ? "blue" : modelData.source === "ai" ? "cyan" : "amber" }
                            Text { text: modelData.evidence || ""; color: Theme.faint; font.pixelSize: 9; elide: Text.ElideRight; Layout.fillWidth: true }
                        }
                    }
                    Repeater {
                        model: page.assess.dampers || []
                        delegate: Text { text: "↓ damper: " + modelData.name + " ×" + modelData.factor; color: Theme.green; font.pixelSize: 10; font.family: Theme.mono }
                    }

                    SectionLabel { text: "COMMUNITY & CAMPAIGN" }
                    Flow {
                        Layout.fillWidth: true
                        spacing: 5
                        Repeater {
                            model: page.rep.indicators || []
                            delegate: Rectangle {
                                radius: 4; height: 22; width: indText.implicitWidth + 14
                                color: "#11233a"; border.color: "#26486a"
                                Text { id: indText; anchors.centerIn: parent; text: modelData.type + ": " + modelData.value; color: Theme.text; font.pixelSize: 9; font.family: Theme.mono }
                            }
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        color: Theme.muted; font.pixelSize: 10
                        text: {
                            const c = page.rep.community || {}
                            const parts = []
                            if ((c.known_scam_indicators || []).length) parts.push("Known scam indicators: " + c.known_scam_indicators.map(i => i.type + " " + i.value).join(", "))
                            if ((c.legit_indicators || []).length) parts.push("Known genuine: " + c.legit_indicators.map(i => i.type + " " + i.value).join(", "))
                            if ((c.learned_rules || []).length) parts.push("Learned rule(s): " + c.learned_rules.map(r => r.pattern + " → " + r.label).join(", "))
                            if (page.rep.campaign) parts.push("Campaign: " + page.rep.campaign.title + " (" + page.rep.campaign.level + ", " + page.rep.campaign.report_count + " reports)")
                            return parts.length ? parts.join("\n") : "First sighting: nothing in common with earlier reports."
                        }
                    }
                    ActionButton {
                        visible: !!page.rep.campaign
                        text: "Open campaign →"
                        accent: Theme.amber
                        onClicked: { bridge.selectCampaign(page.rep.campaign.campaign_id); bridge.setPage("Campaigns") }
                    }

                    SectionLabel { text: "SCORE HISTORY" }
                    Repeater {
                        model: page.rep.engine_history || []
                        delegate: Text {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            color: modelData.by === "engine" ? Theme.muted : modelData.by === "rescore" ? Theme.purple : Theme.green
                            font.pixelSize: 10; font.family: Theme.mono
                            text: (modelData.at_label || "") + "  " + modelData.by + "  "
                                  + (modelData.before ? (modelData.before.risk + "% " + modelData.before.band + " → ") : "")
                                  + (modelData.final ? (modelData.final.risk + "% " + modelData.final.band) : "")
                                  + (modelData.reason ? "  (" + modelData.reason + ")" : "")
                        }
                    }

                    SectionLabel { text: "CONVERSATION WITH THE MEMBER (ENCRYPTED TO THEIR BROWSER KEY)" }
                    Repeater {
                        model: page.rep.messages || []
                        delegate: Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: msgText.implicitHeight + 14
                            radius: 6
                            color: modelData.role === "expert" ? "#2b2810" : modelData.role === "member" ? "#10233a" : "#0d1929"
                            border.color: modelData.role === "expert" ? "#6b5a16" : Theme.borderSoft
                            Text {
                                id: msgText
                                anchors.fill: parent; anchors.margins: 7
                                wrapMode: Text.WordWrap
                                color: Theme.text; font.pixelSize: 10
                                text: "[" + modelData.role + (modelData.source ? " · " + modelData.source : "") + "]  "
                                      + (modelData.text || (modelData.kind === "emergency_plan" ? "Emergency plan sent: " + ((modelData.plan || {}).title || "")
                                                           : modelData.kind === "campaign_match" ? "Campaign match notice" : (modelData.kind || "")))
                            }
                        }
                    }
                    Item { Layout.preferredHeight: 8 }
                }
            }
        }

        // ---------------------------------------------------------------- evidence + review
        ColumnLayout {
            Layout.preferredWidth: 390
            Layout.fillHeight: true
            spacing: 14

            EvidenceViewer {
                Layout.fillWidth: true
                Layout.preferredHeight: 300
                reportEvidence: page.rep.evidence || null
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "Expert review"
                subtitle: "Your verdict updates indicators and rules, rescoring open reports"
                enabled: !!page.rep.report_id
                ScrollView {
                    id: reviewScroll
                    anchors.fill: parent
                    clip: true
                    contentWidth: availableWidth
                    ColumnLayout {
                        width: reviewScroll.availableWidth
                        spacing: 8
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Repeater {
                                model: [{key: "scam", label: "Scam", accent: Theme.red}, {key: "legit", label: "Genuine", accent: Theme.green}, {key: "unsure", label: "Unsure", accent: Theme.blue}]
                                delegate: Rectangle {
                                    Layout.fillWidth: true
                                    implicitHeight: 32
                                    radius: 6
                                    color: page.verdict === modelData.key ? Qt.darker(modelData.accent, 2.2) : "#0d1929"
                                    border.color: page.verdict === modelData.key ? modelData.accent : Theme.borderSoft
                                    Text { anchors.centerIn: parent; text: modelData.label; color: page.verdict === modelData.key ? modelData.accent : Theme.muted; font.pixelSize: 11; font.weight: Font.DemiBold }
                                    MouseArea {
                                        anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            page.verdict = modelData.key
                                            if (!page.setRisk) riskSlider.value = modelData.key === "scam" ? 92 : modelData.key === "legit" ? 10 : (page.assess.risk_percent || 50)
                                        }
                                    }
                                }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            CheckBox { id: riskCheck; checked: page.setRisk; onToggled: page.setRisk = checked; text: "Set risk"; palette.windowText: Theme.muted }
                            Slider { id: riskSlider; Layout.fillWidth: true; from: 3; to: 99; stepSize: 1; value: 50; enabled: page.setRisk }
                            Text { text: Math.round(riskSlider.value) + "%"; color: page.setRisk ? Theme.text : Theme.faint; font.pixelSize: 12; font.weight: Font.Bold; Layout.preferredWidth: 38 }
                        }
                        Text { text: "Scam type"; color: Theme.faint; font.pixelSize: 9 }
                        ComboBox {
                            id: typeBox
                            Layout.fillWidth: true
                            textRole: "label"
                            valueRole: "id"
                            model: [{id: "", label: "keep: " + (page.rep.scam_type_label || "—")}].concat((bridge.channels || {}).scam_types || [])
                        }
                        Text { text: "Impersonated organisation"; color: Theme.faint; font.pixelSize: 9 }
                        ComboBox {
                            id: brandBox
                            Layout.fillWidth: true
                            textRole: "name"
                            valueRole: "id"
                            model: [{id: "", name: "keep: " + (page.rep.brand_name || "none")}].concat((bridge.channels || {}).organisations || [])
                        }
                        TextField { id: noteField; Layout.fillWidth: true; placeholderText: "Internal note (why)"; font.pixelSize: 11 }
                        Text { text: "Reply to the member (optional, encrypted to their browser)"; color: Theme.faint; font.pixelSize: 9 }
                        RowLayout {
                            spacing: 4
                            Repeater {
                                model: [
                                    {label: "Scam", text: "This is a scam. Don't click, pay or reply, and block the sender. Thank you: your report already protects other members."},
                                    {label: "Genuine", text: "We checked: this message comes from the real sender. If you still have doubts, contact them through their official website or phone number."},
                                    {label: "Paid", text: "Call your bank now on the number on your card to stop the payment, keep all messages and file a police report. We are here if you need help."}
                                ]
                                delegate: ActionButton { text: modelData.label; accent: Theme.faint; onClicked: replyField.text = modelData.text }
                            }
                        }
                        TextArea {
                            id: replyField
                            Layout.fillWidth: true
                            Layout.preferredHeight: 84
                            wrapMode: TextEdit.Wrap
                            font.pixelSize: 11
                            placeholderText: "Write in the member's language (" + (page.rep.language || "en") + ")"
                            background: Rectangle { color: "#0b1626"; radius: 5; border.color: Theme.borderSoft }
                            color: Theme.text
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            ActionButton {
                                Layout.fillWidth: true
                                text: "Save review & notify member"
                                accent: Theme.tcsYellow
                                enabled: page.verdict !== ""
                                onClicked: bridge.review(page.verdict, page.setRisk ? Math.round(riskSlider.value) : -1, typeBox.currentValue || "", brandBox.currentValue || "",
                                                         noteField.text, replyField.text)
                            }
                            ActionButton {
                                text: "Reply only"
                                accent: Theme.cyan
                                enabled: replyField.text.length > 0
                                onClicked: { bridge.reply(replyField.text); replyField.text = "" }
                            }
                        }
                        Text {
                            visible: !!page.rep.expert
                            text: page.rep.expert ? ("Reviewed by " + page.rep.expert.by + ": " + page.rep.expert.verdict + ", " + page.rep.expert.risk_percent + "%" + (page.rep.expert.note ? " — " + page.rep.expert.note : "")) : ""
                            color: Theme.green; font.pixelSize: 10; wrapMode: Text.WordWrap; Layout.fillWidth: true
                        }
                    }
                }
            }
        }
    }
}
