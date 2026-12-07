import QtQuick
import QtQuick.Layouts

Item {
    id: root
    required property var controller

    implicitWidth: 384
    implicitHeight: front.height + 9

    // Offset slip behind the sheet
    Rectangle {
        x: 4
        y: 5
        width: 376
        height: front.height + 2
        radius: 10
        antialiasing: true
        color: root.controller.slipLoColor
        border.width: 1
        border.color: root.controller.ruleColor
    }

    Rectangle {
        id: front
        x: 8
        y: 0
        width: 368
        height: cardCol.implicitHeight + 28
        radius: 10
        antialiasing: true
        color: root.controller.cardBgColor
        border.width: 1
        border.color: root.controller.ruleColor

        DogEar {
            controller: root.controller
            anchors.top: parent.top
            anchors.right: parent.right
            anchors.margins: 1
        }
    }

    ColumnLayout {
        id: cardCol
        anchors.left: front.left
        anchors.right: front.right
        anchors.top: front.top
        anchors.margins: 14
        spacing: 12

        // -- Header ------------------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Text {
                Layout.alignment: Qt.AlignVCenter
                text: "LostPile"
                color: root.controller.inkColor
                font.family: root.controller.fontDisplay
                font.pixelSize: 16
                verticalAlignment: Text.AlignVCenter
            }

            BatteryGauge {
                controller: root.controller
                visible: root.controller.cardShowBattery
                Layout.alignment: Qt.AlignVCenter
                fraction: root.controller.batteryFraction
                charging: root.controller.batteryCharging
                tone: root.controller.batteryColor
                text: root.controller.batteryText
                showText: true
            }

            Item { Layout.fillWidth: true }

            Text {
                visible: root.controller.hasTrack
                Layout.alignment: Qt.AlignVCenter
                text: root.controller.dateText
                color: root.controller.mutedColor
                font.family: root.controller.fontMono
                font.pixelSize: 10
                verticalAlignment: Text.AlignVCenter
            }

            IconButton {
                controller: root.controller
                label: "Do not disturb"
                iconName: root.controller.dnd
                    ? "notifications-disabled-symbolic"
                    : "notifications-symbolic"
                iconColor: root.controller.dnd
                    ? root.controller.accentQColor
                    : root.controller.inkColor
                active: root.controller.dnd
                onClicked: root.controller.toggleDnd()
            }

            IconButton {
                controller: root.controller
                label: "Preferences"
                iconName: "emblem-system-symbolic"
                iconColor: root.controller.settingsOpen
                    ? root.controller.accentQColor
                    : root.controller.inkColor
                active: root.controller.settingsOpen
                onClicked: root.controller.toggleSettings()
            }

            IconButton {
                controller: root.controller
                label: "Collapse"
                iconName: "window-close-symbolic"
                onClicked: root.controller.collapse()
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: root.controller.ruleColor
        }

        // -- Idle block --------------------------------------------------
        ColumnLayout {
            visible: !root.controller.hasTrack
            Layout.fillWidth: true
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                Text {
                    Layout.alignment: Qt.AlignVCenter
                    text: root.controller.clockText
                    color: root.controller.inkColor
                    font.family: root.controller.fontMono
                    font.pixelSize: 32
                    font.weight: Font.DemiBold
                    font.letterSpacing: -0.5
                    verticalAlignment: Text.AlignVCenter
                }

                Item { Layout.fillWidth: true }

                ColumnLayout {
                    Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
                    spacing: 3

                    Text {
                        Layout.alignment: Qt.AlignRight
                        text: root.controller.weekdayDateText
                        color: root.controller.inkColor
                        font.family: root.controller.fontMono
                        font.pixelSize: 11
                        font.weight: Font.Medium
                    }

                    Text {
                        Layout.alignment: Qt.AlignRight
                        text: root.controller.dnd ? "DO NOT DISTURB" : "ALL QUIET"
                        color: root.controller.dnd
                            ? root.controller.accentQColor
                            : root.controller.mutedColor
                        font.family: root.controller.fontMono
                        font.pixelSize: 9
                        font.weight: Font.Medium
                        font.letterSpacing: 0.9
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: root.controller.ruleColor
            }
        }

        // -- Media block -------------------------------------------------
        ColumnLayout {
            visible: root.controller.hasTrack
            Layout.fillWidth: true
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 11

                Item {
                    visible: root.controller.artUrl.length > 0
                    Layout.alignment: Qt.AlignVCenter
                    Layout.preferredWidth: 52
                    Layout.preferredHeight: 52

                    SquircleArt {
                        controller: root.controller
                        anchors.fill: parent
                        radius: 4
                        source: root.controller.artUrl
                    }

                    DogEar {
                        controller: root.controller
                        width: 10
                        height: 10
                        anchors.top: parent.top
                        anchors.right: parent.right
                        anchors.margins: 1
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignVCenter
                    spacing: 3

                    Text {
                        Layout.fillWidth: true
                        text: root.controller.trackTitle
                        color: root.controller.inkColor
                        font.family: root.controller.fontMono
                        font.pixelSize: 14
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                    }

                    Text {
                        Layout.fillWidth: true
                        text: root.controller.trackSubtitle
                        color: root.controller.mutedColor
                        font.family: root.controller.fontMono
                        font.pixelSize: 11
                        elide: Text.ElideRight
                    }
                }

                RowLayout {
                    Layout.alignment: Qt.AlignVCenter
                    spacing: 6

                    IconButton {
                        controller: root.controller
                        label: "Previous track"
                        iconName: "media-skip-backward-symbolic"
                        enabledAction: root.controller.canPrev
                        onClicked: root.controller.mediaAction("previous")
                    }

                    IconButton {
                        controller: root.controller
                        implicitWidth: 32
                        implicitHeight: 32
                        iconSize: 15
                        label: root.controller.trackPlaying ? "Pause" : "Play"
                        iconName: root.controller.trackPlaying
                            ? "media-playback-pause-symbolic"
                            : "media-playback-start-symbolic"
                        bgColor: Qt.rgba(
                            root.controller.accentQColor.r,
                            root.controller.accentQColor.g,
                            root.controller.accentQColor.b,
                            0.18
                        )
                        hoverBgColor: Qt.rgba(
                            root.controller.accentQColor.r,
                            root.controller.accentQColor.g,
                            root.controller.accentQColor.b,
                            0.30
                        )
                        borderColor: Qt.rgba(
                            root.controller.accentQColor.r,
                            root.controller.accentQColor.g,
                            root.controller.accentQColor.b,
                            0.55
                        )
                        onClicked: root.controller.mediaAction("play_pause")
                    }

                    IconButton {
                        controller: root.controller
                        label: "Next track"
                        iconName: "media-skip-forward-symbolic"
                        enabledAction: root.controller.canNext
                        onClicked: root.controller.mediaAction("next")
                    }
                }
            }

            RowLayout {
                visible: root.controller.lengthUs > 0
                Layout.fillWidth: true
                spacing: 8

                Text {
                    Layout.alignment: Qt.AlignVCenter
                    text: root.controller.positionText
                    color: root.controller.mutedColor
                    font.family: root.controller.fontMono
                    font.pixelSize: 9
                    verticalAlignment: Text.AlignVCenter
                }

                Item {
                    id: scrubTrack
                    Layout.fillWidth: true
                    Layout.preferredHeight: 12
                    opacity: root.controller.canSeek ? 1.0 : 0.45

                    property bool dragging: scrubMouse.pressed
                    property real frac: root.controller.lengthUs > 0
                        ? Math.max(0.0, Math.min(1.0, root.controller.positionUs / root.controller.lengthUs))
                        : 0.0

                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width
                        height: 1
                        color: root.controller.ruleColor
                    }

                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width * scrubTrack.frac
                        height: 2
                        color: root.controller.accentQColor
                    }

                    Rectangle {
                        x: parent.width * 0.25
                        y: parent.height * 0.5 - 2
                        width: 1
                        height: 4
                        color: root.controller.ruleColor
                    }
                    Rectangle {
                        x: parent.width * 0.5
                        y: parent.height * 0.5 - 2
                        width: 1
                        height: 4
                        color: root.controller.ruleColor
                    }
                    Rectangle {
                        x: parent.width * 0.75
                        y: parent.height * 0.5 - 2
                        width: 1
                        height: 4
                        color: root.controller.ruleColor
                    }

                    Rectangle {
                        visible: root.controller.canSeek
                        anchors.verticalCenter: parent.verticalCenter
                        width: 2
                        height: 7
                        color: root.controller.accentQColor
                        x: Math.max(0, Math.min(parent.width - width, parent.width * scrubTrack.frac - 1))
                    }

                    MouseArea {
                        id: scrubMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        enabled: root.controller.canSeek && root.controller.lengthUs > 0
                        cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor

                        function seekAt(mx) {
                            var f = Math.max(0.0, Math.min(1.0, mx / Math.max(1.0, width)));
                            root.controller.scrubTo(f * root.controller.lengthUs);
                        }
                        onPressed: function(mouse) { seekAt(mouse.x); }
                        onPositionChanged: function(mouse) {
                            if (pressed) seekAt(mouse.x);
                        }
                    }
                }

                Text {
                    Layout.alignment: Qt.AlignVCenter
                    text: root.controller.durationText
                    color: root.controller.mutedColor
                    font.family: root.controller.fontMono
                    font.pixelSize: 9
                    verticalAlignment: Text.AlignVCenter
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: root.controller.ruleColor
            }
        }

        // -- Notification receipt strip ----------------------------------
        ColumnLayout {
            visible: root.controller.hasNotif
            Layout.fillWidth: true
            spacing: 8

            Item {
                Layout.fillWidth: true
                Layout.preferredHeight: 1

                Canvas {
                    anchors.fill: parent
                    property color dashColor: root.controller.ruleColor

                    onDashColorChanged: requestPaint()
                    onWidthChanged: requestPaint()
                    onHeightChanged: requestPaint()

                    onPaint: {
                        var ctx = getContext("2d");
                        ctx.reset();
                        if (width <= 1)
                            return;
                        ctx.fillStyle = dashColor;
                        for (var x = 0; x < width; x += 4)
                            ctx.fillRect(x, 0, 2, 1);
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 9

                Rectangle {
                    Layout.fillHeight: true
                    Layout.preferredWidth: 2
                    radius: 1
                    color: root.controller.accentQColor
                }

                Item {
                    Layout.alignment: Qt.AlignVCenter
                    Layout.preferredWidth: 24
                    Layout.preferredHeight: 24

                    Rectangle {
                        anchors.fill: parent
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
                    }

                    Image {
                        anchors.centerIn: parent
                        width: 12
                        height: 12
                        sourceSize: Qt.size(24, 24)
                        source: "image://lpicon/notifications-symbolic?color="
                            + encodeURIComponent(root.controller.accentColor.replace("#", ""))
                        smooth: true
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignVCenter
                    spacing: 2

                    Text {
                        Layout.fillWidth: true
                        text: root.controller.notifTitle
                        color: root.controller.inkColor
                        font.family: root.controller.fontMono
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                    }

                    Text {
                        visible: root.controller.notifBody.length > 0
                        Layout.fillWidth: true
                        text: root.controller.notifBody
                        color: root.controller.mutedColor
                        font.family: root.controller.fontMono
                        font.pixelSize: 10
                        elide: Text.ElideRight
                    }
                }

                IconButton {
                    controller: root.controller
                    Layout.alignment: Qt.AlignVCenter
                    label: "Dismiss notification"
                    iconName: "window-close-symbolic"
                    onClicked: root.controller.clearNotification()
                }
            }
        }
    }
}
