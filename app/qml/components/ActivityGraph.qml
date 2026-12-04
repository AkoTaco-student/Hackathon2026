import QtQuick

// "Correlated activity": each campaign is a hub with its cases around it; single cases float on the right.
// Data: overview.graph = {campaigns: [{campaign_id, title, level, report_count, cases: [{report_id, band}]}], singles: [...]}
Item {
    id: root
    property var graph: ({campaigns: [], singles: []})
    signal pickedCampaign(string campaignId)
    signal pickedCase(string reportId)
    readonly property var hubs: (graph.campaigns || []).slice(0, 6)
    readonly property real singlesWidth: Math.min(220, width * 0.28)
    readonly property int cols: Math.max(1, Math.min(3, hubs.length))
    readonly property int rows: Math.max(1, Math.ceil(hubs.length / cols))
    readonly property real cellW: (width - singlesWidth) / cols
    readonly property real cellH: height / rows

    Canvas {
        id: links
        anchors.fill: parent
        onPaint: {
            const ctx = getContext("2d"); ctx.reset()
            ctx.strokeStyle = Theme.border; ctx.lineWidth = 1.2
            for (let i = 0; i < root.hubs.length; ++i) {
                const c = root.center(i), cases = root.hubs[i].cases || []
                for (let j = 0; j < cases.length; ++j) {
                    const p = root.orbit(i, j, cases.length)
                    ctx.beginPath(); ctx.moveTo(c.x, c.y); ctx.lineTo(p.x, p.y); ctx.stroke()
                }
            }
        }
        Connections { target: root; function onGraphChanged() { links.requestPaint() } function onWidthChanged() { links.requestPaint() } function onHeightChanged() { links.requestPaint() } }
        Connections { target: Theme; function onDarkChanged() { links.requestPaint() } }
    }

    function center(i) { return {x: (i % cols + 0.5) * cellW, y: (Math.floor(i / cols) + 0.5) * cellH} }
    function orbit(i, j, n) {
        const c = center(i), r = Math.min(cellW, cellH) * 0.36, a = -Math.PI / 2 + 2 * Math.PI * j / Math.max(1, n)
        return {x: c.x + r * Math.cos(a), y: c.y + r * Math.sin(a)}
    }

    Repeater {
        model: root.hubs.length
        delegate: Item {
            id: hubItem
            readonly property int hubIndex: index
            readonly property var hub: root.hubs[index]
            readonly property var c: root.center(index)
            Repeater {
                model: (hubItem.hub.cases || []).length
                delegate: Rectangle {
                    readonly property var pos: root.orbit(hubItem.hubIndex, index, (hubItem.hub.cases || []).length)
                    x: pos.x - 7; y: pos.y - 7
                    width: 14; height: 14; radius: 7
                    color: Theme.bandColor(hubItem.hub.cases[index].band)
                    border.color: Theme.panel; border.width: 2
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.pickedCase(hubItem.hub.cases[index].report_id) }
                }
            }
            Rectangle {
                x: hubItem.c.x - 22; y: hubItem.c.y - 22; width: 44; height: 44; radius: 22
                color: hubItem.hub.level === "confirmed" ? Theme.red : Theme.tcsYellow
                Text { anchors.centerIn: parent; text: String(hubItem.hub.report_count || 0); color: hubItem.hub.level === "confirmed" ? "#FFFFFF" : Theme.onYellow; font.family: Theme.slab; font.pixelSize: 15; font.weight: Font.Bold }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.pickedCampaign(hubItem.hub.campaign_id) }
            }
            Text {
                x: hubItem.c.x - 90; y: hubItem.c.y + 26; width: 180
                horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                text: hubItem.hub.title || hubItem.hub.campaign_id
                color: Theme.text; font.family: Theme.sans; font.pixelSize: 11; font.weight: Font.DemiBold
            }
        }
    }

    // single cases
    Flow {
        x: root.width - root.singlesWidth + 12; y: 6
        width: root.singlesWidth - 12
        spacing: 6
        Text { width: parent.width; text: "Single cases (" + (root.graph.singles || []).length + ")"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 11; font.weight: Font.Bold }
        Repeater {
            model: root.graph.singles || []
            delegate: Rectangle {
                width: 12; height: 12; radius: 6; color: Theme.bandColor(modelData.band)
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.pickedCase(modelData.report_id) }
            }
        }
    }
    Text {
        anchors.centerIn: parent
        visible: !root.hubs.length && !(root.graph.singles || []).length
        text: "No member cases yet. Run the scenario or send a report from the member app."
        color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13
    }
}
