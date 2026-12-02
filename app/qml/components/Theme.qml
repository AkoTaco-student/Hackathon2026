pragma Singleton
import QtQuick

QtObject {
    readonly property color canvas: "#080f1b"
    readonly property color sidebar: "#0b1423"
    readonly property color panel: "#101c2d"
    readonly property color panelRaised: "#142238"
    readonly property color panelSoft: "#0d1929"
    readonly property color border: "#203148"
    readonly property color borderSoft: "#18283b"
    readonly property color text: "#e7edf6"
    readonly property color muted: "#8b9bb0"
    readonly property color faint: "#5f7188"
    readonly property color cyan: "#36c6d9"
    readonly property color blue: "#5689ed"
    readonly property color green: "#3fd1a2"
    readonly property color amber: "#f3b75b"
    readonly property color red: "#f07179"
    readonly property color purple: "#a88cf2"
    readonly property color tcsYellow: "#ffd100"
    readonly property string mono: Qt.platform.os === "osx" ? "Menlo" : "monospace"

    function severityTone(severity) {
        return severity === "critical" || severity === "high" ? "red" : severity === "medium" ? "amber" : severity === "low" ? "blue" : "cyan"
    }
    function priorityTone(priority) {
        return priority === "high" ? "red" : priority === "elevated" ? "amber" : "blue"
    }
    function priorityColor(priority) {
        return priority === "high" ? red : priority === "elevated" ? amber : blue
    }
    function statusTone(status) {
        return status === "acknowledged" ? "green" : status === "escalated" ? "red" : status === "dismissed" ? "blue" : status === "superseded" ? "blue" : "amber"
    }
    function bandColor(band) {
        return band === "very_likely_scam" ? red : band === "suspicious" ? amber : band === "no_indications" ? green : "#9aa7b8"
    }
    function bandTone(band) {
        return band === "very_likely_scam" ? "red" : band === "suspicious" ? "amber" : band === "no_indications" ? "green" : "cyan"
    }
    function bandShort(band) {
        return band === "very_likely_scam" ? "Very likely" : band === "suspicious" ? "Suspicious" : band === "no_indications" ? "No indications" : "Can't judge yet"
    }
    function levelTone(level) {
        return level === "confirmed" ? "red" : level === "suspected" ? "amber" : level === "rejected" ? "green" : "blue"
    }
    function riskText(item) {
        if (!item) return "—"
        return (item.show_needle === false || item.band === "new") ? "?" : (item.risk_percent + "%")
    }
    function label(value) {
        if (!value) return "—"
        const s = String(value).replace(/_/g, " ")
        return s.charAt(0).toUpperCase() + s.slice(1)
    }
}
