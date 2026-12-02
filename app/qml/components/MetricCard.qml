import QtQuick
import QtQuick.Layouts

Rectangle {
    id: root
    property string title: "Metric"
    property string value: "—"
    property string delta: ""
    property string subtitle: ""
    property color accent: "#36c6d9"
    property string glyph: "•"
    property var chartValues: []
    radius: 8
    color: "#101c2d"
    border.color: "#203148"
    onChartValuesChanged: spark.requestPaint()

    RowLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 8
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 5
            Text { text: root.title; color: "#8b9bb0"; font.pixelSize: 9; font.weight: Font.Medium }
            Text { text: root.value; color: "#e7edf6"; font.pixelSize: 25; font.weight: Font.DemiBold }
            Text { text: root.delta; color: root.accent; font.pixelSize: 8; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
            Text { text: root.subtitle; color: "#65768b"; font.pixelSize: 8; elide: Text.ElideRight; Layout.fillWidth: true }
        }
        ColumnLayout {
            Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
            spacing: 10
            Rectangle {
                Layout.alignment: Qt.AlignRight
                width: 29; height: 29; radius: 8
                color: Qt.darker(root.accent, 3.1)
                border.color: Qt.darker(root.accent, 1.8)
                Text { anchors.centerIn: parent; text: root.glyph; color: root.accent; font.pixelSize: 17 }
            }
            Canvas {
                id: spark
                width: 82; height: 28
                onPaint: {
                    const ctx = getContext("2d"); ctx.clearRect(0, 0, width, height)
                    const v = root.chartValues || []
                    if (v.length < 2) return
                    const maxV = Math.max(1, Math.max(...v))
                    ctx.beginPath(); ctx.strokeStyle = root.accent; ctx.lineWidth = 1.6
                    for (let i = 0; i < v.length; ++i) {
                        const x = (i / (v.length - 1)) * width
                        const y = height - (v[i] / maxV) * (height - 4) - 2
                        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
                    }
                    ctx.stroke()
                }
                Component.onCompleted: requestPaint()
                onWidthChanged: requestPaint()
            }
        }
    }
}
