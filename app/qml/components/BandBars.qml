import QtQuick
import QtQuick.Layouts

// Horizontal bars: how many reports ended in each band of the scam meter.
ColumnLayout {
    id: bars
    property var bands: ({})
    readonly property var order: ["very_likely_scam", "suspicious", "no_indications", "new"]
    readonly property int maxCount: Math.max(1, (bands.very_likely_scam || 0), (bands.suspicious || 0), (bands.no_indications || 0), (bands.new || 0))
    spacing: 8
    Repeater {
        model: bars.order
        delegate: RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text { text: Theme.bandShort(modelData); color: Theme.muted; font.pixelSize: 10; Layout.preferredWidth: 96 }
            Item {
                Layout.fillWidth: true
                Layout.preferredHeight: 14
                Rectangle { anchors.fill: parent; radius: 3; color: "#0b1626" }
                Rectangle {
                    width: parent.width * ((bars.bands[modelData] || 0) / bars.maxCount)
                    height: parent.height; radius: 3
                    color: Theme.bandColor(modelData)
                    Behavior on width { NumberAnimation { duration: 400 } }
                }
            }
            Text { text: String(bars.bands[modelData] || 0); color: Theme.text; font.pixelSize: 11; font.weight: Font.DemiBold; Layout.preferredWidth: 28; horizontalAlignment: Text.AlignRight }
        }
    }
}
