import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// Evidence: consented member images, encrypted in the browser to the tcs-desk key only.
// The hub stores them but cannot open them; they are deleted automatically after the retention period.
Item {
    id: page
    readonly property var rows: bridge.evidenceList || []
    readonly property var ev: ((bridge.pipeline || {}).evidence) || {}
    readonly property var rep: bridge.selectedReport || {}
    RowLayout {
        anchors.fill: parent
        anchors.margins: 18; anchors.leftMargin: 24; anchors.rightMargin: 24
        spacing: 16
        Panel {
            Layout.fillWidth: true; Layout.fillHeight: true
            title: "Stored evidence"
            subtitle: page.rows.length + " file(s) · " + Theme.kb(page.ev.bytes || 0) + " · deleted after " + (page.ev.retention_days || "?") + " days · only with member consent"
            ColumnLayout {
                anchors.fill: parent; spacing: 0
                RowLayout {
                    Layout.fillWidth: true; Layout.bottomMargin: 4
                    Repeater {
                        model: [["CASE", 150], ["FILE", 0], ["SIZE", 70], ["SHA-256", 160], ["DELETED ON", 110]]
                        delegate: Text { text: modelData[0]; color: Theme.faint; font.family: Theme.sans; font.pixelSize: 11; font.weight: Font.Bold; Layout.preferredWidth: modelData[1]; Layout.fillWidth: modelData[1] === 0 }
                    }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
                ListView {
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                    model: page.rows
                    delegate: Rectangle {
                        width: ListView.view.width; height: 40
                        color: modelData.report_id === bridge.selectedReportId ? Theme.panelSoft : "transparent"
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.borderSoft }
                        RowLayout {
                            anchors.fill: parent; anchors.leftMargin: 6
                            Text { text: modelData.case_id; color: Theme.text; font.family: Theme.mono; font.pixelSize: 12; font.weight: Font.Bold; Layout.preferredWidth: 150 }
                            Text { text: modelData.filename + " · " + (modelData.codec || "webp"); color: Theme.text; font.family: Theme.sans; font.pixelSize: 13; elide: Text.ElideRight; Layout.fillWidth: true }
                            Text { text: Theme.kb(modelData.size_bytes); color: Theme.text; font.family: Theme.sans; font.pixelSize: 13; Layout.preferredWidth: 70 }
                            Text { text: String(modelData.sha256).slice(0, 16) + "…"; color: Theme.muted; font.family: Theme.mono; font.pixelSize: 11; Layout.preferredWidth: 160 }
                            Text { text: String(modelData.expires_at || "").slice(0, 10); color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13; Layout.preferredWidth: 110 }
                        }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: bridge.selectReport(modelData.report_id) }
                    }
                    Text { anchors.centerIn: parent; visible: !page.rows.length; text: "No evidence stored. Members only share an image copy with consent."; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13 }
                }
            }
        }
        Panel {
            Layout.preferredWidth: 460; Layout.fillHeight: true
            title: page.rep.case_id ? ("Evidence · " + page.rep.case_id) : "Evidence"
            subtitle: "Decrypted on this workstation only; the decrypted copy is wiped when the Desk closes"
            EvidenceViewer { anchors.fill: parent; reportEvidence: page.rep.evidence || null }
        }
    }
}
