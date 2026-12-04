pragma Singleton
import QtQuick

// Design tokens from design/tokens/tokens.json (desk_light / desk_dark).
// TCS yellow = navigation and primary actions; grey / yellow / red = risk only; violet = the AI.
QtObject {
    id: theme
    property bool dark: false   // bound to bridge.darkMode in Main.qml

    // surfaces
    readonly property color canvas:      dark ? "#121212" : "#F5F3EE"
    readonly property color sidebar:     dark ? "#191919" : "#FFFFFF"
    readonly property color panel:       dark ? "#1E1E1E" : "#FFFFFF"
    readonly property color panelRaised: panel
    readonly property color panelSoft:   dark ? "#262626" : "#F3F2EF"
    readonly property color border:      dark ? "#333333" : "#E4E2DD"
    readonly property color borderSoft:  dark ? "#2A2A2A" : "#EFEDE9"
    readonly property color text:        dark ? "#EDEDED" : "#1A1A1A"
    readonly property color muted:       dark ? "#A8A8A8" : "#5A5A5A"
    readonly property color faint:       dark ? "#7A7A7A" : "#8A857C"
    // brand and meaning
    readonly property color tcsYellow:   "#FFEB00"
    readonly property color onYellow:    "#000000"
    readonly property color riskLow:     dark ? "#8A8F98" : "#9AA0A8"
    readonly property color riskLowBg:   dark ? "#2C2F33" : "#ECEDEF"
    readonly property color riskLowText: dark ? "#C9CCD1" : "#3D424C"
    readonly property color riskMidBg:   dark ? "#3A3510" : "#FFF3A0"
    readonly property color riskMidText: dark ? "#FFEB00" : "#5C4A00"
    readonly property color red:         dark ? "#E5483D" : "#DA291C"
    readonly property color redBg:       dark ? "#3B1715" : "#FBE0DE"
    readonly property color redText:     dark ? "#FF8A80" : "#A61D12"
    readonly property color purple:      dark ? "#A99CF0" : "#5B4BA8"
    readonly property color purpleBg:    dark ? "#26223D" : "#ECE9F8"
    readonly property color green:       dark ? "#6CC08F" : "#2E6B47"
    readonly property color greenBg:     dark ? "#18291F" : "#E3F1E8"
    // legacy names used by the older pages, mapped onto the tokens
    readonly property color cyan:  text
    readonly property color blue:  muted
    readonly property color amber: riskMidText

    // fonts: bundled (design/assets/fonts), never loaded from the internet
    property FontLoader slab500: FontLoader { source: "../assets/fonts/roboto-slab-latin-500-normal.woff2" }
    property FontLoader slab700: FontLoader { source: "../assets/fonts/roboto-slab-latin-700-normal.woff2" }
    property FontLoader sans400: FontLoader { source: "../assets/fonts/nunito-sans-latin-400-normal.woff2" }
    property FontLoader sans600: FontLoader { source: "../assets/fonts/nunito-sans-latin-600-normal.woff2" }
    property FontLoader sans700: FontLoader { source: "../assets/fonts/nunito-sans-latin-700-normal.woff2" }
    readonly property string slab: slab700.status === FontLoader.Ready ? slab700.font.family : "Georgia"
    readonly property string sans: sans400.status === FontLoader.Ready ? sans400.font.family
                                   : (Qt.platform.os === "osx" ? "Helvetica Neue" : "sans-serif")
    readonly property string mono: Qt.platform.os === "osx" ? "Menlo" : Qt.platform.os === "windows" ? "Consolas" : "monospace"

    // ---------------------------------------------------------------- risk (grey / yellow / red, never green)
    function bandColor(band) {
        return band === "very_likely_scam" ? red : band === "suspicious" ? tcsYellow : band === "no_indications" ? riskLow : (dark ? "#5A5D62" : "#D3D5D9")
    }
    function bandBg(band) {
        return band === "very_likely_scam" ? redBg : band === "suspicious" ? riskMidBg : riskLowBg
    }
    function bandFg(band) {
        return band === "very_likely_scam" ? redText : band === "suspicious" ? riskMidText : riskLowText
    }
    function bandTone(band) {
        return band === "very_likely_scam" ? "red" : band === "suspicious" ? "yellow" : "grey"
    }
    function bandShort(band) {
        return band === "very_likely_scam" ? "Very likely" : band === "suspicious" ? "Suspicious" : band === "no_indications" ? "No indications" : "Can't judge yet"
    }
    function levelTone(level) {
        return level === "confirmed" ? "red" : level === "suspected" ? "yellow" : level === "rejected" ? "ok" : "grey"
    }
    function triageTone(level) { return level === "HIGH" ? "red" : level === "MEDIUM" ? "yellow" : "grey" }
    function statusTone(status) {
        return String(status).indexOf("Urgent") === 0 ? "red" : status === "Expert" ? "yellow" : status === "Closed" ? "ok" : "grey"
    }
    function toneBg(tone) {
        return tone === "red" ? redBg : tone === "yellow" || tone === "amber" ? riskMidBg : tone === "ai" || tone === "purple" ? purpleBg
             : tone === "ok" || tone === "green" ? greenBg : riskLowBg
    }
    function toneFg(tone) {
        return tone === "red" ? redText : tone === "yellow" || tone === "amber" ? riskMidText : tone === "ai" || tone === "purple" ? purple
             : tone === "ok" || tone === "green" ? green : riskLowText
    }
    function severityTone(severity) { return severity === "critical" || severity === "high" ? "red" : severity === "medium" ? "yellow" : "grey" }
    function riskText(item) {
        if (!item) return "—"
        return (item.show_needle === false || item.band === "new") ? "?" : (item.risk_percent + "%")
    }
    function label(value) {
        if (!value) return "—"
        const s = String(value).replace(/_/g, " ")
        return s.charAt(0).toUpperCase() + s.slice(1)
    }
    function clock(iso) {
        if (!iso) return "—"
        const d = new Date(iso)
        return isNaN(d) ? String(iso) : Qt.formatTime(d, "hh:mm")
    }
    function ago(iso) {
        if (!iso) return "—"
        const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000)
        return m < 1 ? "now" : m < 60 ? m + " min ago" : Math.round(m / 60) + " h ago"
    }
    function kb(bytes) { return bytes ? (bytes / 1024).toFixed(0) + " KB" : "—" }
}
