import QtQuick

Canvas {
    property var values: []
    onPaint: {
        const ctx = getContext("2d")
        ctx.clearRect(0, 0, width, height)
        if (!values || values.length < 2) return
        const maxV = Math.max(...values) * 1.12
        const step = width / (values.length - 1)
        // subtle horizontal reference lines
        ctx.strokeStyle = "#203148"; ctx.lineWidth = 1
        for (let j = 1; j <= 3; j++) {
            const y = (height / 4) * j
            ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke()
        }
        // filled area
        ctx.beginPath()
        for (let i = 0; i < values.length; i++) {
            const x = i * step
            const y = height - (values[i] / maxV) * (height - 6) - 2
            if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
        }
        ctx.lineTo(width, height); ctx.lineTo(0, height); ctx.closePath()
        const gradient = ctx.createLinearGradient(0, 0, 0, height)
        gradient.addColorStop(0, "rgba(54,198,217,0.26)")
        gradient.addColorStop(1, "rgba(54,198,217,0.01)")
        ctx.fillStyle = gradient; ctx.fill()
        ctx.beginPath(); ctx.strokeStyle = "#36c6d9"; ctx.lineWidth = 1.8
        for (let i = 0; i < values.length; i++) {
            const x = i * step
            const y = height - (values[i] / maxV) * (height - 6) - 2
            if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
        }
        ctx.stroke()
    }
    onValuesChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
}
