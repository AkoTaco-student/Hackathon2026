import QtQuick
import QtQuick.Layouts

// What members were told: reports per band of the scam meter (grey / yellow / red, never green).
ColumnLayout {
    id: bars
    property var bands: ({})
    readonly property var order: ["no_indications", "suspicious", "very_likely_scam", "new"]
    readonly property var titles: ({no_indications: "No indications found", suspicious: "Suspicious", very_likely_scam: "Very likely a scam", "new": "Can't judge yet"})
    readonly property int maxCount: Math.max(1, (bands.very_likely_scam || 0), (bands.suspicious || 0), (bands.no_indications || 0), (bands["new"] || 0))
    spacing: 4
    Repeater {
        model: bars.order
        delegate: HBar {
            Layout.fillWidth: true
            label: bars.titles[modelData]
            value: bars.bands[modelData] || 0
            maximum: bars.maxCount
            barColor: Theme.bandColor(modelData)
        }
    }
}
