import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Consented member image, encrypted in the browser to the tcs-desk key.
// Decrypted locally on demand; WebP is decoded by the C++ FFmpeg backend (SentinelMedia)
// when it is built, otherwise by Qt's image plugin.
Rectangle {
    id: viewer
    property var evidence: bridge.currentEvidence
    property string viewState: bridge.evidenceState
    property var reportEvidence: null      // report.evidence from the hub (null = no consent / expired)
    radius: 12
    color: Theme.panelSoft
    border.color: Theme.borderSoft

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 8
        spacing: 6
        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            Text { text: "Member image"; color: Theme.text; font.family: Theme.slab; font.pixelSize: 13; font.weight: Font.Bold }
            Text {
                text: viewer.reportEvidence ? ("encrypted for tcs-desk · " + Math.round((viewer.reportEvidence.size_bytes || 0) / 1024) + " KB · deleted " + (viewer.reportEvidence.expires_at_label || "")) : ""
                color: Theme.faint; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true
            }
            StatusBadge {
                visible: viewer.viewState !== "idle"
                label: viewer.viewState === "ready" ? "verified" : viewer.viewState
                tone: viewer.viewState === "ready" ? "green" : viewer.viewState === "error" ? "red" : "cyan"
            }
        }
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Loader {
                id: ffmpegLoader
                anchors.fill: parent
                active: viewer.visible && viewer.viewState === "ready" && bridge.mediaModuleAvailable
                source: active ? "MediaView.qml" : ""
                onLoaded: item.path = Qt.binding(function() { return viewer.evidence.path || "" })
            }
            Image {
                anchors.fill: parent
                visible: viewer.viewState === "ready" && (!bridge.mediaModuleAvailable || ffmpegLoader.status === Loader.Error)
                source: visible ? (viewer.evidence.url || "") : ""
                fillMode: Image.PreserveAspectFit
                asynchronous: true
                cache: false
            }
            Column {
                anchors.centerIn: parent
                width: parent.width - 24
                spacing: 10
                visible: viewer.viewState !== "ready"
                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    color: viewer.viewState === "error" ? Theme.red : Theme.muted
                    font.pixelSize: 12
                    text: !viewer.reportEvidence ? "No image stored: the member did not consent, or it was deleted after the retention period. The analysis ran on an in-memory copy only."
                        : viewer.viewState === "loading" ? "Downloading over mTLS and decrypting with the tcs-desk key…"
                        : viewer.viewState === "error" ? ("Evidence rejected: " + (viewer.evidence.error || "unknown error"))
                        : "The hub stores this image but cannot open it. Decrypt it here, on the Desk workstation."
                }
                ActionButton {
                    anchors.horizontalCenter: parent.horizontalCenter
                    visible: !!viewer.reportEvidence && viewer.viewState !== "loading"
                    text: "Decrypt & verify"
                    kind: "primary"
                    onClicked: bridge.openEvidence()
                }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: 4
            visible: viewer.viewState === "ready"
            Repeater {
                model: viewer.evidence.verification || []
                delegate: Rectangle {
                    radius: 9; color: Theme.greenBg
                    width: vt.implicitWidth + 10; height: 17
                    Text { id: vt; anchors.centerIn: parent; text: "✓ " + modelData; color: Theme.green; font.pixelSize: 11 }
                }
            }
        }
    }
}
