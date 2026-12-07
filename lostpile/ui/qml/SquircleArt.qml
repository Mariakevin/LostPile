import QtQuick
import QtQuick.Effects

Item {
    id: root
    required property var controller

    property string source: ""
    property real radius: 4.0
    property color borderColor: controller.ruleColor

    Rectangle {
        id: maskShape
        anchors.fill: parent
        radius: root.radius
        visible: false
        color: "white"
        antialiasing: true
    }

    Image {
        id: img
        anchors.fill: parent
        source: root.source
        fillMode: Image.PreserveAspectCrop
        smooth: true
        mipmap: true
        asynchronous: true
        visible: false
        sourceSize: Qt.size(Math.max(32, root.width * 2), Math.max(32, root.height * 2))
    }

    MultiEffect {
        anchors.fill: parent
        source: img
        maskEnabled: true
        maskSource: maskShape
        maskThresholdMin: 0.5
        maskSpreadAtMin: 1.0
        visible: img.status === Image.Ready
    }

    Rectangle {
        anchors.fill: parent
        radius: root.radius
        color: "transparent"
        border.width: 1
        border.color: root.borderColor
        antialiasing: true
        visible: img.status === Image.Ready
    }
}
