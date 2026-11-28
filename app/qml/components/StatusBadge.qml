import QtQuick
import QtQuick.Controls

Rectangle {
    property string label: "STATUS"
    property string tone: "blue"
    readonly property color toneColor: tone === "red" ? "#f07179" : tone === "amber" ? "#f3b75b" : tone === "green" ? "#3fd1a2" : tone === "cyan" ? "#36c6d9" : "#79a8f8"
    implicitWidth: badgeText.implicitWidth + 16
    implicitHeight: 21
    radius: 4
    color: Qt.darker(toneColor, 3.0)
    border.color: Qt.darker(toneColor, 1.9)
    Text { id: badgeText; anchors.centerIn: parent; text: label.toUpperCase(); color: parent.toneColor; font.pixelSize: 7; font.weight: Font.Bold; font.letterSpacing: 0.7 }
}
