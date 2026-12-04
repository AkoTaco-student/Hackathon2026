import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// How the system learns from experts: every correction or campaign decision is logged with
// the score before/after, what was learned (indicator verdicts, pattern rules) and which open
// reports were rescored as a consequence.
Item {
    id: page
    readonly property var learn: bridge.learning || ({})

    RowLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 14

        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: "Learning log"
            subtitle: "Expert corrections and campaign decisions, newest first"
            ListView {
                id: logList
                anchors.fill: parent
                clip: true
                spacing: 6
                model: page.learn.log || []
                delegate: Rectangle {
                    width: logList.width
                    implicitHeight: logCol.implicitHeight + 16
                    radius: 7
                    color: Theme.panelSoft
                    border.color: modelData.action === "expert_correction" ? Theme.tcsYellow : modelData.action === "campaign_confirmed" ? Theme.red : Theme.border
                    ColumnLayout {
                        id: logCol
                        anchors.fill: parent; anchors.margins: 8
                        spacing: 3
                        RowLayout {
                            spacing: 6
                            StatusBadge { label: Theme.label(modelData.action); tone: modelData.action === "expert_correction" ? "amber" : modelData.action === "campaign_confirmed" ? "red" : modelData.action === "campaign_rejected" ? "green" : "blue" }
                            Text { text: (modelData.report_id || modelData.campaign_id || "") + (modelData.title ? " · " + modelData.title : ""); color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                            Text { text: (modelData.actor || "") + " · " + (modelData.at_label || ""); color: Theme.faint; font.pixelSize: 12 }
                        }
                        Text {
                            visible: !!modelData.before
                            text: modelData.before ? ("Score: " + modelData.before.risk + "% " + Theme.bandShort(modelData.before.band) + "  →  " + modelData.after.risk + "% " + Theme.bandShort(modelData.after.band) + "  (" + modelData.verdict + ")") : ""
                            color: Theme.amber; font.pixelSize: 13
                        }
                        Text { visible: (modelData.learned || []).length > 0; text: "Learned: " + (modelData.learned || []).join("  ·  "); color: Theme.tcsYellow; font.pixelSize: 13; font.family: Theme.mono; wrapMode: Text.WrapAnywhere; Layout.fillWidth: true }
                        Text { visible: (modelData.indicators || []).length > 0; text: "Indicators: " + (modelData.indicators || []).join("  ·  "); color: Theme.muted; font.pixelSize: 12; font.family: Theme.mono; wrapMode: Text.WrapAnywhere; Layout.fillWidth: true }
                        Text { visible: modelData.members_alerted !== undefined; text: (modelData.members_alerted || 0) + " member(s) alerted"; color: Theme.green; font.pixelSize: 13 }
                        Text {
                            visible: (modelData.rescored || []).length > 0
                            text: "Rescored: " + (modelData.rescored || []).map(r => r.report_id + " " + r.before + "→" + r.after + "%").join(", ")
                            color: Theme.purple; font.pixelSize: 12; font.family: Theme.mono; wrapMode: Text.WrapAnywhere; Layout.fillWidth: true
                        }
                        Text { visible: !!modelData.note; text: "“" + (modelData.note || "") + "”"; color: Theme.faint; font.pixelSize: 12; font.italic: true; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                    }
                }
            }
            Text { anchors.centerIn: parent; visible: logList.count === 0; text: "Nothing learned yet: review a report or decide a campaign."; color: Theme.faint; font.pixelSize: 13 }
        }

        ColumnLayout {
            Layout.preferredWidth: 520
            Layout.fillHeight: true
            spacing: 14

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 260
                title: "Learned pattern rules"
                subtitle: "Created when an expert corrects a score; they apply to future reports with the same pattern"
                ListView {
                    id: ruleList
                    anchors.fill: parent
                    clip: true
                    spacing: 4
                    model: page.learn.rules || []
                    delegate: RowLayout {
                        width: ruleList.width
                        spacing: 8
                        StatusBadge { label: modelData.label; tone: modelData.label === "scam" ? "red" : "green" }
                        Text { text: modelData.pattern; color: modelData.active ? Theme.text : Theme.faint; font.pixelSize: 13; font.family: Theme.mono; Layout.fillWidth: true; elide: Text.ElideRight }
                        Text { text: modelData.label === "scam" ? ("+" + Math.round((modelData.strength || 0) * 100) + "%") : ("×" + (modelData.damping || "")); color: Theme.muted; font.pixelSize: 13 }
                        Text { text: modelData.source_report || ""; color: Theme.faint; font.pixelSize: 12 }
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "Indicator reputation"
                subtitle: "IBANs, domains, phone numbers… with an expert or campaign verdict"
                ListView {
                    id: repList
                    anchors.fill: parent
                    clip: true
                    spacing: 3
                    model: page.learn.reputation || []
                    delegate: RowLayout {
                        width: repList.width
                        spacing: 8
                        StatusBadge { label: modelData.label; tone: modelData.label === "scam" ? "red" : "green" }
                        Text { text: modelData.kind; color: Theme.muted; font.pixelSize: 12; Layout.preferredWidth: 50 }
                        Text { text: modelData.value; color: Theme.text; font.pixelSize: 13; font.family: Theme.mono; Layout.fillWidth: true; elide: Text.ElideMiddle }
                        Text { text: (modelData.source || "") + " " + (modelData.ref || ""); color: Theme.faint; font.pixelSize: 12 }
                    }
                }
            }
        }
    }
}
