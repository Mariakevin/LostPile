import QtQuick

Item {
    id: root
    required property var controller

    property string iconName: ""
    property string label: ""
    property color iconColor: controller.inkColor
    property color bgColor: "transparent"
    property color hoverBgColor: controller.cardHiColor
    property color borderColor: controller.ruleColor
    property color activeBorderColor: controller.accentQColor
    property color activeBgColor: Qt.rgba(
        controller.accentQColor.r,
        controller.accentQColor.g,
        controller.accentQColor.b,
        0.16
    )
    property bool active: false
    property bool enabledAction: true
    property int iconSize: 13
    property string toolTipText: ""

    signal clicked()

    implicitWidth: 26
    implicitHeight: 26
    opacity: enabledAction ? 1.0 : 0.42

    Accessible.name: root.label.length > 0 ? root.label : root.iconName
    Accessible.role: Accessible.Button
    Accessible.onPressAction: if (root.enabledAction) root.clicked()

    Item {
        anchors.fill: parent
        y: ma.pressed && root.enabledAction ? 1 : 0

        Behavior on y { NumberAnimation { duration: 90; easing.type: Easing.OutCubic } }

        Rectangle {
            anchors.fill: parent
            radius: 2
            color: root.active
                ? root.activeBgColor
                : (ma.containsMouse && root.enabledAction ? root.hoverBgColor : root.bgColor)
            border.width: 1
            border.color: (root.active || (ma.containsMouse && root.enabledAction))
                ? root.activeBorderColor
                : root.borderColor
            antialiasing: true

            Behavior on color { ColorAnimation { duration: 90 } }
            Behavior on border.color { ColorAnimation { duration: 90 } }
        }

        Image {
            anchors.centerIn: parent
            width: root.iconSize
            height: root.iconSize
            sourceSize: Qt.size(root.iconSize * 2, root.iconSize * 2)
            source: root.iconName
                ? ("image://lpicon/" + encodeURIComponent(root.iconName)
                    + "?color=" + encodeURIComponent(root.iconColor.toString().replace("#", "")))
                : ""
            smooth: true
        }
    }

    MouseArea {
        id: ma
        anchors.fill: parent
        hoverEnabled: true
        enabled: root.enabledAction
        cursorShape: root.enabledAction ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: root.clicked()
    }
}
