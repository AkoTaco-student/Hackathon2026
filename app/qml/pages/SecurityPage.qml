import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// Trust model, keys, data retention and every rejected request.
Item {
    id: page
    readonly property var pipe: bridge.pipeline || ({})

    RowLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 14

        ColumnLayout {
            Layout.preferredWidth: 620
            Layout.fillHeight: true
            spacing: 14

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 330
                title: "Encryption: who can read what"
                subtitle: "Two independent envelopes per submission (SSEV1: ECDH-ES P-256 + HKDF-SHA256 + AES-256-GCM)"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 7
                    Repeater {
                        model: [
                            {k: "1. In the browser", v: "EXIF/GPS stripped by re-rendering; image compressed as lossless WebP (QR codes, text, screenshots) or lossy WebP (plain photos)."},
                            {k: "2. Analysis envelope", v: "Sealed to the hub key (" + ((page.pipe.keys || {}).hub || "?") + "). Opened in RAM only; names, addresses, card numbers masked before the rules engine or Apertus see it. Never written to disk."},
                            {k: "3. Evidence envelope", v: "Only with consent. Sealed to the TCS Desk key (" + ((page.pipe.keys || {}).desk || "?") + "). The hub stores ciphertext it cannot open, deletes it after " + ((page.pipe.evidence || {}).retention_days || "?") + " days."},
                            {k: "4. Replies", v: "Every hub → member message is sealed to the member's per-session browser key. Anonymous: no account, phone or e-mail."},
                            {k: "5. Desk access", v: "Mutual TLS (client certificate tcs-desk) + an ECDSA signature on every request, with nonce and timestamp against replay."},
                            {k: "6. Replay & abuse", v: "Member envelopes carry a nonce and timestamp (" + 300 + " s window); sessions are rate-limited; evidence envelopes must be addressed to tcs-desk only."}
                        ]
                        delegate: RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            Text { text: modelData.k; color: Theme.cyan; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.preferredWidth: 130; Layout.alignment: Qt.AlignTop }
                            Text { text: modelData.v; color: Theme.text; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "Pipeline"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 6
                    Repeater {
                        model: [
                            {k: "Member app", v: page.pipe.member_listener || "—"},
                            {k: "Desk API", v: page.pipe.desk_listener || "—"},
                            {k: "Apertus AI", v: (page.pipe.ai || {}).online ? ((page.pipe.ai || {}).model + " on our own server (" + ((page.pipe.ai || {}).device || "?") + ", adapter " + ((page.pipe.ai || {}).adapter || "—") + ") · " + (page.pipe.ai || {}).calls + " calls, " + (page.pipe.ai || {}).errors + " errors · text only, no outside AI service") : ((page.pipe.ai || {}).enabled ? "model server not running: rules + community engine answer alone" : "disabled (AI_ENABLED=false)")},
                            {k: "OCR / QR", v: (page.pipe.ocr || {}).enabled ? ("tesseract " + ((page.pipe.ocr || {}).available === false ? "NOT FOUND" : "ok") + " (" + (page.pipe.ocr || {}).languages + ") · OpenCV QR + Swiss QR-bill parser") : "OCR off · OpenCV QR only"},
                            {k: "Stored evidence", v: ((page.pipe.evidence || {}).count || 0) + " image(s), " + Math.round(((page.pipe.evidence || {}).bytes || 0) / 1024) + " KB ciphertext, recipient " + ((page.pipe.evidence || {}).recipient || "")},
                            {k: "Decrypted on this Desk", v: "only on demand, cached until the Desk closes (then wiped)"},
                            {k: "Live member streams", v: String(page.pipe.member_streams || 0)}
                        ]
                        delegate: RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            Text { text: modelData.k; color: Theme.muted; font.pixelSize: 13; Layout.preferredWidth: 140 }
                            Text { text: modelData.v; color: Theme.text; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                    }
                    Item { Layout.fillHeight: true }
                }
            }
        }

        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: "Rejected requests"
            subtitle: "Tampered, replayed or wrongly addressed envelopes and unauthorised Desk calls (try: scripts/sentinel.sh attack)"
            ListView {
                id: rejList
                anchors.fill: parent
                clip: true
                spacing: 4
                model: bridge.rejections
                delegate: Rectangle {
                    width: rejList.width
                    implicitHeight: 44
                    radius: 6
                    color: Theme.redBg; border.color: Theme.red
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 6
                        spacing: 2
                        RowLayout {
                            StatusBadge { label: modelData["interface"]; tone: modelData["interface"] === "desk" ? "red" : "amber" }
                            Text { text: modelData.who || "anonymous"; color: Theme.muted; font.pixelSize: 12 }
                            Item { Layout.fillWidth: true }
                            Text { text: modelData.at_label || ""; color: Theme.faint; font.pixelSize: 12 }
                        }
                        Text { text: modelData.reason; color: Theme.text; font.pixelSize: 13; elide: Text.ElideRight; Layout.fillWidth: true }
                    }
                }
            }
            Text { anchors.centerIn: parent; visible: rejList.count === 0; text: "No rejected requests."; color: Theme.faint; font.pixelSize: 13 }
        }
    }
}
