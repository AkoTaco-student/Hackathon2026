import QtQuick
import QtQuick.Layouts

// Reports per minute over the last 60 minutes; the current minute is yellow.
ColumnLayout {
    id: root
    property var values: []
    readonly property int maxValue: Math.max(1, ...(values.length ? values : [1]))
    spacing: 4
    Row {
        Layout.fillWidth: true
        Layout.preferredHeight: 80
        spacing: 2
        Repeater {
            model: root.values
            delegate: Item {
                width: Math.max(1, (root.width - 2 * (root.values.length - 1)) / Math.max(1, root.values.length))
                height: 80
                Rectangle {
                    anchors.bottom: parent.bottom
                    width: parent.width
                    height: Math.max(modelData > 0 ? 3 : 0, 80 * modelData / root.maxValue)
                    radius: 2
                    color: index === root.values.length - 1 ? Theme.tcsYellow : Theme.text
                    opacity: index === root.values.length - 1 ? 1 : 0.55
                }
            }
        }
    }
    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
    RowLayout {
        Layout.fillWidth: true
        Text { text: "−60 min"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 11 }
        Item { Layout.fillWidth: true }
        Text { text: "−30"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 11 }
        Item { Layout.fillWidth: true }
        Text { text: "now"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 11 }
    }
}
