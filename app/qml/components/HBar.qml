import QtQuick
import QtQuick.Layouts

// One labelled horizontal bar (bands, member actions, "Why this priority").
RowLayout {
    id: root
    property string label: ""
    property real value: 0
    property real maximum: 100
    property color barColor: Theme.text
    property string valueText: String(Math.round(value))
    property int labelWidth: 140
    property int barHeight: 12
    spacing: 8
    Text { text: root.label; color: Theme.text; font.family: Theme.sans; font.pixelSize: 13; elide: Text.ElideRight; Layout.preferredWidth: root.labelWidth }
    Item {
        Layout.fillWidth: true
        Layout.preferredHeight: root.barHeight
        Rectangle { anchors.fill: parent; radius: height / 2; color: Theme.borderSoft }
        Rectangle {
            width: parent.width * Math.max(0, Math.min(1, root.value / Math.max(1, root.maximum)))
            height: parent.height; radius: height / 2; color: root.barColor
            Behavior on width { NumberAnimation { duration: 350 } }
        }
    }
    Text { text: root.valueText; color: Theme.text; font.family: Theme.sans; font.pixelSize: 12; font.weight: Font.Bold; Layout.preferredWidth: 32; horizontalAlignment: Text.AlignRight }
}
