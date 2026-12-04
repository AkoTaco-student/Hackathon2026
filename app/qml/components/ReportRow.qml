import QtQuick
import QtQuick.Layouts

// One member report in a queue list.
Rectangle {
    id: row
    property var item: ({})
    property bool selected: false
    signal picked(string reportId)
    implicitHeight: 74
    radius: 12
    color: selected ? Theme.panelSoft : mouse.containsMouse ? Theme.panelSoft : Theme.panel
    border.color: selected ? Theme.tcsYellow : (item.urgent ? Theme.red : Theme.border)
    border.width: selected ? 2 : 1

    RowLayout {
        anchors.fill: parent
        anchors.margins: 9
        spacing: 10
        Rectangle {
            Layout.preferredWidth: 46
            Layout.preferredHeight: 46
            radius: 23
            color: "transparent"
            border.width: 3
            border.color: Theme.bandColor(row.item.band)
            Text {
                anchors.centerIn: parent
                text: Theme.riskText(row.item)
                color: Theme.text
                font.pixelSize: row.item.band === "new" ? 17 : 12
                font.weight: Font.Bold
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 3
            RowLayout {
                spacing: 6
                Text { text: (row.item.scam_type_label || "—") + (row.item.brand_name ? " · " + row.item.brand_name : ""); color: Theme.text; font.family: Theme.slab; font.pixelSize: 14; font.weight: Font.Bold; elide: Text.ElideRight; Layout.fillWidth: true }
                Text { text: row.item.created_at_label || ""; color: Theme.faint; font.pixelSize: 12 }
            }
            Text { text: (row.item.summary || "").replace(/\n/g, " "); color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true; maximumLineCount: 1 }
            RowLayout {
                spacing: 4
                StatusBadge { label: (row.item.language || "?") + " · " + (row.item.channel || "?"); tone: "blue" }
                StatusBadge { visible: !!row.item.urgent; label: "urgent"; tone: "red" }
                StatusBadge { visible: (row.item.feedback_kinds || []).indexOf("wrong_assessment") >= 0; label: "disputed"; tone: "amber" }
                StatusBadge { visible: !!row.item.has_image; label: row.item.consent ? "image · consent" : "image deleted"; tone: row.item.consent ? "cyan" : "blue" }
                StatusBadge { visible: !!row.item.expert_verdict; label: "expert: " + (row.item.expert_verdict || ""); tone: "green" }
                StatusBadge { visible: !!row.item.campaign_id; label: "campaign"; tone: "amber" }
            }
        }
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: row.picked(row.item.report_id) }
}
