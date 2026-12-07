import QtQuick

Item {
    id: root
    required property var controller

    implicitWidth: 22
    implicitHeight: 12

    property bool playing: false
    property color accent: Qt.rgba(
        controller.accentQColor.r,
        controller.accentQColor.g,
        controller.accentQColor.b,
        playing ? 0.9 : 0.55
    )
    property real phase: 0.0

    FrameAnimation {
        running: root.playing && root.visible
        onTriggered: root.phase += frameTime * 3.6
    }

    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: 1
        color: root.controller.ruleColor
    }

    Row {
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 1
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 2

        Repeater {
            model: 5
            delegate: Item {
                required property int index
                width: 2
                height: Math.max(1, root.height - 1)

                property real barFraction: root.playing
                    ? 0.35 + 0.5 * (0.5 + 0.5 * Math.sin(
                        root.phase * (1.0 + index * 0.34) + index * 1.18))
                    : [0.38, 0.62, 0.46, 0.78, 0.42][index]

                Behavior on barFraction {
                    NumberAnimation { duration: 95; easing.type: Easing.OutQuad }
                }

                Rectangle {
                    anchors.bottom: parent.bottom
                    width: parent.width
                    height: Math.max(1, parent.height * parent.barFraction)
                    color: root.accent
                }
            }
        }
    }
}
