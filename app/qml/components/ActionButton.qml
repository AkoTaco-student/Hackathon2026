import QtQuick

// Pill button (design: yellow primary, outlined secondary, red for "Scam", green outline for "Genuine", violet for AI).
Rectangle {
    id: root
    property string text: "Action"
    property string kind: ""                 // primary | outline | danger | ok | ai ; "" = derived from accent
    property color accent: Theme.text        // legacy: Theme.tcsYellow -> primary, Theme.red -> danger
    property bool compact: false
    signal clicked()
    readonly property string k: kind !== "" ? kind
        : (Qt.colorEqual(accent, Theme.tcsYellow) ? "primary" : Qt.colorEqual(accent, Theme.red) ? "danger"
        : Qt.colorEqual(accent, Theme.green) ? "ok" : Qt.colorEqual(accent, Theme.purple) ? "ai" : "outline")
    implicitWidth: label.implicitWidth + (compact ? 22 : 30)
    implicitHeight: compact ? 30 : 36
    radius: height / 2
    opacity: enabled ? (mouse.containsMouse ? 0.85 : 1) : 0.4
    color: k === "primary" ? Theme.tcsYellow : k === "danger" ? Theme.red : k === "ai" ? Theme.purpleBg : "transparent"
    border.width: 1.5
    border.color: k === "primary" ? Theme.tcsYellow : k === "danger" ? Theme.red : k === "ok" ? Theme.green : k === "ai" ? Theme.purple : Theme.text
    Text {
        id: label
        anchors.centerIn: parent
        text: root.text
        color: root.k === "primary" ? Theme.onYellow : root.k === "danger" ? "#FFFFFF" : root.k === "ok" ? Theme.green : root.k === "ai" ? Theme.purple : Theme.text
        font.family: Theme.slab; font.pixelSize: root.compact ? 12 : 13; font.weight: Font.Bold
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (root.enabled) root.clicked() }
}
