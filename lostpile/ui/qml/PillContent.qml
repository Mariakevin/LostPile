import QtQuick
import QtQuick.Layouts

Item {
    id: root
    required property var controller

    implicitWidth: Math.max(
        controller.shape === "slim" ? 210 : 118,
        row.implicitWidth + 24
    )
    implicitHeight: controller.shape === "slim"
        ? 29
        : (controller.shape === "notch" ? 34 : 36)

    property real hoverProgress: pillHover.hovered ? 1.0 : 0.0

    Behavior on hoverProgress {
        NumberAnimation { duration: 160; easing.type: Easing.OutCubic }
    }

    HoverHandler {
        id: pillHover
    }

    RowLayout {
        id: row
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.leftMargin: 12
        anchors.rightMargin: 12
        spacing: 9

        // Stamp
        Item {
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 12
            Layout.preferredHeight: 12

            Rectangle {
                anchors.fill: parent
                radius: 3
                antialiasing: true
                color: Qt.rgba(
                    root.controller.accentQColor.r,
                    root.controller.accentQColor.g,
                    root.controller.accentQColor.b,
                    0.16
                )
            }

            Rectangle {
                anchors.centerIn: parent
                width: 6
                height: 6
                radius: 1.5
                antialiasing: true
                color: root.controller.accentQColor
            }
        }

        // Perforation rule
        Rectangle {
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 1
            Layout.preferredHeight: 14
            color: root.controller.ruleColor
        }

        // Media
        SquircleArt {
            controller: root.controller
            visible: root.controller.hasTrack && root.controller.artUrl.length > 0
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 18
            Layout.preferredHeight: 18
            radius: 3
            source: root.controller.artUrl
        }

        Text {
            visible: root.controller.hasTrack
            Layout.alignment: Qt.AlignVCenter
            Layout.maximumWidth: 165
            text: root.controller.trackTitle
            color: root.controller.inkColor
            font.family: root.controller.fontMono
            font.pixelSize: 13
            font.weight: Font.Medium
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
        }

        EqBars {
            controller: root.controller
            visible: root.controller.hasTrack
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 22
            Layout.preferredHeight: 12
            playing: root.controller.trackPlaying
        }

        // Idle
        MascotEyes {
            controller: root.controller
            visible: !root.controller.hasTrack && root.controller.eyesEnabled
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 24
            Layout.preferredHeight: 14
            gazeX: root.controller.eyesGazeX
            gazeY: root.controller.eyesGazeY
            sleeping: root.controller.eyesSleeping
        }

        Text {
            visible: !root.controller.hasTrack
            Layout.alignment: Qt.AlignVCenter
            text: root.controller.clockText
            color: root.controller.inkColor
            font.family: root.controller.fontMono
            font.pixelSize: 14
            font.weight: Font.DemiBold
            font.letterSpacing: 0.2
            verticalAlignment: Text.AlignVCenter
        }

        Item {
            Layout.fillWidth: true
        }

        BatteryGauge {
            controller: root.controller
            visible: root.controller.pillShowBattery
            Layout.alignment: Qt.AlignVCenter
            fraction: root.controller.batteryFraction
            charging: root.controller.batteryCharging
            tone: root.controller.batteryColor
            text: root.controller.batteryText
            showText: true
        }

        // DND stamp
        Item {
            visible: root.controller.dnd
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 12
            Layout.preferredHeight: 12

            Rectangle {
                anchors.fill: parent
                radius: 2
                antialiasing: true
                color: Qt.rgba(
                    root.controller.accentQColor.r,
                    root.controller.accentQColor.g,
                    root.controller.accentQColor.b,
                    0.12
                )
                border.width: 1
                border.color: Qt.rgba(
                    root.controller.accentQColor.r,
                    root.controller.accentQColor.g,
                    root.controller.accentQColor.b,
                    0.45
                )
            }

            Image {
                anchors.centerIn: parent
                width: 9
                height: 9
                sourceSize: Qt.size(18, 18)
                source: "image://lpicon/notifications-disabled-symbolic?color="
                    + encodeURIComponent(root.controller.accentColor.replace("#", ""))
                smooth: true
            }
        }
    }

    Rectangle {
        anchors.bottom: parent.bottom
        anchors.horizontalCenter: parent.horizontalCenter
        height: 1
        width: root.width * 0.42 * root.hoverProgress
        color: root.controller.accentQColor
    }
}
