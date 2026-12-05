import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// Campaigns: reports linked by shared indicators (IBAN, domain, phone…) or the same lure.
// Confirming one marks its indicators as scam, alerts every member who reported it and
// rescores open reports; the next member with the same indicator gets "Very likely" at once.
Item {
    id: page
    property string filter: "emerging"
    readonly property var camp: bridge.selectedCampaign || ({})
    readonly property var inv: camp.investigation || null
    readonly property var invResult: inv ? (inv.result || {}) : ({})
    readonly property var listItems: {
        const q = bridge.queues || {}
        if (filter === "emerging") return q.emerging || []
        if (filter === "confirmed") return q.confirmed || []
        return (bridge.campaigns || []).filter(c => c.level === "single" || c.level === "rejected")
    }
    function pickFirst() {
        if (!bridge.selectedCampaignId && page.listItems.length > 0)
            bridge.selectCampaign(page.listItems[0].campaign_id)
    }
    Component.onCompleted: pickFirst()
    onListItemsChanged: pickFirst()

    RowLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 14

        Panel {
            Layout.preferredWidth: 380
            Layout.fillHeight: true
            title: "Campaigns"
            subtitle: "Emerging = 2+ similar reports, waiting for an expert"
            ColumnLayout {
                anchors.fill: parent
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Repeater {
                        model: [
                            {key: "emerging", label: "Emerging", count: (bridge.queueCounts || {}).emerging || 0},
                            {key: "confirmed", label: "Confirmed", count: (bridge.queueCounts || {}).confirmed || 0},
                            {key: "other", label: "Single / rejected", count: (bridge.campaigns || []).filter(c => c.level === "single" || c.level === "rejected").length}
                        ]
                        delegate: Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 30
                            radius: 6
                            color: page.filter === modelData.key ? Theme.tcsYellow : "transparent"
                            border.color: page.filter === modelData.key ? Theme.tcsYellow : Theme.border
                            Text { anchors.centerIn: parent; text: modelData.label + "  " + modelData.count; color: page.filter === modelData.key ? Theme.onYellow : Theme.muted; font.pixelSize: 13; font.weight: Font.DemiBold }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: page.filter = modelData.key }
                        }
                    }
                }
                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    ListView {
                        id: campaignList
                        anchors.fill: parent
                        clip: true
                        spacing: 4
                        model: page.listItems
                        delegate: CampaignRow {
                            width: campaignList.width
                            item: modelData
                            selected: bridge.selectedCampaignId === modelData.campaign_id
                            onPicked: function(campaignId) { bridge.selectCampaign(campaignId) }
                        }
                    }
                    Text {
                        anchors.centerIn: parent
                        visible: campaignList.count === 0
                        width: parent.width - 30
                        wrapMode: Text.WordWrap
                        horizontalAlignment: Text.AlignHCenter
                        color: Theme.faint; font.pixelSize: 13
                        text: "No campaigns in this list yet."
                    }
                }
            }
        }

        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: page.camp.title || "No campaign selected"
            subtitle: page.camp.campaign_id ? (page.camp.campaign_id + " · first seen " + (page.camp.first_seen_label || "") + " · last " + (page.camp.last_seen_label || "")) : ""
            headerExtras: [
                StatusBadge { visible: !!page.camp.level; label: page.camp.level || ""; tone: Theme.levelTone(page.camp.level) }
            ]
            ScrollView {
                id: campScroll
                anchors.fill: parent
                clip: true
                contentWidth: availableWidth
                visible: !!page.camp.campaign_id
                ColumnLayout {
                    width: campScroll.availableWidth
                    spacing: 12
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        Repeater {
                            model: [
                                {label: "Reports", value: page.camp.report_count || 0},
                                {label: "Members", value: page.camp.member_count || 0},
                                {label: "Languages", value: (page.camp.languages || []).join(" ").toUpperCase() || "—"},
                                {label: "Channels", value: (page.camp.channels || []).join(", ") || "—"},
                                {label: "Members warned", value: page.camp.members_warned || 0}
                            ]
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                implicitHeight: 58
                                radius: 7; color: Theme.panelSoft; border.color: Theme.borderSoft
                                Column {
                                    anchors.centerIn: parent
                                    spacing: 3
                                    Text { anchors.horizontalCenter: parent.horizontalCenter; text: String(modelData.value); color: Theme.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                    Text { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.label; color: Theme.faint; font.pixelSize: 12 }
                                }
                            }
                        }
                    }
                    SectionLabel { text: "SHARED INDICATORS (CONFIRMING MARKS THEM AS SCAM FOR EVERY FUTURE REPORT)" }
                    Flow {
                        Layout.fillWidth: true
                        spacing: 5
                        Repeater {
                            model: page.camp.indicator_keys || []
                            delegate: Rectangle {
                                radius: 4; height: 22; width: keyText.implicitWidth + 14
                                color: Theme.riskMidBg; border.color: Theme.tcsYellow
                                Text { id: keyText; anchors.centerIn: parent; text: modelData; color: Theme.amber; font.pixelSize: 12; font.family: Theme.mono }
                            }
                        }
                    }
                    Text { visible: !!page.camp.lure; text: "Lure: " + (page.camp.lure || "").replace("|", " impersonating "); color: Theme.muted; font.pixelSize: 13 }
                    SectionLabel { text: "REPORTS" }
                    Repeater {
                        model: page.camp.reports || []
                        delegate: ReportRow {
                            Layout.fillWidth: true
                            item: modelData
                            onPicked: function(reportId) { bridge.selectReport(reportId); bridge.setPage("Cases") }
                        }
                    }
                    SectionLabel { text: "HISTORY" }
                    Repeater {
                        model: page.camp.history || []
                        delegate: Text { text: (modelData.at_label || "") + "  " + modelData.event + (modelData.by ? " by " + modelData.by : "") + (modelData.reports ? " (" + modelData.reports + " reports)" : ""); color: Theme.muted; font.pixelSize: 13; font.family: Theme.mono }
                    }
                }
            }
        }

        ColumnLayout {
            Layout.preferredWidth: 400
            Layout.fillHeight: true
            spacing: 14

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 210
                title: "Decision"
                subtitle: "Confirm: alert the reporters, mark indicators, rescore. Reject: mark them genuine."
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    TextField { id: decisionNote; Layout.fillWidth: true; placeholderText: "Note (shown in the learning log)"; font.pixelSize: 13 }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        ActionButton {
                            Layout.fillWidth: true
                            text: "Confirm campaign & alert members"
                            accent: Theme.red
                            enabled: !!page.camp.campaign_id && page.camp.level !== "confirmed"
                            onClicked: { bridge.decideCampaign(page.camp.campaign_id, "confirm", decisionNote.text); decisionNote.text = "" }
                        }
                        ActionButton {
                            text: "Reject"
                            accent: Theme.green
                            enabled: !!page.camp.campaign_id && page.camp.level !== "rejected"
                            onClicked: { bridge.decideCampaign(page.camp.campaign_id, "reject", decisionNote.text); decisionNote.text = "" }
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        color: Theme.faint; font.pixelSize: 12
                        text: page.camp.decided_by ? ("Decided by " + page.camp.decided_by + " at " + (page.camp.decided_at_label || "") + (page.camp.note ? ": " + page.camp.note : "")) : "Not decided yet."
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "Campaign Investigator (Apertus)"
                subtitle: (bridge.pipeline.ai || {}).configured ? ("model " + ((bridge.pipeline.ai || {}).model || "")) : "AI not configured: rules + community engine only"
                headerExtras: [
                    ActionButton { text: "Investigate"; accent: Theme.cyan; enabled: !!page.camp.campaign_id && !!(bridge.pipeline.ai || {}).configured; onClicked: bridge.investigate(page.camp.campaign_id) }
                ]
                ScrollView {
                    id: invScroll
                    anchors.fill: parent
                    clip: true
                    contentWidth: availableWidth
                    ColumnLayout {
                        width: invScroll.availableWidth
                        spacing: 7
                        Text {
                            visible: !page.inv
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            color: Theme.muted; font.pixelSize: 13
                            text: (bridge.pipeline.ai || {}).configured
                                  ? "The investigator runs automatically when a campaign becomes Emerging. It queries reports, indicators and the learning log with tools, then recommends confirm / reject / watch. You decide."
                                  : "Start the Apertus model server (scripts/sentinel.sh model) to enable the investigator. Every other feature works without it."
                        }
                        RowLayout {
                            visible: !!page.inv
                            StatusBadge { label: page.inv ? page.inv.status : ""; tone: page.inv && page.inv.status === "completed" ? "green" : "red" }
                            StatusBadge { visible: !!page.invResult.recommendation; label: "recommends " + (page.invResult.recommendation || ""); tone: page.invResult.recommendation === "confirm" ? "red" : page.invResult.recommendation === "reject" ? "green" : "amber" }
                            StatusBadge { visible: page.invResult.confidence !== undefined; label: "confidence " + Math.round((page.invResult.confidence || 0) * 100) + "%"; tone: "cyan" }
                        }
                        Text { visible: !!page.invResult.headline; text: page.invResult.headline || ""; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        Text { visible: !!page.invResult.summary; text: page.invResult.summary || ""; color: Theme.muted; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        Repeater { model: page.invResult.evidence_for || []; delegate: Text { text: "+ " + modelData; color: Theme.red; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true } }
                        Repeater { model: page.invResult.evidence_against || []; delegate: Text { text: "− " + modelData; color: Theme.green; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true } }
                        Text { visible: !!page.invResult.member_warning; text: "Proposed member warning: " + (page.invResult.member_warning || ""); color: Theme.amber; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        Text { visible: !!page.invResult.error; text: "Error: " + (page.invResult.error || ""); color: Theme.red; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        SectionLabel { visible: bridge.investigatorTrace.length > 0 || (page.inv && (page.inv.steps || []).length > 0); text: "AGENT TRACE" }
                        Repeater {
                            model: bridge.investigatorTrace.length > 0 ? bridge.investigatorTrace : (page.inv ? (page.inv.steps || []) : [])
                            delegate: Text {
                                Layout.fillWidth: true
                                wrapMode: Text.WrapAnywhere
                                color: modelData.kind === "tool_call" ? Theme.cyan : modelData.kind === "completed" ? Theme.green : Theme.faint
                                font.pixelSize: 12; font.family: Theme.mono
                                text: (modelData.time_label || modelData.at_label || "") + " " + modelData.kind + "  " + (modelData.text || modelData.detail || modelData.tool || "")
                            }
                        }
                    }
                }
            }
        }
    }
}
