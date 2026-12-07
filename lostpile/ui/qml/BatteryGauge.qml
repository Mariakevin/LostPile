import QtQuick
import QtQuick.Layouts

Item {
    id: root
    required property var controller

    property real fraction: 0.0
    property bool charging: false
    property color tone: controller.inkColor
    property string text: ""
    property bool showText: false
    property int segments: 4

    implicitWidth: row.implicitWidth
    implicitHeight: row.implicitHeight

    Accessible.name: "Battery " + root.text
    Accessible.role: Accessible.ProgressBar

    RowLayout {
        id: row
        spacing: 4

        Item {
            id: gauge
            Layout.alignment: Qt.AlignVCenter
            implicitWidth: segRow.implicitWidth
            implicitHeight: 7 + (root.charging ? 3 : 0)

            Row {
                id: segRow
                spacing: 1

                Repeater {
                    model: root.segments
                    delegate: Rectangle {
                        required property int index
                        width: 3
                        height: 7
                        radius: 0.5
                        antialiasing: true
                        color: index < Math.round(root.fraction * root.segments)
                            ? root.tone
                            : root.controller.ruleColor
                    }
                }
            }

            Rectangle {
                visible: root.charging
                anchors.top: segRow.bottom
                anchors.topMargin: 2
                width: segRow.width
                height: 1
                color: root.controller.accentQColor
            }
        }

        Text {
            visible: root.showText
            Layout.alignment: Qt.AlignVCenter
            text: root.text
            color: root.fraction < 0.2 ? root.tone : root.controller.inkColor
            font.family: root.controller.fontMono
            font.pixelSize: 10
            font.weight: Font.Medium
            verticalAlignment: Text.AlignVCenter
        }
    }
}
