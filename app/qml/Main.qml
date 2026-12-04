import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "pages"

ApplicationWindow {
    id: window
    width: 1680
    height: 1020
    minimumWidth: 1360
    minimumHeight: 800
    visible: true
    title: "TCS Intelligence Desk · Swiss Sentinel"
    color: Theme.canvas

    readonly property string activeSection: bridge.page
    readonly property var sections: [
        {label: "Overview", glyph: "◫", hint: "Volume, community, learning"},
        {label: "Desk queue", glyph: "?", hint: "Can't judge yet · disputed"},
        {label: "Campaigns", glyph: "⌁", hint: "Emerging & confirmed"},
        {label: "Learning", glyph: "✎", hint: "Corrections → rules"},
        {label: "Security", glyph: "⛨", hint: "Keys, envelopes, rejections"}
    ]
    readonly property bool hubUp: (bridge.connection || {}).hub === "connected"
    readonly property bool streamUp: (bridge.connection || {}).stream === "live"

    function go(section) { bridge.setPage(section) }
    function badgeFor(label) {
        const q = bridge.queueCounts || {}
        if (label === "Desk queue") return (q.new || 0) + (q.disputed || 0)
        if (label === "Campaigns") return q.emerging || 0
        return 0
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // Navigation rail ----------------------------------------------------------
        Rectangle {
            Layout.preferredWidth: 240
            Layout.fillHeight: true
            color: Theme.sidebar
            border.color: Theme.borderSoft
            border.width: 1

            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: 18; anchors.rightMargin: 18; anchors.topMargin: 22; anchors.bottomMargin: 18
                spacing: 0

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 11
                    Rectangle {
                        width: 44; height: 34; radius: 6
                        color: Theme.tcsYellow
                        Text { anchors.centerIn: parent; text: "TCS"; color: "#16181d"; font.pixelSize: 14; font.weight: Font.Black }
                    }
                    ColumnLayout {
                        spacing: 0
                        Text { text: "INTELLIGENCE DESK"; color: Theme.text; font.pixelSize: 12; font.weight: Font.Bold; font.letterSpacing: 1.2 }
                        Text { text: "Digital Assistance · scam check"; color: Theme.faint; font.pixelSize: 9 }
                    }
                }

                Rectangle { Layout.fillWidth: true; Layout.topMargin: 24; Layout.bottomMargin: 20; height: 1; color: Theme.borderSoft }
                Text { text: "WORKSPACE"; color: Theme.faint; font.pixelSize: 9; font.weight: Font.Bold; font.letterSpacing: 1.5; Layout.bottomMargin: 9 }

                Repeater {
                    model: window.sections
                    delegate: Item {
                        id: navItem
                        Layout.fillWidth: true
                        Layout.preferredHeight: 50
                        readonly property bool current: window.activeSection === modelData.label
                        readonly property int badge: window.badgeFor(modelData.label)
                        Rectangle {
                            anchors.fill: parent; radius: 7
                            color: navItem.current ? "#162b40" : "transparent"
                            border.color: navItem.current ? "#244c63" : "transparent"
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12; anchors.rightMargin: 10
                            spacing: 12
                            Text { text: modelData.glyph; color: navItem.current ? Theme.tcsYellow : Theme.muted; font.pixelSize: 19; Layout.preferredWidth: 20; horizontalAlignment: Text.AlignHCenter }
                            ColumnLayout {
                                spacing: 1
                                Text { text: modelData.label; color: navItem.current ? Theme.text : "#b0bdcd"; font.pixelSize: 12; font.weight: navItem.current ? Font.DemiBold : Font.Medium }
                                Text { text: modelData.hint; color: Theme.faint; font.pixelSize: 9 }
                            }
                            Item { Layout.fillWidth: true }
                            Rectangle {
                                visible: navItem.badge > 0
                                width: 24; height: 17; radius: 8; color: "#3b222d"
                                Text { anchors.centerIn: parent; text: String(navItem.badge); color: Theme.red; font.pixelSize: 9; font.weight: Font.Bold }
                            }
                        }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: window.go(modelData.label) }
                    }
                }

                Item { Layout.fillHeight: true }

                Rectangle {
                    Layout.fillWidth: true
                    radius: 9
                    color: "#101f30"
                    border.color: Theme.border
                    implicitHeight: healthCol.implicitHeight + 24
                    ColumnLayout {
                        id: healthCol
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 6
                        Text { text: "PIPELINE"; color: Theme.muted; font.pixelSize: 9; font.weight: Font.Bold; font.letterSpacing: 1 }
                        Repeater {
                            model: [
                                {k: "Hub (mTLS)", ok: window.hubUp},
                                {k: "Live stream", ok: window.streamUp},
                                {k: "OCR + QR", ok: ((bridge.pipeline || {}).ocr || {}).available !== false},
                                {k: "Apertus AI", ok: !!((bridge.pipeline || {}).ai || {}).configured, optional: true},
                                {k: "FFmpeg renderer", ok: bridge.mediaModuleAvailable, optional: true}
                            ]
                            delegate: RowLayout {
                                Layout.fillWidth: true
                                Rectangle { width: 7; height: 7; radius: 4; color: modelData.ok ? Theme.green : modelData.optional ? Theme.amber : Theme.red }
                                Text { text: modelData.k; color: Theme.text; font.pixelSize: 10; Layout.fillWidth: true }
                                Text { text: modelData.ok ? "ok" : modelData.optional ? "off" : "down"; color: Theme.faint; font.pixelSize: 9 }
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.topMargin: 14
                    spacing: 9
                    Rectangle { width: 30; height: 30; radius: 15; color: "#26364d"; Text { anchors.centerIn: parent; text: "EX"; color: "#c8d5e5"; font.pixelSize: 10; font.weight: Font.Bold } }
                    ColumnLayout {
                        spacing: 1
                        Text { text: "TCS expert workstation"; color: Theme.text; font.pixelSize: 10; font.weight: Font.DemiBold }
                        Text { text: "identity tcs-desk"; color: Theme.faint; font.pixelSize: 9; font.family: Theme.mono }
                    }
                }
            }
        }

        // Workspace -------------------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 62
                color: Theme.canvas
                border.color: Theme.borderSoft
                border.width: 1
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 24; anchors.rightMargin: 22
                    spacing: 8
                    Text { text: window.activeSection; color: Theme.text; font.pixelSize: 17; font.weight: Font.DemiBold }
                    Rectangle { width: 1; height: 23; color: Theme.border; Layout.leftMargin: 8; Layout.rightMargin: 5 }
                    Text { text: "TCS Digital Assistance  /  " + bridge.deskUrl; color: Theme.muted; font.pixelSize: 10 }
                    Item { Layout.fillWidth: true }
                    Rectangle {
                        radius: 6
                        color: window.streamUp ? "#10263a" : "#2e2416"
                        border.color: window.streamUp ? "#1d4960" : "#6b5223"
                        Layout.preferredWidth: modeText.implicitWidth + 34; Layout.preferredHeight: 29
                        RowLayout {
                            anchors.centerIn: parent; spacing: 7
                            Rectangle { width: 6; height: 6; radius: 3; color: window.streamUp ? Theme.green : Theme.amber }
                            Text { id: modeText; text: window.streamUp ? "LIVE · mTLS" : String((bridge.connection || {}).hub || "offline").toUpperCase(); color: window.streamUp ? Theme.cyan : Theme.amber; font.pixelSize: 9; font.weight: Font.Bold; font.letterSpacing: 0.8 }
                        }
                    }
                    ActionButton { text: "Member app ↗"; accent: Theme.tcsYellow; onClicked: bridge.openMemberApp() }
                    ActionButton { text: "⟳"; accent: Theme.muted; onClicked: bridge.refresh() }
                }
            }

            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: Math.max(0, window.sections.findIndex(s => s.label === window.activeSection))
                OverviewPage {}
                DeskPage {}
                CampaignsPage {}
                LearningPage {}
                SecurityPage {}
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 30
                color: "#0a1220"
                border.color: Theme.borderSoft
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 24; anchors.rightMargin: 22
                    Text { text: "SWISS SENTINEL · TCS INTELLIGENCE DESK · prototype with synthetic data"; color: Theme.faint; font.pixelSize: 8; font.letterSpacing: 1.1 }
                    Item { Layout.fillWidth: true }
                    Text { text: bridge.notice; color: Theme.muted; font.pixelSize: 9; elide: Text.ElideRight; Layout.maximumWidth: 1000 }
                }
            }
        }
    }

    Shortcut { sequence: "Ctrl+R"; onActivated: bridge.refresh() }
    Shortcut { sequence: "Escape"; onActivated: window.go("Overview") }
}
