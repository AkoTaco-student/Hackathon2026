import QtQuick
import QtMultimedia

// Drop-in evidence viewer: VideoOutput + FFmpeg EvidencePlayer + status overlay.
// Used by the Swiss Sentinel dashboard through `import SentinelMedia`.
Item {
    id: root
    property alias source: player.source
    property alias loops: player.loops
    property alias player: player
    property bool showOverlay: true
    property color textColor: "#e7edf6"
    property color mutedColor: "#8b9bb0"

    Rectangle { anchors.fill: parent; color: "#05090f" }

    VideoOutput {
        id: output
        anchors.fill: parent
        fillMode: VideoOutput.PreserveAspectFit
    }

    EvidencePlayer {
        id: player
        videoSink: output.videoSink
        loops: true
        autoPlay: true
    }

    Text {
        anchors.centerIn: parent
        visible: player.status !== "playing" || player.framesPresented === 0
        width: parent.width - 40
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        color: player.status === "error" ? "#f07179" : root.mutedColor
        font.pixelSize: 11
        text: player.status === "error" ? ("Decoder error: " + player.errorString)
            : player.status === "loading" ? "Opening evidence…"
            : player.status === "idle" ? "No evidence selected"
            : player.status === "ended" ? "End of clip"
            : player.framesPresented === 0 ? "Decoding…" : ""
    }

    Rectangle {
        visible: root.showOverlay && player.framesPresented > 0
        anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.margins: 6
        radius: 4; color: "#a0000000"
        width: info.implicitWidth + 12; height: info.implicitHeight + 6
        Text {
            id: info
            anchors.centerIn: parent
            color: root.textColor
            font.pixelSize: 9
            font.family: "Menlo"
            text: player.codecName.toUpperCase() + "  " + player.videoWidth + "×" + player.videoHeight
                  + (player.stillImage ? "  still" : ("  " + player.positionSeconds.toFixed(1) + "s"
                     + (player.durationSeconds > 0 ? (" / " + player.durationSeconds.toFixed(1) + "s") : "")
                     + "  " + player.presentedFps.toFixed(0) + " fps"))
                  + "  · FFmpeg backend"
        }
    }
}
