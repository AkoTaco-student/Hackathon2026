import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// TCS Intelligence Desk overview: volume, what members were told, the community loop
// (members warned), the expert loop (corrections, learned rules) and the live activity feed.
Item {
    id: page
    readonly property var m: bridge.metrics || ({})
    readonly property var emergingList: (bridge.queues || {}).emerging || []

    ScrollView {
        id: overviewScroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth

        ColumnLayout {
            width: overviewScroll.availableWidth
            spacing: 14

            Item { Layout.preferredHeight: 4 }

            GridLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 18; Layout.rightMargin: 18
                columns: 6
                columnSpacing: 12
                MetricCard { Layout.fillWidth: true; Layout.preferredHeight: 104; title: "Member reports (1 h)"; value: String(page.m.reports_hour || 0); delta: (page.m.reports_total || 0) + " total"; glyph: "✉"; accent: Theme.cyan; chartValues: (page.m.series || {}).reports || [] }
                MetricCard { Layout.fillWidth: true; Layout.preferredHeight: 104; title: "Waiting for an expert"; value: String((page.m.new_queue || 0) + (page.m.disputed || 0)); delta: (page.m.new_queue || 0) + " can't judge · " + (page.m.disputed || 0) + " disputed"; subtitle: (page.m.urgent || 0) > 0 ? (page.m.urgent + " URGENT (paid / gave codes)") : ""; glyph: "?"; accent: (page.m.urgent || 0) > 0 ? Theme.red : Theme.amber }
                MetricCard { Layout.fillWidth: true; Layout.preferredHeight: 104; title: "Campaigns"; value: String((page.m.emerging || 0) + (page.m.confirmed || 0)); delta: (page.m.emerging || 0) + " emerging · " + (page.m.confirmed || 0) + " confirmed"; glyph: "⌁"; accent: Theme.amber }
                MetricCard { Layout.fillWidth: true; Layout.preferredHeight: 104; title: "Members warned by the community"; value: String(page.m.members_warned || 0); delta: (page.m.known_indicators || 0) + " indicators with a verdict"; glyph: "⚑"; accent: Theme.green }
                MetricCard { Layout.fillWidth: true; Layout.preferredHeight: 104; title: "Expert corrections"; value: String(page.m.corrections || 0); delta: (page.m.learned_rules || 0) + " learned rule(s) active"; glyph: "✎"; accent: Theme.tcsYellow }
                MetricCard { Layout.fillWidth: true; Layout.preferredHeight: 104; title: "Engine–expert agreement"; value: page.m.engine_expert_agreement === null || page.m.engine_expert_agreement === undefined ? "—" : page.m.engine_expert_agreement + "%"; delta: "same side as the expert verdict"; glyph: "≈"; accent: Theme.purple }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 18; Layout.rightMargin: 18
                spacing: 14

                Panel {
                    Layout.preferredWidth: 420
                    Layout.preferredHeight: 250
                    title: "What members were told"
                    subtitle: "Risk level bands · the meter never says 'safe'"
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 10
                        BandBars { Layout.fillWidth: true; bands: page.m.bands || ({}) }
                        Text { text: "Languages seen: " + ((page.m.languages || []).join(" · ").toUpperCase() || "—"); color: Theme.muted; font.pixelSize: 10 }
                        Item { Layout.fillHeight: true }
                    }
                }

                Panel {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 250
                    title: "Reports per minute (last hour)"
                    SignalChart { anchors.fill: parent; values: page.m.volume_per_minute || [] }
                }

                Panel {
                    Layout.preferredWidth: 380
                    Layout.preferredHeight: 250
                    title: "Demo scenario"
                    subtitle: "30 synthetic member reports (FR/DE/IT/EN) through the real member API"
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 8
                        RowLayout {
                            spacing: 8
                            CheckBox { id: autoExpert; text: "Runner also plays the expert"; checked: false; palette.windowText: Theme.muted }
                        }
                        RowLayout {
                            spacing: 8
                            ActionButton { text: "▶ Start ×1"; accent: Theme.green; enabled: !bridge.scenarioRunning; onClicked: bridge.startScenario(1.0, autoExpert.checked) }
                            ActionButton { text: "▶ ×3"; accent: Theme.green; enabled: !bridge.scenarioRunning; onClicked: bridge.startScenario(3.0, autoExpert.checked) }
                            ActionButton { text: "■ Stop"; accent: Theme.red; enabled: bridge.scenarioRunning; onClicked: bridge.stopScenario() }
                        }
                        ActionButton { text: "Open the member app (" + bridge.memberUrl + ")"; accent: Theme.tcsYellow; onClicked: bridge.openMemberApp() }
                        Text {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            color: Theme.faint; font.pixelSize: 9
                            text: bridge.scenarioRunning ? "Running… watch the activity feed. Without the expert option, the runner prints when it is your turn (var/logs/scenario-runner.log)."
                                                         : "Tip: submit your own report from the member app while the scenario runs; it joins the same community."
                        }
                        Item { Layout.fillHeight: true }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 18; Layout.rightMargin: 18
                Layout.bottomMargin: 18
                spacing: 14

                Panel {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 380
                    title: "Emerging campaigns"
                    subtitle: "Similar reports from different members, waiting for a decision"
                    Item {
                        anchors.fill: parent
                        ListView {
                            id: emergingView
                            anchors.fill: parent
                            clip: true
                            spacing: 4
                            model: page.emergingList
                            delegate: CampaignRow {
                                width: emergingView.width
                                item: modelData
                                onPicked: function(campaignId) { bridge.selectCampaign(campaignId); bridge.setPage("Campaigns") }
                            }
                        }
                        Text { anchors.centerIn: parent; visible: emergingView.count === 0; text: "No emerging campaign."; color: Theme.faint; font.pixelSize: 10 }
                    }
                }

                Panel {
                    Layout.preferredWidth: 520
                    Layout.preferredHeight: 380
                    title: "Live activity"
                    subtitle: "Desk event stream (mTLS, signed)"
                    Item {
                        anchors.fill: parent
                        ListView {
                            id: activityView
                            anchors.fill: parent
                            clip: true
                            spacing: 2
                            model: bridge.activity
                            delegate: Rectangle {
                                width: activityView.width
                                implicitHeight: 26
                                radius: 4
                                color: actMouse.containsMouse ? "#132439" : "transparent"
                                RowLayout {
                                    anchors.fill: parent; anchors.leftMargin: 6; anchors.rightMargin: 6
                                    spacing: 8
                                    Text { text: modelData.time_label; color: Theme.faint; font.pixelSize: 9; font.family: Theme.mono }
                                    Rectangle { width: 6; height: 6; radius: 3; color: modelData.urgent ? Theme.red : modelData.type === "campaign" ? Theme.amber : modelData.type === "rescored" ? Theme.purple : Theme.cyan }
                                    Text { text: modelData.text; color: Theme.text; font.pixelSize: 10; elide: Text.ElideRight; Layout.fillWidth: true }
                                }
                                MouseArea {
                                    id: actMouse
                                    anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        if (modelData.report_id) { bridge.selectReport(modelData.report_id); bridge.setPage("Desk queue") }
                                        else if (modelData.campaign_id) { bridge.selectCampaign(modelData.campaign_id); bridge.setPage("Campaigns") }
                                    }
                                }
                            }
                        }
                        Text { anchors.centerIn: parent; visible: activityView.count === 0; text: "Waiting for events…"; color: Theme.faint; font.pixelSize: 10 }
                    }
                }
            }
        }
    }
}
