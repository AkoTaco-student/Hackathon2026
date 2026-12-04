import QtQuick

// Small chip. Tones: red, yellow (amber), grey (blue/cyan), ok (green), ai (purple), outline.
Rectangle {
    property string label: "STATUS"
    property string tone: "grey"
    readonly property string t: tone === "amber" ? "yellow" : tone === "green" ? "ok" : tone === "purple" ? "ai" : (tone === "blue" || tone === "cyan") ? "grey" : tone
    implicitWidth: badgeText.implicitWidth + 16
    implicitHeight: 20
    radius: 10
    color: t === "outline" ? "transparent" : Theme.toneBg(t)
    border.width: t === "outline" ? 1.5 : 0
    border.color: Theme.text
    Text {
        id: badgeText; anchors.centerIn: parent; text: label.toUpperCase()
        color: parent.t === "outline" ? Theme.text : Theme.toneFg(parent.t)
        font.family: Theme.sans; font.pixelSize: 10; font.weight: Font.Bold; font.letterSpacing: 0.4
    }
}
