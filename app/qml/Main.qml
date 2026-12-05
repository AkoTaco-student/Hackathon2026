import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "pages"

// TCS Expert Desk (design/screens/expert-desk-v2.html): sidebar, header, pages. Light and dark.
ApplicationWindow {
    id: window
    width: 1600
    height: 980
    minimumWidth: 1360
    minimumHeight: 800
    visible: true
    title: "TCS Expert Desk · Swiss Sentinel"
    color: Theme.canvas

    Binding { target: Theme; property: "dark"; value: bridge.darkMode }

    property real speed: 1
    readonly property string activeSection: bridge.page === "Desk queue" ? "Cases" : bridge.page
    readonly property var ov: bridge.overview || {}
    readonly property var pipe: bridge.pipeline || {}
    readonly property bool hubUp: (bridge.connection || {}).hub === "connected"
    readonly property bool streamUp: (bridge.connection || {}).stream === "live"
    readonly property var health: [
        {k: "Hub", ok: hubUp},
        {k: "Live stream", ok: streamUp},
        {k: "OCR + QR", ok: hubUp && (pipe.ocr || {}).available !== false},
        {k: (pipe.ai || {}).online ? "Apertus 8B · TCS" : "Apertus AI", ok: !!(pipe.ai || {}).online && !!(pipe.ai || {}).threat_ready, optional: true},
        {k: "Renderer", ok: bridge.mediaModuleAvailable, optional: true}
    ]
    readonly property int healthOk: health.filter(h => h.ok).length
    readonly property var sections: [
        {label: "Overview", hint: "Volume, community, learning", glyph: "▦"},
        {label: "Cases", hint: "Expert queue by priority", glyph: "☰"},
        {label: "Event stream", hint: "Live events, audit log", glyph: "≋"},
        {label: "Campaigns", hint: "Emerging & confirmed", glyph: "◎"},
        {label: "Learning", hint: "Corrections → rules", glyph: "✎"},
        {label: "Evidence", hint: "Consented images", glyph: "▣"},
        {label: "Security", hint: "Keys, envelopes, rejections", glyph: "⛨"}
    ]

    function go(section) { bridge.setPage(section) }
    function badgeFor(label) {
        if (label === "Cases") return {n: ov.waiting_expert || 0, red: (ov.urgent || 0) > 0}
        if (label === "Campaigns") return {n: (ov.emerging || 0) + (ov.confirmed || 0), red: false}
        if (label === "Evidence") return {n: (bridge.evidenceList || []).length, red: false}
        return {n: 0, red: false}
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // ---------------------------------------------------------------- sidebar
        Rectangle {
            Layout.preferredWidth: 248
            Layout.fillHeight: true
            color: Theme.sidebar
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.border }

            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.topMargin: 18; anchors.bottomMargin: 16
                spacing: 10

                RowLayout {
                    spacing: 10
                    Image { source: "assets/tcs-logo.png"; Layout.preferredWidth: 46; Layout.preferredHeight: 46; fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true }
                    ColumnLayout {
                        spacing: 0
                        Text { text: "Expert Desk"; color: Theme.text; font.family: Theme.slab; font.pixelSize: 16; font.weight: Font.Bold }
                        Text { text: "DIGITAL ASSISTANCE"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 11; font.weight: Font.Bold; font.letterSpacing: 0.9 }
                    }
                }

                SectionLabel { text: "Workspace"; Layout.topMargin: 6; Layout.leftMargin: 6 }

                Repeater {
                    model: window.sections
                    delegate: Rectangle {
                        id: navItem
                        Layout.fillWidth: true
                        Layout.preferredHeight: 50
                        readonly property bool current: window.activeSection === modelData.label
                        readonly property var badge: window.badgeFor(modelData.label)
                        radius: 25
                        color: current ? Theme.tcsYellow : navMouse.containsMouse ? Theme.panelSoft : "transparent"
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12; anchors.rightMargin: 10
                            spacing: 11
                            Text { text: modelData.glyph; color: navItem.current ? Theme.onYellow : Theme.text; font.pixelSize: 17; Layout.preferredWidth: 20; horizontalAlignment: Text.AlignHCenter }
                            ColumnLayout {
                                spacing: 0
                                Layout.fillWidth: true
                                Text { text: modelData.label; color: navItem.current ? Theme.onYellow : Theme.text; font.family: Theme.slab; font.pixelSize: 14; font.weight: Font.Bold }
                                Text { text: modelData.hint; color: navItem.current ? "#3A3A3A" : Theme.muted; font.family: Theme.sans; font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true }
                            }
                            Rectangle {
                                visible: navItem.badge.n > 0
                                implicitWidth: Math.max(22, badgeText.implicitWidth + 14); implicitHeight: 20; radius: 10
                                color: navItem.badge.red ? Theme.red : Theme.panelSoft
                                Text { id: badgeText; anchors.centerIn: parent; text: String(navItem.badge.n); color: navItem.badge.red ? "#FFFFFF" : Theme.text; font.family: Theme.sans; font.pixelSize: 12; font.weight: Font.Bold }
                            }
                        }
                        MouseArea { id: navMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: window.go(modelData.label) }
                    }
                }

                Item { Layout.fillHeight: true }

                // pipeline health
                Rectangle {
                    Layout.fillWidth: true
                    radius: 14
                    color: Theme.panelSoft
                    implicitHeight: healthCol.implicitHeight + 24
                    ColumnLayout {
                        id: healthCol
                        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 12
                        spacing: 4
                        SectionLabel { text: "Pipeline health" }
                        RowLayout {
                            Text { text: window.streamUp ? "Live" : window.hubUp ? "Polling" : "Offline"; color: Theme.text; font.family: Theme.slab; font.pixelSize: 16; font.weight: Font.Bold; Layout.fillWidth: true }
                            Text { text: window.healthOk + "/" + window.health.length; color: Theme.text; font.family: Theme.slab; font.pixelSize: 16; font.weight: Font.Bold }
                        }
                        Rectangle {
                            Layout.fillWidth: true; height: 6; radius: 3; color: Theme.border
                            Rectangle { width: parent.width * window.healthOk / window.health.length; height: parent.height; radius: 3; color: Theme.tcsYellow }
                        }
                        Repeater {
                            model: window.health
                            delegate: RowLayout {
                                Layout.fillWidth: true
                                Text { text: modelData.k; color: Theme.text; font.family: Theme.sans; font.pixelSize: 13; Layout.fillWidth: true }
                                Text {
                                    text: modelData.ok ? "ok" : modelData.optional ? "off" : "down"
                                    color: modelData.ok ? Theme.text : modelData.optional ? Theme.faint : Theme.red
                                    font.family: Theme.sans; font.pixelSize: 13; font.weight: Font.Bold
                                }
                            }
                        }
                    }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
                RowLayout {
                    spacing: 10
                    Rectangle {
                        width: 34; height: 34; radius: 17; color: Theme.panelSoft
                        Text { anchors.centerIn: parent; text: "EX"; color: Theme.text; font.family: Theme.slab; font.pixelSize: 13; font.weight: Font.Bold }
                    }
                    ColumnLayout {
                        spacing: 0
                        Text { text: "TCS expert workstation"; color: Theme.text; font.family: Theme.slab; font.pixelSize: 13; font.weight: Font.Bold }
                        Text { text: "identity tcs-desk · mTLS"; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12 }
                    }
                }
            }
        }

        // ---------------------------------------------------------------- workspace
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 66
                color: Theme.panel
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 24; anchors.rightMargin: 24
                    spacing: 8
                    Text { text: window.activeSection; color: Theme.text; font.family: Theme.slab; font.pixelSize: 24; font.weight: Font.Bold }
                    Rectangle { width: 1; height: 22; color: Theme.border; Layout.leftMargin: 8; Layout.rightMargin: 6 }
                    Text { text: "TCS Digital Assistance · " + ((bridge.connection || {}).last_update ? "updated " + bridge.connection.last_update : ""); color: Theme.muted; font.family: Theme.sans; font.pixelSize: 13; elide: Text.ElideRight; Layout.fillWidth: true }

                    Rectangle {
                        implicitWidth: liveRow.implicitWidth + 26; implicitHeight: 36; radius: 18
                        color: "transparent"; border.width: 1.5
                        border.color: window.streamUp ? Theme.green : Theme.red
                        RowLayout {
                            id: liveRow; anchors.centerIn: parent; spacing: 7
                            Rectangle { width: 8; height: 8; radius: 4; color: window.streamUp ? Theme.green : Theme.red }
                            Text { text: window.streamUp ? "LIVE · mTLS" : String((bridge.connection || {}).hub || "offline").toUpperCase(); color: window.streamUp ? Theme.green : Theme.red; font.family: Theme.slab; font.pixelSize: 13; font.weight: Font.Bold }
                        }
                    }
                    ActionButton {
                        text: bridge.scenarioRunning ? "■ Stop scenario" : "▶ Run scenario"
                        kind: "primary"
                        onClicked: bridge.scenarioRunning ? bridge.stopScenario() : bridge.startScenario(window.speed, false)
                    }
                    ActionButton {
                        text: "×" + window.speed
                        enabled: !bridge.scenarioRunning
                        onClicked: window.speed = window.speed === 1 ? 4 : window.speed === 4 ? 10 : 1
                    }
                    ActionButton { text: "Member app ↗"; onClicked: bridge.openMemberApp() }
                    ActionButton { text: Theme.dark ? "☀" : "☾"; compact: true; onClicked: bridge.setDarkMode(!bridge.darkMode) }
                    ActionButton { text: "⟳"; compact: true; onClicked: bridge.refresh() }
                }
            }

            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: Math.max(0, window.sections.findIndex(s => s.label === window.activeSection))
                OverviewPage {}
                CasesPage {}
                EventStreamPage {}
                CampaignsPage {}
                LearningPage {}
                EvidencePage {}
                SecurityPage {}
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 30
                color: Theme.panel
                Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: Theme.border }
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 24; anchors.rightMargin: 24
                    Text { text: "Swiss Sentinel prototype · synthetic data"; color: Theme.faint; font.family: Theme.sans; font.pixelSize: 11 }
                    Item { Layout.fillWidth: true }
                    Text { text: bridge.notice; color: Theme.muted; font.family: Theme.sans; font.pixelSize: 12; elide: Text.ElideRight; Layout.maximumWidth: 1000 }
                }
            }
        }
    }

    Shortcut { sequence: "Ctrl+R"; onActivated: bridge.refresh() }
    Shortcut { sequence: "Ctrl+D"; onActivated: bridge.setDarkMode(!bridge.darkMode) }
    Shortcut { sequence: "Escape"; onActivated: window.go("Overview") }
}
