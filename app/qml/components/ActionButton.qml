import QtQuick
import QtQuick.Layouts

Rectangle {
    id: root
    property string text: "Action"
    property color accent: Theme.cyan
    signal clicked()
    implicitWidth: label.implicitWidth + 24
    implicitHeight: 30
    radius: 6
    opacity: enabled ? 1 : 0.45
    color: mouse.containsMouse && enabled ? Qt.darker(accent, 2.4) : Qt.darker(accent, 3.2)
    border.color: Qt.darker(accent, 1.7)
    Text { id: label; anchors.centerIn: parent; text: root.text; color: root.accent; font.pixelSize: 10; font.weight: Font.DemiBold }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (root.enabled) root.clicked() }
}
