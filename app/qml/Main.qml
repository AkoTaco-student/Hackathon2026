import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ApplicationWindow {
    id: window
    width: 1600
    height: 1000
    minimumWidth: 1180
    minimumHeight: 760
    visible: true
    title: "Swiss Sentinel | Collective Cyber Early Warning"
    color: theme.canvas

    QtObject {
        id: theme
        readonly property color canvas: "#080f1b"
        readonly property color sidebar: "#0b1423"
        readonly property color panel: "#101c2d"
        readonly property color panelRaised: "#142238"
        readonly property color panelSoft: "#0d1929"
        readonly property color border: "#203148"
        readonly property color borderSoft: "#18283b"
        readonly property color text: "#e7edf6"
        readonly property color muted: "#8b9bb0"
        readonly property color faint: "#5f7188"
        readonly property color cyan: "#36c6d9"
        readonly property color blue: "#5689ed"
        readonly property color green: "#3fd1a2"
        readonly property color amber: "#f3b75b"
        readonly property color red: "#f07179"
        readonly property color purple: "#a88cf2"
    }

    property string activeSection: "Overview"
    property bool detailsOpen: true
    property bool showReplayBanner: true

    Rectangle {
        anchors.fill: parent
        color: theme.canvas
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // Left navigation rail ------------------------------------------------
        Rectangle {
            Layout.preferredWidth: 236
            Layout.fillHeight: true
            color: theme.sidebar
            border.color: theme.borderSoft
            border.width: 1

            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: 18
                anchors.rightMargin: 18
                anchors.topMargin: 22
                anchors.bottomMargin: 18
                spacing: 0

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 11
                    Rectangle {
                        width: 39; height: 39; radius: 11
                        color: "#16354a"
                        border.color: "#28647a"
                        Text { anchors.centerIn: parent; text: "S"; color: theme.cyan; font.pixelSize: 23; font.weight: Font.DemiBold }
                    }
                    ColumnLayout {
                        spacing: 0
                        Text { text: "SWISS SENTINEL"; color: theme.text; font.pixelSize: 13; font.weight: Font.Bold; font.letterSpacing: 1.4 }
                        Text { text: "COLLECTIVE DEFENCE"; color: theme.faint; font.pixelSize: 9; font.letterSpacing: 1.1 }
                    }
                }

                Rectangle { Layout.fillWidth: true; Layout.topMargin: 24; Layout.bottomMargin: 20; height: 1; color: theme.borderSoft }

                Text { text: "WORKSPACE"; color: theme.faint; font.pixelSize: 9; font.weight: Font.Bold; font.letterSpacing: 1.5; Layout.bottomMargin: 9 }
                Repeater {
                    model: [
                        {label:"Overview", glyph:"◫", hint:"Network status"},
                        {label:"Incidents", glyph:"⌁", hint:"Correlated campaigns"},
                        {label:"Event stream", glyph:"⇄", hint:"Incoming signals"},
                        {label:"Organisations", glyph:"▦", hint:"Participating SMEs"},
                        {label:"Evidence packages", glyph:"▤", hint:"Multimodal evidence"}
                    ]
                    delegate: Item {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 49
                        Rectangle {
                            anchors.fill: parent
                            radius: 7
                            color: activeSection === modelData.label ? "#162b40" : "transparent"
                            border.color: activeSection === modelData.label ? "#244c63" : "transparent"
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12; anchors.rightMargin: 10
                            spacing: 12
                            Text { text: modelData.glyph; color: activeSection === modelData.label ? theme.cyan : theme.muted; font.pixelSize: 20; Layout.preferredWidth: 20; horizontalAlignment: Text.AlignHCenter }
                            ColumnLayout {
                                spacing: 1
                                Text { text: modelData.label; color: activeSection === modelData.label ? theme.text : "#b0bdcd"; font.pixelSize: 12; font.weight: activeSection === modelData.label ? Font.DemiBold : Font.Medium }
                                Text { text: modelData.hint; color: theme.faint; font.pixelSize: 9 }
                            }
                            Item { Layout.fillWidth: true }
                            Rectangle { visible: activeSection === modelData.label; width: 4; height: 20; radius: 2; color: theme.cyan }
                        }
                        MouseArea { anchors.fill: parent; onClicked: { activeSection = modelData.label; bridge.setPage(modelData.label) } }
                    }
                }

                Item { Layout.fillHeight: true }

                Rectangle {
                    Layout.fillWidth: true
                    radius: 9
                    color: "#101f30"
                    border.color: theme.border
                    implicitHeight: 121
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 13
                        spacing: 7
                        RowLayout {
                            Text { text: "NETWORK HEALTH"; color: theme.muted; font.pixelSize: 9; font.weight: Font.Bold; font.letterSpacing: 1 }
                            Item { Layout.fillWidth: true }
                            Rectangle { width: 6; height: 6; radius: 3; color: theme.green }
                        }
                        RowLayout {
                            Text { text: "All systems"; color: theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                            Item { Layout.fillWidth: true }
                            Text { text: "98.7%"; color: theme.green; font.pixelSize: 13; font.weight: Font.Bold }
                        }
                        Rectangle { Layout.fillWidth: true; height: 5; radius: 3; color: "#24384b"; Rectangle { width: parent.width * 0.987; height: parent.height; radius: 3; color: theme.green } }
                        Text { text: "Broker · Correlator · Evidence API"; color: theme.faint; font.pixelSize: 9 }
                        Text { text: "DEMO ENVIRONMENT"; color: theme.amber; font.pixelSize: 8; font.letterSpacing: 1.3; font.weight: Font.Bold }
                    }
                }

                RowLayout {
                    Layout.topMargin: 17
                    spacing: 9
                    Rectangle { width: 30; height: 30; radius: 15; color: "#26364d"; Text { anchors.centerIn: parent; text: "AO"; color: "#c8d5e5"; font.pixelSize: 10; font.weight: Font.Bold } }
                    ColumnLayout {
                        spacing: 1
                        Text { text: "Operator workspace"; color: theme.text; font.pixelSize: 10; font.weight: Font.DemiBold }
                        Text { text: "Local demonstration"; color: theme.faint; font.pixelSize: 9 }
                    }
                    Item { Layout.fillWidth: true }
                    Text { text: "⋯"; color: theme.muted; font.pixelSize: 20 }
                }
            }
        }

        // Main workspace ------------------------------------------------------
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: theme.canvas

            ColumnLayout {
                anchors.fill: parent
                spacing: 0

                // Top header
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 66
                    color: theme.canvas
                    border.color: theme.borderSoft
                    border.width: 1
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 27; anchors.rightMargin: 28
                        Text { text: activeSection; color: theme.text; font.pixelSize: 17; font.weight: Font.DemiBold }
                        Rectangle { width: 1; height: 23; color: theme.border; Layout.leftMargin: 8; Layout.rightMargin: 5 }
                        Text { text: "Switzerland  /  Collective network"; color: theme.muted; font.pixelSize: 10 }
                        Item { Layout.fillWidth: true }
                        Rectangle {
                            radius: 6; color: "#10263a"; border.color: "#1d4960"
                            Layout.preferredWidth: 116; Layout.preferredHeight: 29
                            RowLayout { anchors.centerIn: parent; spacing: 7
                                Rectangle { width: 6; height: 6; radius: 3; color: theme.cyan }
                                Text { text: "REPLAY MODE"; color: theme.cyan; font.pixelSize: 9; font.weight: Font.Bold; font.letterSpacing: 0.8 }
                            }
                        }
                        Rectangle { width: 1; height: 23; color: theme.border; Layout.leftMargin: 9; Layout.rightMargin: 6 }
                        Text { text: "⌕"; color: theme.muted; font.pixelSize: 22 }
                        Text { text: "◷"; color: theme.muted; font.pixelSize: 19; Layout.leftMargin: 11 }
                        Rectangle { width: 7; height: 7; radius: 4; color: theme.red; Layout.leftMargin: 1 }
                    }
                }

                ScrollView {
                    id: mainScroll
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    ScrollBar.vertical.policy: ScrollBar.AsNeeded
                    contentWidth: availableWidth

                    ColumnLayout {
                        x: 27
                        width: Math.max(0, mainScroll.availableWidth - 54)
                        spacing: 18

                        // Page heading and controls
                        RowLayout {
                            Layout.fillWidth: true
                            Layout.topMargin: 22
                            ColumnLayout {
                                spacing: 4
                                Text { text: "Collective threat intelligence"; color: theme.text; font.pixelSize: 22; font.weight: Font.DemiBold }
                                Text { text: "A shared early-warning picture built from distributed security signals."; color: theme.muted; font.pixelSize: 11 }
                            }
                            Item { Layout.fillWidth: true }
                            Rectangle {
                                radius: 6; color: "#132237"; border.color: theme.border
                                Layout.preferredWidth: 145; Layout.preferredHeight: 34
                                RowLayout { anchors.centerIn: parent; spacing: 7
                                    Text { text: "◷"; color: theme.muted; font.pixelSize: 14 }
                                    Text { text: "Last 60 minutes"; color: "#cbd6e3"; font.pixelSize: 10 }
                                    Text { text: "⌄"; color: theme.muted; font.pixelSize: 13 }
                                }
                            }
                            Rectangle {
                                radius: 6; color: "#14394a"; border.color: "#226076"
                                Layout.preferredWidth: 132; Layout.preferredHeight: 34
                                RowLayout { anchors.centerIn: parent; spacing: 7
                                    Text { text: "＋"; color: theme.cyan; font.pixelSize: 15 }
                                    Text { text: "Replay scenario"; color: theme.cyan; font.pixelSize: 10; font.weight: Font.DemiBold }
                                }
                                MouseArea { anchors.fill: parent; onClicked: bridge.simulateCampaign() }
                            }
                        }

                        Rectangle {
                            visible: activeSection !== "Overview"
                            Layout.fillWidth: true
                            Layout.preferredHeight: visible ? 42 : 0
                            radius: 6
                            color: "#112337"
                            border.color: "#27445c"
                            RowLayout { anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12
                                Text { text: "VIEW SCAFFOLD"; color: theme.cyan; font.pixelSize: 8; font.weight: Font.Bold; font.letterSpacing: 0.8 }
                                Text { text: activeSection + " is a navigation placeholder. The overview, event selection and replay controls are the working demo surface."; color: theme.muted; font.pixelSize: 9; Layout.fillWidth: true; elide: Text.ElideRight }
                            }
                        }

                        // KPI cards
                        GridLayout {
                            Layout.fillWidth: true
                            columns: 4
                            columnSpacing: 12
                            rowSpacing: 12
                            Repeater {
                                model: [
                                    {label:"Signals received", value:bridge.metrics.signals, delta:"↑ 18.4%", note:"vs. previous hour", tint:theme.cyan, icon:"⇄", bars:[16,24,19,30,24,36,28,40,33,46,38,53]},
                                    {label:"Organisations", value:bridge.metrics.organisations, delta:"+ 2 joined", note:"participating nodes", tint:theme.blue, icon:"▦", bars:[18,19,22,22,24,27,27,30,33,33,37,40]},
                                    {label:"Correlated clusters", value:bridge.metrics.clusters, delta:"2 new", note:"cross-organisation", tint:theme.amber, icon:"⌁", bars:[10,12,11,16,14,20,18,25,23,28,34,31]},
                                    {label:"Open warnings", value:bridge.metrics.warnings, delta:"1 high priority", note:"requires review", tint:theme.red, icon:"△", bars:[28,27,26,22,26,23,30,26,34,29,38,35]}
                                ]
                                delegate: MetricCard {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 119
                                    title: modelData.label
                                    value: String(modelData.value)
                                    delta: modelData.delta
                                    subtitle: modelData.note
                                    accent: modelData.tint
                                    glyph: modelData.icon
                                    chartValues: modelData.bars
                                }
                            }
                        }

                        // Live incident overview and network map
                        RowLayout {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 270
                            spacing: 13

                            Rectangle {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                Layout.minimumWidth: 450
                                radius: 9; color: theme.panel; border.color: theme.border
                                ColumnLayout {
                                    anchors.fill: parent; anchors.margins: 17; spacing: 10
                                    RowLayout {
                                        ColumnLayout { spacing: 2
                                            Text { text: "Correlated activity"; color: theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                                            Text { text: "Related indicators observed across participating organisations"; color: theme.muted; font.pixelSize: 9 }
                                        }
                                        Item { Layout.fillWidth: true }
                                        StatusBadge { label:"LIVE ANALYSIS"; tone:"cyan" }
                                        Text { text: "⋯"; color: theme.muted; font.pixelSize: 19 }
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        spacing: 16
                                        ColumnLayout {
                                            Layout.preferredWidth: 190
                                            Layout.fillHeight: true
                                            spacing: 8
                                            Text { text: "CAMPAIGN SIGNAL"; color: theme.faint; font.pixelSize: 8; font.letterSpacing: 1.2; font.weight: Font.Bold }
                                            Text { text: "Credential phishing"; color: theme.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                            Text { text: "Possible shared infrastructure"; color: theme.muted; font.pixelSize: 9 }
                                            RowLayout { spacing: 7
                                                StatusBadge { label:"ELEVATED"; tone:"amber" }
                                                Text { text: "0.82 confidence"; color: theme.amber; font.pixelSize: 9 }
                                            }
                                            Item { Layout.fillHeight: true }
                                            RowLayout {
                                                spacing: 5
                                                Text { text: "3"; color: theme.text; font.pixelSize: 18; font.weight: Font.Bold }
                                                Text { text: "organisations"; color: theme.muted; font.pixelSize: 9 }
                                            }
                                            Text { text: "Last correlated 10:16:42 UTC"; color: theme.faint; font.pixelSize: 8 }
                                        }
                                        Rectangle { width: 1; Layout.fillHeight: true; color: theme.borderSoft }
                                        Item {
                                            Layout.fillWidth: true; Layout.fillHeight: true
                                            ThreatGraph { anchors.fill: parent; organisations: bridge.organisations }
                                        }
                                    }
                                }
                            }

                            Rectangle {
                                Layout.preferredWidth: 294
                                Layout.fillHeight: true
                                radius: 9; color: theme.panel; border.color: theme.border
                                ColumnLayout {
                                    anchors.fill: parent; anchors.margins: 17; spacing: 10
                                    RowLayout {
                                        Text { text: "Network activity"; color: theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                                        Item { Layout.fillWidth: true }
                                        Text { text: "24H"; color: theme.faint; font.pixelSize: 8; font.weight: Font.Bold }
                                    }
                                    Text { text: "Signal volume"; color: theme.muted; font.pixelSize: 9 }
                                    Text { text: "1,284"; color: theme.text; font.pixelSize: 25; font.weight: Font.DemiBold }
                                    SignalChart { Layout.fillWidth: true; Layout.fillHeight: true; values: [18,22,19,25,23,32,28,30,26,39,35,42,36,49,43,56,45,64,52,58,49,71,62,77,67,84,69,92] }
                                    RowLayout { Layout.fillWidth: true
                                        Text { text: "00:00"; color: theme.faint; font.pixelSize: 8 }
                                        Item { Layout.fillWidth: true }
                                        Text { text: "12:00"; color: theme.faint; font.pixelSize: 8 }
                                        Item { Layout.fillWidth: true }
                                        Text { text: "NOW"; color: theme.cyan; font.pixelSize: 8; font.weight: Font.Bold }
                                    }
                                }
                            }
                        }

                        // Main table + inspector
                        RowLayout {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 345
                            spacing: 13

                            Rectangle {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                Layout.minimumWidth: 540
                                radius: 9; color: theme.panel; border.color: theme.border
                                ColumnLayout {
                                    anchors.fill: parent; anchors.margins: 16; spacing: 10
                                    RowLayout {
                                        ColumnLayout { spacing: 2
                                            Text { text: "Incoming security signals"; color: theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                                            Text { text: "Normalised events from the collective network"; color: theme.muted; font.pixelSize: 9 }
                                        }
                                        Item { Layout.fillWidth: true }
                                        Rectangle { radius: 5; color: "#17283b"; border.color: theme.border; Layout.preferredWidth: 95; Layout.preferredHeight: 27
                                            Text { anchors.centerIn: parent; text: "All severities  ⌄"; color: "#bdc9d8"; font.pixelSize: 8 }
                                        }
                                        Text { text: "View all  ↗"; color: theme.cyan; font.pixelSize: 9 }
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true; Layout.preferredHeight: 27; spacing: 8
                                        Text { text: "EVENT / INDICATOR"; color: theme.faint; font.pixelSize: 8; font.weight: Font.Bold; Layout.preferredWidth: 218 }
                                        Text { text: "ORGANISATION"; color: theme.faint; font.pixelSize: 8; font.weight: Font.Bold; Layout.preferredWidth: 105 }
                                        Text { text: "SEVERITY"; color: theme.faint; font.pixelSize: 8; font.weight: Font.Bold; Layout.preferredWidth: 72 }
                                        Text { text: "TIME"; color: theme.faint; font.pixelSize: 8; font.weight: Font.Bold; Layout.fillWidth: true }
                                    }
                                    Rectangle { Layout.fillWidth: true; height: 1; color: theme.borderSoft }
                                    ListView {
                                        Layout.fillWidth: true; Layout.fillHeight: true
                                        clip: true; spacing: 2
                                        model: bridge.events
                                        delegate: EventRow {
                                            width: ListView.view.width
                                            eventData: modelData
                                            selected: bridge.selectedEventId === modelData.event_id
                                            onClicked: bridge.selectEvent(modelData.event_id)
                                        }
                                    }
                                }
                            }

                            Rectangle {
                                Layout.preferredWidth: 294
                                Layout.fillHeight: true
                                radius: 9; color: theme.panel; border.color: theme.border
                                ColumnLayout {
                                    anchors.fill: parent; anchors.margins: 16; spacing: 10
                                    RowLayout {
                                        Text { text: "Event inspector"; color: theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                                        Item { Layout.fillWidth: true }
                                        Text { text: "↗"; color: theme.muted; font.pixelSize: 16 }
                                    }
                                    Rectangle { Layout.fillWidth: true; height: 1; color: theme.borderSoft }
                                    Text { text: bridge.selectedEvent.event_type || "Select an event"; color: theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
                                    RowLayout { spacing: 7
                                        StatusBadge { label: bridge.selectedEvent.severity || "—"; tone: bridge.selectedEvent.severity === "high" ? "red" : (bridge.selectedEvent.severity === "medium" ? "amber" : "blue") }
                                        Text { text: bridge.selectedEvent.sensor_type || "No sensor selected"; color: theme.muted; font.pixelSize: 9 }
                                    }
                                    Text { text: "ORGANISATION"; color: theme.faint; font.pixelSize: 8; font.weight: Font.Bold; Layout.topMargin: 3 }
                                    Text { text: bridge.selectedEvent.organisation_short || "—"; color: theme.text; font.pixelSize: 11 }
                                    Text { text: "OBSERVED INDICATORS"; color: theme.faint; font.pixelSize: 8; font.weight: Font.Bold; Layout.topMargin: 2 }
                                    Repeater {
                                        model: bridge.selectedEvent.indicators || []
                                        delegate: Rectangle {
                                            Layout.fillWidth: true; implicitHeight: 28; radius: 4; color: "#0c1726"; border.color: theme.borderSoft
                                            RowLayout { anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
                                                Text { text: modelData.type; color: theme.cyan; font.pixelSize: 8; font.weight: Font.Bold; Layout.preferredWidth: 42 }
                                                Text { text: modelData.value; color: "#c5d0df"; font.pixelSize: 9; elide: Text.ElideMiddle; Layout.fillWidth: true }
                                            }
                                        }
                                    }
                                    Text { text: "SANITISED SUMMARY"; color: theme.faint; font.pixelSize: 8; font.weight: Font.Bold; Layout.topMargin: 2 }
                                    Text { text: bridge.selectedEvent.summary || "Choose a signal to inspect its sanitised summary."; color: theme.muted; font.pixelSize: 9; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                    Item { Layout.fillHeight: true }
                                    Rectangle { Layout.fillWidth: true; height: 1; color: theme.borderSoft }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text { text: "Evidence package"; color: theme.muted; font.pixelSize: 9 }
                                        Item { Layout.fillWidth: true }
                                        Text { text: bridge.selectedEvent.package_state || "No package"; color: theme.green; font.pixelSize: 9 }
                                    }
                                    Rectangle {
                                        Layout.fillWidth: true; Layout.preferredHeight: 30; radius: 5
                                        color: "#15364a"; border.color: "#245b70"
                                        Text { anchors.centerIn: parent; text: "Mark as reviewed"; color: theme.cyan; font.pixelSize: 9; font.weight: Font.DemiBold }
                                        MouseArea { anchors.fill: parent; onClicked: bridge.acknowledgeSelected() }
                                    }
                                }
                            }
                        }

                        // Organisation and pipeline status cards
                        RowLayout {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 174
                            spacing: 13
                            Rectangle {
                                Layout.fillWidth: true; Layout.fillHeight: true
                                radius: 9; color: theme.panel; border.color: theme.border
                                ColumnLayout {
                                    anchors.fill: parent; anchors.margins: 15; spacing: 9
                                    RowLayout { 
                                        Text { 
                                            text: "Participating organisations"; color: theme.text; font.pixelSize: 12; font.weight: Font.DemiBold 
                                            }
                                        Item { 
                                            Layout.fillWidth: true 
                                            }
                                        Text { 
                                            text: "Open directory ↗"; color: theme.cyan; font.pixelSize: 8 
                                            }
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true; spacing: 10
                                        Repeater {
                                            model: bridge.organisations;
                                            delegate: Rectangle {
                                                Layout.fillWidth: true; Layout.preferredHeight: 84; radius: 6; color: "#0c1827"; border.color: theme.borderSoft
                                                ColumnLayout { anchors.fill: parent; anchors.margins: 10; spacing: 5
                                                    RowLayout { Rectangle { width: 7; height: 7; radius: 4; color: modelData.online ? theme.green : theme.faint }
                                                    Text { text: modelData.short_code; color: theme.text; font.pixelSize: 10; font.weight: Font.Bold }
                                                    Item { Layout.fillWidth: true } 
                                                    Text { text: modelData.region; color: theme.faint; font.pixelSize: 8 } }
                                                    Text { text: modelData.name; color: "#bac6d5"; font.pixelSize: 9; elide: Text.ElideRight; Layout.fillWidth: true }
                                                    Text { text: modelData.event_count + " signals · " + (modelData.online ? "connected" : "idle"); color: theme.muted; font.pixelSize: 8 }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                            Rectangle {
                                Layout.preferredWidth: 294; Layout.fillHeight: true
                                radius: 9; color: theme.panel; border.color: theme.border
                                ColumnLayout { anchors.fill: parent; anchors.margins: 15; spacing: 8
                                    Text { text: "Pipeline health"; color: theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                                    Repeater {
                                        model: [
                                            {name:"MQTT broker", detail:"Local development broker", state:"READY", color:theme.green},
                                            {name:"Event normaliser", detail:"Schema v1.0", state:"READY", color:theme.green},
                                            {name:"Correlation engine", detail:"Windowed indicator matching", state:"READY", color:theme.green},
                                            {name:"AI analysis", detail:"Provider not configured", state:"OPTIONAL", color:theme.amber}
                                        ]
                                        delegate: RowLayout {
                                            Layout.fillWidth: true; spacing: 7
                                            Rectangle { width: 6; height: 6; radius: 3; color: modelData.color }
                                            ColumnLayout { spacing: 1; Layout.fillWidth: true
                                                Text { text: modelData.name; color: "#cbd6e4"; font.pixelSize: 9 }
                                                Text { text: modelData.detail; color: theme.faint; font.pixelSize: 8 }
                                            }
                                            Text { text: modelData.state; color: modelData.color; font.pixelSize: 7; font.weight: Font.Bold }
                                        }
                                    }
                                }
                            }
                        }

                        Rectangle {
                            Layout.fillWidth: true; Layout.preferredHeight: 38
                            color: "transparent"
                            RowLayout { anchors.fill: parent
                                Text { text: "SWISS SENTINEL  /  PROTOTYPE WORKSPACE"; color: theme.faint; font.pixelSize: 8; font.letterSpacing: 1.1 }
                                Item { Layout.fillWidth: true }
                                Text { text: bridge.notice + "  ·  Synthetic data only"; color: theme.faint; font.pixelSize: 8; elide: Text.ElideRight; Layout.maximumWidth: 650 }
                            }
                        }
                    }
                }
            }
        }
    }

    Shortcut { sequence: "Ctrl+R"; onActivated: bridge.simulateCampaign() }
    Shortcut { sequence: "Escape"; onActivated: activeSection = "Overview" }
}
