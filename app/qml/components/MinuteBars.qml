import QtQuick
import QtQuick.Layouts

// Reports per minute over the last 60 minutes; the current minute is yellow.
// Scale on the left (peak / 0), time axis underneath, total in the corner - all inside the panel.
ColumnLayout {
    id: root
    property var values: []
    property int barArea: 70
    readonly property int maxValue: Math.max(1, ...(values.length ? values : [1]))
    readonly property int total: values.reduce((a, b) => a + b, 0)
    spacing: 4

    RowLayout {
        Layout.fillWidth: true
        Text { text: root.total + " report" + (root.total === 1 ? "" : "s") + " in the last hour"; color: Theme.text; font.family: Theme.sans; font.pixelSize: 13; font.weight: Font.DemiBold }
        Item { Layout.fillWidth: true }
        Text { text: "peak " + root.maxValue + "/min"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12 }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 6
        // y axis
        Item {
            Layout.preferredWidth: 22; Layout.preferredHeight: root.barArea
            Text { anchors.top: parent.top; anchors.right: parent.right; text: String(root.maxValue); color: Theme.muted; font.family: Theme.sans; font.pixelSize: 11 }
            Text { anchors.bottom: parent.bottom; anchors.right: parent.right; text: "0"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 11 }
        }
        Item {
            id: plot
            Layout.fillWidth: true; Layout.preferredHeight: root.barArea
            Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: Theme.borderSoft }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
            Row {
                anchors.fill: parent
                spacing: 2
                Repeater {
                    model: root.values
                    delegate: Item {
                        width: Math.max(1, (plot.width - 2 * (root.values.length - 1)) / Math.max(1, root.values.length))
                        height: plot.height
                        Rectangle {
                            anchors.bottom: parent.bottom
                            width: parent.width
                            height: Math.max(modelData > 0 ? 3 : 0, (plot.height - 2) * modelData / root.maxValue)
                            radius: 2
                            color: index === root.values.length - 1 ? Theme.tcsYellow : Theme.text
                            opacity: index === root.values.length - 1 ? 1 : 0.55
                        }
                    }
                }
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: 28
        Text { text: "−60 min"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12 }
        Item { Layout.fillWidth: true }
        Text { text: "−30 min"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12 }
        Item { Layout.fillWidth: true }
        Text { text: "now"; color: Theme.text; font.family: Theme.sans; font.pixelSize: 12; font.weight: Font.Bold }
    }
}
