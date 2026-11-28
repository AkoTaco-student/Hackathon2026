import QtQuick

Item {
    property var organisations: []
    Canvas {
        anchors.fill: parent
        onPaint: {
            const ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            const nodes = [
                {x:0.17,y:0.23,r:13,c:"#5689ed",t:"A"},
                {x:0.18,y:0.76,r:13,c:"#3fd1a2",t:"B"},
                {x:0.79,y:0.24,r:13,c:"#a88cf2",t:"C"},
                {x:0.79,y:0.76,r:13,c:"#f3b75b",t:"IOC"},
                {x:0.49,y:0.49,r:20,c:"#36c6d9",t:"↗"}
            ]
            const cx = n => n.x * width, cy = n => n.y * height
            // links
            ctx.lineWidth = 1.4
            const edges = [[0,4],[1,4],[2,4],[3,4],[0,2],[1,3]]
            for (const e of edges) {
                ctx.beginPath()
                ctx.moveTo(cx(nodes[e[0]]), cy(nodes[e[0]]))
                ctx.lineTo(cx(nodes[e[1]]), cy(nodes[e[1]]))
                ctx.strokeStyle = "rgba(75,157,183,0.42)"
                ctx.setLineDash(e[0] === 0 && e[1] === 2 ? [4,4] : [])
                ctx.stroke()
            }
            ctx.setLineDash([])
            // nodes
            for (const n of nodes) {
                ctx.beginPath(); ctx.arc(cx(n), cy(n), n.r + 4, 0, Math.PI * 2)
                ctx.fillStyle = n.t === "↗" ? "rgba(54,198,217,0.10)" : "rgba(100,140,180,0.08)"; ctx.fill()
                ctx.beginPath(); ctx.arc(cx(n), cy(n), n.r, 0, Math.PI * 2)
                ctx.fillStyle = "#14263a"; ctx.fill()
                ctx.lineWidth = 1.4; ctx.strokeStyle = n.c; ctx.stroke()
                ctx.fillStyle = n.c; ctx.font = "bold 9px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle"
                ctx.fillText(n.t, cx(n), cy(n))
            }
        }
        Component.onCompleted: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
    }
    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        spacing: 14
        Repeater {
            model: [{c:"#5689ed",t:"Organisation A"},{c:"#3fd1a2",t:"Organisation B"},{c:"#a88cf2",t:"Organisation C"}]
            delegate: Row { spacing: 4
                Rectangle { width: 5; height: 5; radius: 3; color: modelData.c; anchors.verticalCenter: parent.verticalCenter }
                Text { text: modelData.t; color: "#71839a"; font.pixelSize: 7 }
            }
        }
    }
}
