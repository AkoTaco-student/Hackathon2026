import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// Overview (design desk-01): KPIs, correlated activity, what members were told, member actions,
// incoming member cases, reports per minute, case inspector.
Item {
    id: page
    readonly property var ov: bridge.overview || {}
    readonly property var m: bridge.metrics || {}
    readonly property var sel: bridge.selectedReport || {}

    function openCase(reportId) { bridge.selectReport(reportId); bridge.setPage("Cases") }

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: parent.width
            spacing: 16
            Item { Layout.preferredHeight: 2 }

            // KPIs -------------------------------------------------------------------
            GridLayout {
                Layout.fillWidth: true; Layout.leftMargin: 24; Layout.rightMargin: 24
                columns: 6; columnSpacing: 12
                KpiCard {
                    Layout.fillWidth: true
                    title: "Member cases (1 h)"; value: String(page.ov.reports_hour || 0)
                    detail: (page.ov.reports_delta >= 0 ? "+" : "") + (page.ov.reports_delta || 0) + " vs previous hour"
                }
                KpiCard {
                    Layout.fillWidth: true
                    title: "Waiting for an expert"; value: String(page.ov.waiting_expert || 0)
                    urgent: (page.ov.urgent || 0) > 0
                    chip: (page.ov.urgent || 0) > 0 ? (page.ov.urgent + " URGENT") : ""
                    detail: (page.ov.paid || 0) > 0 ? (page.ov.paid + (page.ov.paid === 1 ? " member already paid" : " members already paid")) : "no member reported a payment"
                }
                KpiCard {
                    Layout.fillWidth: true
                    title: "Campaigns"; value: (page.ov.emerging || 0) + " / " + (page.ov.confirmed || 0)
                    detail: "emerging / confirmed"
                }
                KpiCard {
                    Layout.fillWidth: true
                    title: "Members warned by the community"; value: String(page.ov.members_warned || 0)
                    detail: "alerts from confirmed campaigns"
                }
                KpiCard {
                    Layout.fillWidth: true
                    title: "Expert corrections (this week)"; value: String(page.ov.corrections_week || 0)
                    detail: (page.m.learned_rules || 0) + " learned rules active"
                }
                KpiCard {
                    Layout.fillWidth: true
                    title: "Engine–expert agreement"
                    value: page.ov.agreement_last_100 === null || page.ov.agreement_last_100 === undefined ? "—" : page.ov.agreement_last_100 + "%"
                    detail: "last " + (page.ov.reviews_counted || 0) + " reviews (max 100)"
                }
            }

            // Graph + bands / actions -------------------------------------------------------
            RowLayout {
                Layout.fillWidth: true; Layout.leftMargin: 24; Layout.rightMargin: 24
                spacing: 16
                Panel {
                    Layout.fillWidth: true; Layout.preferredHeight: 340
                    title: "Correlated activity"
                    subtitle: "Campaigns (yellow = emerging, red = confirmed) with their cases; single cases on the right"
                    ActivityGraph {
                        anchors.fill: parent
                        graph: page.ov.graph || ({campaigns: [], singles: []})
                        onPickedCampaign: (id) => { bridge.selectCampaign(id); bridge.setPage("Campaigns") }
                        onPickedCase: (id) => page.openCase(id)
                    }
                }
                ColumnLayout {
                    Layout.preferredWidth: 420; Layout.maximumWidth: 420; Layout.fillWidth: false; Layout.preferredHeight: 340
                    spacing: 16
                    Panel {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        title: "What members were told"
                        subtitle: "Languages seen: " + ((page.ov.languages || []).map(l => String(l.language).toUpperCase() + " " + l.count).join(" · ") || "—")
                        BandBars { anchors.left: parent.left; anchors.right: parent.right; bands: page.m.bands || ({}) }
                    }
                    Panel {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        title: "Member actions after advice"
                        subtitle: "Optional “What did you do?” step · " + (page.ov.member_actions_total || 0) + " case(s) answered"
                        ColumnLayout {
                            anchors.left: parent.left; anchors.right: parent.right
                            spacing: 2
                            Repeater {
                                model: (page.ov.member_actions || []).filter(a => a.action !== "gave_details" && a.action !== "clicked_link")
                                delegate: HBar {
                                    Layout.fillWidth: true
                                    barHeight: 8
                                    label: modelData.label
                                    value: modelData.count
                                    maximum: Math.max(1, ...(page.ov.member_actions || []).map(a => a.count))
                                    barColor: modelData.action === "paid" ? Theme.red : Theme.text
                                }
                            }
                        }
                    }
                }
            }

            // Incoming + minute bars / inspector -----------------------------------------------------
            RowLayout {
                Layout.fillWidth: true; Layout.leftMargin: 24; Layout.rightMargin: 24
                Layout.bottomMargin: 20
                spacing: 16
                Panel {
                    Layout.fillWidth: true; Layout.preferredHeight: 520
                    title: "Incoming member cases"
                    subtitle: "Newest first · yellow bar = part of a campaign · click a row to inspect"
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 0
                        RowLayout {
                            Layout.fillWidth: true; Layout.bottomMargin: 4
                            Repeater {
                                model: [["CASE", 150], ["CHANNEL", 90], ["LANG", 50], ["ENGINE SAYS", 0], ["STATUS", 120], ["TIME", 60]]
                                delegate: Text {
                                    text: modelData[0]; color: Theme.faint; font.family: Theme.sans; font.pixelSize: 11; font.weight: Font.Bold
                                    Layout.preferredWidth: modelData[1]; Layout.fillWidth: modelData[1] === 0
                                }
                            }
                        }
                        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
                        ListView {
                            Layout.fillWidth: true; Layout.fillHeight: true
                            clip: true
                            model: page.ov.incoming || []
                            delegate: Rectangle {
                                width: ListView.view.width; height: 40
                                readonly property bool selected: modelData.report_id === bridge.selectedReportId
                                color: selected ? Theme.panelSoft : "transparent"
                                Rectangle { width: 3; height: parent.height; color: Theme.tcsYellow; visible: parent.selected || (!!modelData.campaign_id && modelData.campaign_level !== "single") }
                                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.borderSoft }
                                RowLayout {
                                    anchors.fill: parent; anchors.leftMargin: 8
                                    Text { text: modelData.case_id; color: Theme.text; font.family: Theme.mono; font.pixelSize: 12; font.weight: Font.Bold; Layout.preferredWidth: 150 }
                                    Text { text: Theme.label(modelData.channel); color: Theme.text; font.family: Theme.sans; font.pixelSize: 13; Layout.preferredWidth: 90 }
                                    Text { text: String(modelData.language || "?").toUpperCase(); color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13; Layout.preferredWidth: 50 }
                                    RowLayout {
                                        Layout.fillWidth: true; spacing: 6
                                        StatusBadge { label: Theme.bandShort(modelData.band); tone: modelData.band === "new" ? "grey" : Theme.bandTone(modelData.band) }
                                        Text { text: Theme.riskText(modelData); color: Theme.text; font.family: Theme.sans; font.pixelSize: 13; font.weight: Font.Bold }
                                    }
                                    Item {
                                        Layout.preferredWidth: 120; Layout.preferredHeight: 20
                                        StatusBadge { anchors.verticalCenter: parent.verticalCenter; label: modelData.display_status; tone: Theme.statusTone(modelData.display_status) }
                                    }
                                    Text { text: Theme.clock(modelData.created_at); color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13; Layout.preferredWidth: 60 }
                                }
                                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: bridge.selectReport(modelData.report_id); onDoubleClicked: page.openCase(modelData.report_id) }
                            }
                        }
                    }
                }
                ColumnLayout {
                    Layout.preferredWidth: 420; Layout.maximumWidth: 420; Layout.fillWidth: false; Layout.preferredHeight: 520
                    spacing: 16
                    Panel {
                        Layout.fillWidth: true; Layout.preferredHeight: 210; Layout.minimumHeight: 210
                        title: "Reports per minute"
                        subtitle: "Last 60 minutes"
                        MinuteBars { anchors.left: parent.left; anchors.right: parent.right; values: page.m.volume_per_minute || [] }
                    }
                    Panel {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        title: "Case inspector"
                        headerExtras: ActionButton { visible: !!page.sel.report_id; text: "Open case"; kind: "primary"; compact: true; onClicked: bridge.setPage("Cases") }
                        ColumnLayout {
                            anchors.fill: parent
                            spacing: 6
                            visible: !!page.sel.report_id
                            Text { text: page.sel.case_id || ""; color: Theme.text; font.family: Theme.mono; font.pixelSize: 15; font.weight: Font.Bold }
                            SectionLabel { text: "Diagnosis" }
                            RowLayout {
                                spacing: 6
                                StatusBadge { label: Theme.bandShort(page.sel.band); tone: page.sel.band === "new" ? "grey" : Theme.bandTone(page.sel.band) }
                                Text { text: Theme.riskText(page.sel) + " · " + Math.round((page.sel.reliability || 0) * 100) + "% sure · v" + (page.sel.version || 1); color: Theme.text; font.family: Theme.sans; font.pixelSize: 13 }
                            }
                            SectionLabel { text: "Shared indicators" }
                            Text {
                                Layout.fillWidth: true; wrapMode: Text.WrapAnywhere; maximumLineCount: 3; elide: Text.ElideRight
                                text: (page.sel.indicators || []).map(i => i.type.toUpperCase() + " " + i.value).join("\n") || "—"
                                color: Theme.text; font.family: Theme.mono; font.pixelSize: 12
                            }
                            SectionLabel { text: "Sanitised summary" }
                            Text {
                                Layout.fillWidth: true; Layout.fillHeight: true; wrapMode: Text.WordWrap; elide: Text.ElideRight
                                text: page.sel.summary || "—"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13
                            }
                        }
                        Text { anchors.centerIn: parent; visible: !page.sel.report_id; text: "Select a case in the table."; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13 }
                    }
                }
            }
        }
    }
}
