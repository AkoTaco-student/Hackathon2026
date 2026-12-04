import QtQuick
import QtQuick.Layouts

// One campaign (group of member reports sharing indicators or a lure).
Rectangle {
    id: row
    property var item: ({})
    property bool selected: false
    signal picked(string campaignId)
    implicitHeight: 70
    radius: 12
    color: selected ? Theme.panelSoft : mouse.containsMouse ? Theme.panelSoft : Theme.panel
    border.color: selected ? Theme.tcsYellow : Theme.border
    border.width: selected ? 2 : 1

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 9
        spacing: 4
        RowLayout {
            spacing: 6
            Text { text: row.item.title || row.item.campaign_id || ""; color: Theme.text; font.family: Theme.slab; font.pixelSize: 14; font.weight: Font.Bold; elide: Text.ElideRight; Layout.fillWidth: true }
            StatusBadge { label: row.item.level || ""; tone: Theme.levelTone(row.item.level) }
        }
        RowLayout {
            spacing: 10
            Text { text: (row.item.report_count || 0) + " reports"; color: Theme.muted; font.pixelSize: 12 }
            Text { text: (row.item.languages || []).join(" · ").toUpperCase(); color: Theme.muted; font.pixelSize: 12 }
            Text { text: "max " + (row.item.max_risk || 0) + "%"; color: Theme.muted; font.pixelSize: 12 }
            Text { visible: (row.item.members_warned || 0) > 0; text: row.item.members_warned + " warned"; color: Theme.green; font.pixelSize: 12 }
            Item { Layout.fillWidth: true }
            Text { text: row.item.last_seen_label || ""; color: Theme.faint; font.pixelSize: 12 }
        }
        Text { text: (row.item.indicator_keys || []).slice(0, 3).join("  ·  "); color: Theme.faint; font.pixelSize: 11; font.family: Theme.mono; elide: Text.ElideRight; Layout.fillWidth: true }
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: row.picked(row.item.campaign_id) }
}
