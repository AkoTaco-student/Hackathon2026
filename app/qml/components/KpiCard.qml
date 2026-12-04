import QtQuick
import QtQuick.Layouts

// KPI tile (design .kpi). `urgent` draws the 2 px red frame.
Rectangle {
    id: root
    property string title: ""
    property string value: "0"
    property string detail: ""
    property bool urgent: false
    property string chip: ""
    property string chipTone: "red"
    radius: 14
    color: Theme.panel
    border.color: urgent ? Theme.red : Theme.border
    border.width: urgent ? 2 : 1
    implicitHeight: 96
    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.topMargin: 12; anchors.bottomMargin: 10
        spacing: 2
        Text { text: root.title; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
        RowLayout {
            spacing: 8
            Text { text: root.value; color: Theme.text; font.family: Theme.slab; font.pixelSize: 30; font.weight: Font.Bold }
            StatusBadge { visible: root.chip !== ""; label: root.chip; tone: root.chipTone }
        }
        Text { text: root.detail; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true }
    }
}
