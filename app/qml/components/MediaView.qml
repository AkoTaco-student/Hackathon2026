import QtQuick
import SentinelMedia

// Only loaded when the C++ SentinelMedia module is built (see EvidenceViewer.qml).
Item {
    id: root
    property string path: ""
    EvidenceView {
        anchors.fill: parent
        source: root.path
    }
}
