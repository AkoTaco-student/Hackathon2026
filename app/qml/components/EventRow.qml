import QtQuick
import QtQuick.Layouts

Item {
    id: root
    property var eventData: ({})
    property bool selected: false
    signal clicked()
    height: 47

    Rectangle {
        anchors.fill: parent
        radius: 5
        color: root.selected ? "#172d43" : rowMouse.containsMouse ? "#132337" : "transparent"
        border.color: root.selected ? "#28556e" : "transparent"
    }
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 8; anchors.rightMargin: 8
        spacing: 8
        ColumnLayout {
            Layout.preferredWidth: 210
            spacing: 2
            Text { text: root.eventData.event_type || "Unknown event"; color: "#dce5ef"; font.pixelSize: 9; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
            Text { text: root.eventData.primary_indicator || "No indicator"; color: "#73869c"; font.pixelSize: 8; elide: Text.ElideMiddle; Layout.fillWidth: true }
        }
        Text { text: root.eventData.organisation_short || "—"; color: "#aebdce"; font.pixelSize: 8; Layout.preferredWidth: 105; elide: Text.ElideRight }
        Rectangle {
            Layout.preferredWidth: 59; Layout.preferredHeight: 18; radius: 4
            color: root.eventData.severity === "high" ? "#3b222d" : root.eventData.severity === "medium" ? "#3a3021" : "#1c2e43"
            Text { anchors.centerIn: parent; text: (root.eventData.severity || "low").toUpperCase(); color: root.eventData.severity === "high" ? "#f28a91" : root.eventData.severity === "medium" ? "#f0c16d" : "#85b1ef"; font.pixelSize: 7; font.weight: Font.Bold }
        }
        Text { text: root.eventData.time_label || "—"; color: "#8495aa"; font.pixelSize: 8; Layout.fillWidth: true }
    }
    MouseArea { id: rowMouse; anchors.fill: parent; hoverEnabled: true; onClicked: root.clicked() }
}
