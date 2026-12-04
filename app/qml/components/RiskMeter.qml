import QtQuick

// "Risk level" gauge, same bands as the member app: 0-30 / 30-70 / 70-100.
// band "new" (Can't judge yet): grey arc, no needle, no number. Lowest band is grey, never green.
Canvas {
    id: meter
    property int riskPercent: 0
    property string band: "new"
    property bool needle: true
    readonly property bool noNeedle: !needle || band === "new"
    implicitWidth: 180
    implicitHeight: 112

    onRiskPercentChanged: requestPaint()
    onBandChanged: requestPaint()
    onNeedleChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    Connections { target: Theme; function onDarkChanged() { meter.requestPaint() } }

    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        const cx = width / 2, cy = height - 18
        const r = Math.min(width / 2 - 16, height - 30)
        const segs = [[0, 30, Theme.riskLow], [30, 70, Theme.tcsYellow], [70, 100, Theme.red]]
        ctx.lineWidth = 14
        for (let i = 0; i < segs.length; ++i) {
            ctx.beginPath()
            ctx.strokeStyle = noNeedle ? Theme.bandColor("new") : segs[i][2]
            ctx.arc(cx, cy, r, Math.PI + Math.PI * segs[i][0] / 100 + 0.01, Math.PI + Math.PI * segs[i][1] / 100 - 0.01, false)
            ctx.stroke()
        }
        ctx.fillStyle = Theme.muted
        ctx.font = "9px sans-serif"
        ctx.textAlign = "center"
        const ticks = [0, 30, 70, 100]
        for (let t = 0; t < ticks.length; ++t) {
            const a = Math.PI + Math.PI * ticks[t] / 100
            ctx.fillText(String(ticks[t]), cx + (r + 13) * Math.cos(a), cy + (r + 13) * Math.sin(a) + 3)
        }
        if (noNeedle) {
            ctx.fillStyle = Theme.muted
            ctx.font = "bold 28px sans-serif"
            ctx.fillText("?", cx, cy - 8)
            ctx.font = "9px sans-serif"
            ctx.fillText("expert check", cx, cy + 10)
            return
        }
        const p = Math.max(0, Math.min(100, riskPercent))
        const a = Math.PI + Math.PI * p / 100
        ctx.strokeStyle = Theme.text
        ctx.lineWidth = 3
        ctx.lineCap = "round"
        ctx.beginPath()
        ctx.moveTo(cx, cy)
        ctx.lineTo(cx + (r - 12) * Math.cos(a), cy + (r - 12) * Math.sin(a))
        ctx.stroke()
        ctx.fillStyle = Theme.text
        ctx.beginPath(); ctx.arc(cx, cy, 5, 0, 2 * Math.PI); ctx.fill()
        ctx.font = "bold 16px sans-serif"
        ctx.fillText(p + "%", cx, cy + 16)
    }
}
