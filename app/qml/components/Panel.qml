import QtQuick
import QtQuick.Layouts

// Rounded dashboard panel with an optional title row. Children go into `content`.
Rectangle {
    id: root
    property string title: ""
    property string subtitle: ""
    property alias headerExtras: extras.data
    default property alias content: body.data
    property int padding: 15
    radius: 9
    color: Theme.panel
    border.color: Theme.border

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: root.padding
        spacing: 10
        RowLayout {
            visible: root.title !== ""
            Layout.fillWidth: true
            ColumnLayout {
                spacing: 2
                Layout.fillWidth: true
                Text { text: root.title; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                Text { visible: root.subtitle !== ""; text: root.subtitle; color: Theme.muted; font.pixelSize: 9; elide: Text.ElideRight; Layout.fillWidth: true }
            }
            RowLayout { id: extras; spacing: 6 }
        }
        Item {
            id: body
            Layout.fillWidth: true
            Layout.fillHeight: true
        }
    }
}
