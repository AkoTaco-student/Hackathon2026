import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// Event stream: live SSE events from the hub (left) and the audit log of member / expert / engine actions (right).
Item {
    id: page
    RowLayout {
        anchors.fill: parent
        anchors.margins: 18; anchors.leftMargin: 24; anchors.rightMargin: 24
        spacing: 16
        Panel {
            Layout.fillWidth: true; Layout.fillHeight: true
            title: "Live events"
            subtitle: "Pushed by the hub over the mTLS event stream · click to open the case"
            ListView {
                anchors.fill: parent; clip: true
                model: bridge.activity || []
                delegate: Rectangle {
                    width: ListView.view.width; height: 38; color: "transparent"
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.borderSoft }
                    RowLayout {
                        anchors.fill: parent; spacing: 10
                        Text { text: modelData.time_label; color: Theme.muted; font.family: Theme.mono; font.pixelSize: 12; Layout.preferredWidth: 70 }
                        StatusBadge { label: modelData.type || "event"; tone: modelData.urgent ? "red" : modelData.type === "campaign" ? "yellow" : modelData.type === "investigation" ? "ai" : "grey" }
                        Text { text: modelData.text; color: Theme.text; font.family: Theme.sans; font.pixelSize: 13; elide: Text.ElideRight; Layout.fillWidth: true }
                    }
                    MouseArea {
                        anchors.fill: parent; cursorShape: modelData.report_id ? Qt.PointingHandCursor : Qt.ArrowCursor
                        onClicked: if (modelData.report_id) { bridge.selectReport(modelData.report_id); bridge.setPage("Cases") }
                                   else if (modelData.campaign_id) { bridge.selectCampaign(modelData.campaign_id); bridge.setPage("Campaigns") }
                    }
                }
                Text { anchors.centerIn: parent; visible: !(bridge.activity || []).length; text: "Waiting for events…"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13 }
            }
        }
        Panel {
            Layout.preferredWidth: 620; Layout.fillHeight: true
            title: "Audit log"
            subtitle: "Member actions, expert corrections, campaign decisions, learned rules"
            ListView {
                anchors.fill: parent; clip: true
                model: bridge.events || []
                delegate: Rectangle {
                    width: ListView.view.width; height: 44; color: "transparent"
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.borderSoft }
                    RowLayout {
                        anchors.fill: parent; spacing: 10
                        Text { text: Theme.clock(modelData.at); color: Theme.muted; font.family: Theme.mono; font.pixelSize: 12; Layout.preferredWidth: 46 }
                        StatusBadge { label: modelData.actor; tone: modelData.actor === "member" ? "outline" : modelData.actor === "engine" ? "grey" : "yellow" }
                        ColumnLayout {
                            spacing: 0; Layout.fillWidth: true
                            Text { text: Theme.label(modelData.action) + (modelData.detail && modelData.detail.action ? ": " + Theme.label(modelData.detail.action) : ""); color: Theme.text; font.family: Theme.sans; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                            Text { text: modelData.case_id || (modelData.detail && modelData.detail.campaign_id) || ""; color: Theme.muted; font.family: Theme.mono; font.pixelSize: 11 }
                        }
                    }
                    MouseArea {
                        anchors.fill: parent; cursorShape: modelData.report_id ? Qt.PointingHandCursor : Qt.ArrowCursor
                        onClicked: if (modelData.report_id) { bridge.selectReport(modelData.report_id); bridge.setPage("Cases") }
                    }
                }
            }
        }
    }
}
