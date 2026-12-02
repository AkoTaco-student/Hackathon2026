import QtQuick
import QtQuick.Layouts

// One campaign (group of member reports sharing indicators or a lure).
Rectangle {
    id: row
    property var item: ({})
    property bool selected: false
    signal picked(string campaignId)
    implicitHeight: 70
    radius: 7
    color: selected ? "#18304a" : mouse.containsMouse ? "#132439" : "transparent"
    border.color: selected ? "#2f6487" : "transparent"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 9
        spacing: 4
        RowLayout {
            spacing: 6
            Text { text: row.item.title || row.item.campaign_id || ""; color: Theme.text; font.pixelSize: 11; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
            StatusBadge { label: row.item.level || ""; tone: Theme.levelTone(row.item.level) }
        }
        RowLayout {
            spacing: 10
            Text { text: (row.item.report_count || 0) + " reports"; color: Theme.muted; font.pixelSize: 9 }
            Text { text: (row.item.languages || []).join(" · ").toUpperCase(); color: Theme.cyan; font.pixelSize: 9 }
            Text { text: "max " + (row.item.max_risk || 0) + "%"; color: Theme.muted; font.pixelSize: 9 }
            Text { visible: (row.item.members_warned || 0) > 0; text: row.item.members_warned + " warned"; color: Theme.green; font.pixelSize: 9 }
            Item { Layout.fillWidth: true }
            Text { text: row.item.last_seen_label || ""; color: Theme.faint; font.pixelSize: 9 }
        }
        Text { text: (row.item.indicator_keys || []).slice(0, 3).join("  ·  "); color: Theme.faint; font.pixelSize: 8; font.family: Theme.mono; elide: Text.ElideRight; Layout.fillWidth: true }
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: row.picked(row.item.campaign_id) }
}
