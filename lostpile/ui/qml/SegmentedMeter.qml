import QtQuick

Item {
    id: root
    required property var controller

    property real value: 0.0
    property int segments: 16
    property color activeColor: controller.accentQColor
    property color trackColor: controller.ruleColor
    property int segmentWidth: 3
    property int segmentHeight: 8
    property int gap: 1

    implicitWidth: Math.max(0, root.segments * root.segmentWidth + Math.max(0, root.segments - 1) * root.gap)
    implicitHeight: root.segmentHeight

    Accessible.name: "Progress"
    Accessible.role: Accessible.ProgressBar

    Row {
        spacing: root.gap

        Repeater {
            model: root.segments
            delegate: Rectangle {
                required property int index
                width: root.segmentWidth
                height: root.segmentHeight
                color: index < Math.round(root.value * root.segments)
                    ? root.activeColor
                    : root.trackColor

                Behavior on color { ColorAnimation { duration: 220 } }
            }
        }
    }
}
