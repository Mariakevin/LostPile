import QtQuick
import QtQuick.Layouts

Item {
    id: root
    required property var controller

    implicitWidth: Math.max(240, Math.min(380, row.implicitWidth + 34))
    implicitHeight: Math.max(48, row.implicitHeight + 16)

    Rectangle {
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.topMargin: 8
        anchors.bottomMargin: 8
        width: 3
        radius: 1.5
        antialiasing: true
        color: root.controller.accentQColor
    }

    RowLayout {
        id: row
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.leftMargin: 16
        anchors.rightMargin: 14
        spacing: 10

        Rectangle {
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 28
            Layout.preferredHeight: 28
            radius: 2
            antialiasing: true
            color: Qt.rgba(
                root.controller.accentQColor.r,
                root.controller.accentQColor.g,
                root.controller.accentQColor.b,
                0.14
            )
            border.width: 1
            border.color: Qt.rgba(
                root.controller.accentQColor.r,
                root.controller.accentQColor.g,
                root.controller.accentQColor.b,
                0.45
            )

            Image {
                anchors.centerIn: parent
                width: 14
                height: 14
                sourceSize: Qt.size(28, 28)
                source: root.controller.peekIconName
                    ? ("image://lpicon/" + encodeURIComponent(root.controller.peekIconName)
                        + "?color=" + encodeURIComponent(root.controller.accentColor.replace("#", "")))
                    : ""
                smooth: true
            }
        }

        Rectangle {
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 1
            Layout.preferredHeight: 24
            color: root.controller.ruleColor
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            spacing: 3

            Text {
                Layout.maximumWidth: 190
                text: root.controller.peekTitle
                color: root.controller.inkColor
                font.family: root.controller.fontMono
                font.pixelSize: 12
                font.weight: Font.DemiBold
                elide: Text.ElideRight
            }

            Text {
                visible: root.controller.peekBody.length > 0
                Layout.maximumWidth: 210
                text: root.controller.peekBody
                color: root.controller.mutedColor
                font.family: root.controller.fontMono
                font.pixelSize: 10
                elide: Text.ElideRight
            }
        }

        SegmentedMeter {
            controller: root.controller
            visible: root.controller.hasPeekProgress
            Layout.alignment: Qt.AlignVCenter
            segments: 16
            value: root.controller.peekProgress
        }
    }
}
