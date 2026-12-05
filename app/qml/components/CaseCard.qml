import QtQuick
import QtQuick.Layouts

// Expert-queue card (design .ci): coloured left bar, tag chips, triage points, case number.
Rectangle {
    id: card
    property var item: ({})
    property bool selected: false
    signal picked(string reportId)
    readonly property color barColor: (item.tags || []).indexOf("URGENT") >= 0 ? Theme.red
        : (item.tags || []).indexOf("CAN'T JUDGE") >= 0 ? Theme.riskLow
        : (item.tags || []).indexOf("DISPUTED") >= 0 ? Theme.tcsYellow : Theme.border
    implicitHeight: col.implicitHeight + 20
    radius: 12
    color: selected ? Theme.panelSoft : Theme.panel
    border.color: selected ? Theme.tcsYellow : Theme.border
    border.width: selected ? 2 : 1

    Rectangle { x: 0; y: 10; width: 3; height: parent.height - 20; radius: 2; color: card.barColor }

    ColumnLayout {
        id: col
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        anchors.leftMargin: 12; anchors.rightMargin: 12; anchors.topMargin: 10
        spacing: 3
        RowLayout {
            Layout.fillWidth: true
            spacing: 5
            Repeater {
                model: card.item.tags || []
                delegate: StatusBadge { label: modelData; tone: modelData === "URGENT" ? "red" : modelData === "DISPUTED" ? "yellow" : "grey" }
            }
            StatusBadge { visible: !(card.item.tags || []).length; label: card.item.display_status || ""; tone: Theme.statusTone(card.item.display_status) }
            Item { Layout.fillWidth: true }
            Text { text: ((card.item.triage || {}).score || 0) + " pts"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12; font.weight: Font.Bold }
        }
        Text {
            text: (card.item.scam_type_label || "Unknown pattern") + (card.item.brand_name ? " · " + card.item.brand_name : "")
            color: Theme.text; font.family: Theme.slab; font.pixelSize: 14; font.weight: Font.Bold
            elide: Text.ElideRight; Layout.fillWidth: true; Layout.topMargin: 3
        }
        Text {
            text: card.item.case_id + " · " + Theme.label(card.item.channel) + " · " + String(card.item.language || "?").toUpperCase() + " · " + Theme.ago(card.item.created_at)
            color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true
        }
        RowLayout {
            spacing: 6
            StatusBadge { label: Theme.bandShort(card.item.band) + (card.item.band === "new" ? "" : " " + card.item.risk_percent + "%"); tone: card.item.band === "new" ? "grey" : Theme.bandTone(card.item.band) }
            StatusBadge { visible: !!card.item.campaign_id && card.item.campaign_level !== "single"; label: "campaign"; tone: Theme.levelTone(card.item.campaign_level) }
            StatusBadge { label: card.item.ai_percent !== null && card.item.ai_percent !== undefined ? "AI " + card.item.ai_percent + "%" : "AI off"; tone: card.item.ai_percent !== null && card.item.ai_percent !== undefined ? "ai" : "outline" }
        }
    }
    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: card.picked(card.item.report_id) }
}
