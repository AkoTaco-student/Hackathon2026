import QtQuick
import QtQuick.Layouts

// Rounded panel (design .pn): slab title, muted subtitle. Children go into `content`.
Rectangle {
    id: root
    property string title: ""
    property string subtitle: ""
    property alias headerExtras: extras.data
    default property alias content: body.data
    property int padding: 16
    radius: 14
    color: Theme.panel
    border.color: Theme.border
    clip: true

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: root.padding
        anchors.topMargin: 14
        spacing: 8
        RowLayout {
            visible: root.title !== ""
            Layout.fillWidth: true
            ColumnLayout {
                spacing: 1
                Layout.fillWidth: true
                Text { text: root.title; color: Theme.text; font.family: Theme.slab; font.pixelSize: 17; font.weight: Font.Bold; elide: Text.ElideRight; Layout.fillWidth: true }
                Text { visible: root.subtitle !== ""; text: root.subtitle; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true }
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
