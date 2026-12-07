import QtQuick
import QtQuick.Effects
import QtQuick.Window
import org.kde.layershell as LayerShell

Window {
    id: win
    required property var controller

    readonly property int padX: 14
    readonly property int padTop: 0
    readonly property int padBottom: 18

    readonly property real targetWidth: controller.mode === "expanded"
        ? cardContent.implicitWidth
        : (controller.mode === "peek" ? peekContent.implicitWidth : pillContent.implicitWidth)

    readonly property real targetHeight: controller.mode === "expanded"
        ? cardContent.implicitHeight
        : (controller.mode === "peek" ? peekContent.implicitHeight : pillContent.implicitHeight)

    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.Tool
    visible: false

    width: Math.max(120, Math.ceil(shell.width) + padX * 2)
    height: Math.max(54, Math.ceil(shell.height) + padTop + padBottom)

    LayerShell.Window.anchors: LayerShell.Window.AnchorTop
    LayerShell.Window.layer: controller.layer === "overlay"
        ? LayerShell.Window.LayerOverlay
        : LayerShell.Window.LayerTop
    LayerShell.Window.exclusionZone: controller.overlapPanel ? -1 : 0
    LayerShell.Window.margins.top: controller.marginTop
    LayerShell.Window.scope: "lost-pile"
    LayerShell.Window.keyboardInteractivity: controller.mode === "expanded"
        ? LayerShell.Window.KeyboardInteractivityOnDemand
        : LayerShell.Window.KeyboardInteractivityNone
    LayerShell.Window.wantsToBeOnActiveScreen: controller.monitorName.length === 0

    function updateTargetScreen() {
        var name = controller.monitorName;
        var screens = Qt.application.screens;
        if (!screens || screens.length === 0)
            return;
        if (name && name.length > 0) {
            for (var i = 0; i < screens.length; ++i) {
                if (screens[i].name === name) {
                    win.screen = screens[i];
                    return;
                }
            }
        }
        win.screen = screens[0];
    }

    Connections {
        target: controller
        function onConfigChanged() {
            win.updateTargetScreen();
        }
    }

    Component.onCompleted: updateTargetScreen()
    onVisibleChanged: {
        controller.onVisibilityChanged(visible);
        if (visible)
            shell.updateBlur();
    }

    Item {
        id: stage
        anchors.fill: parent
        focus: true

        Keys.onEscapePressed: {
            if (controller.mode === "expanded") {
                controller.collapse();
            } else if (controller.mode === "peek") {
                controller.dismissPeek(true);
            }
        }

        Item {
            id: shell
            x: win.padX
            y: win.padTop
            width: win.targetWidth
            height: win.targetHeight
            transformOrigin: Item.Top

            readonly property bool notchTop: controller.shape === "notch"

            readonly property real topRadius: {
                if (controller.mode === "expanded")
                    return notchTop ? 0.0 : 14.0;
                if (controller.mode === "peek")
                    return notchTop ? 0.0 : (controller.shape === "squircle" ? 14.0 : height * 0.5);
                if (controller.shape === "squircle")
                    return 12.0;
                if (controller.shape === "slim")
                    return 10.0;
                if (notchTop)
                    return 0.0;
                return height * 0.5;
            }

            readonly property real bottomRadius: {
                if (controller.mode === "expanded")
                    return notchTop ? 16.0 : 14.0;
                if (controller.mode === "peek")
                    return notchTop ? 14.0 : (controller.shape === "squircle" ? 14.0 : height * 0.5);
                if (controller.shape === "squircle")
                    return 12.0;
                if (controller.shape === "slim")
                    return 10.0;
                if (notchTop)
                    return 14.0;
                return height * 0.5;
            }

            readonly property real shapeExp: controller.shape === "squircle"
                ? 3.25
                : (controller.shape === "notch" ? 2.65 : (controller.shape === "slim" ? 2.2 : 2.45))

            Accessible.name: "LostPile island"
            Accessible.role: Accessible.Button
            Accessible.description: controller.mode === "pill"
                ? "Expand LostPile"
                : (controller.mode === "peek" ? "Dismiss notification peek" : "Collapse LostPile")
            Accessible.onPressAction: controller.toggle()

            Behavior on width {
                SpringAnimation { spring: 6.0; damping: 0.55; epsilon: 0.3 }
            }
            Behavior on height {
                SpringAnimation { spring: 6.0; damping: 0.55; epsilon: 0.3 }
            }

            function updateBlur() {
                if (win.visible) {
                    controller.syncBlurRegion(x, y, width, height, topRadius, bottomRadius);
                }
            }

            onXChanged: updateBlur()
            onYChanged: updateBlur()
            onWidthChanged: updateBlur()
            onHeightChanged: updateBlur()
            onTopRadiusChanged: updateBlur()
            onBottomRadiusChanged: updateBlur()

            HoverHandler {
                id: shellHover
                onPointChanged: {
                    if (controller.mode === "pill" && hovered && shell.width > 1 && shell.height > 1) {
                        controller.onPointerMotion(
                            (point.position.x / shell.width) * 2.0 - 1.0,
                            (point.position.y / shell.height) * 2.0 - 1.0
                        );
                    }
                }
                onHoveredChanged: {
                    if (!hovered)
                        controller.onPointerLeave();
                }
            }

            // Left-click pill to expand / peek to dismiss; right-click anywhere on shell toggles
            TapHandler {
                acceptedButtons: Qt.LeftButton
                onTapped: {
                    if (controller.mode === "pill") {
                        controller.expand();
                    } else if (controller.mode === "peek") {
                        controller.dismissPeek(false);
                    }
                }
            }

            TapHandler {
                acceptedButtons: Qt.RightButton
                onTapped: controller.toggle()
            }

            // Card-stock shader surface wrapped with an unclipped paper shadow
            ShaderEffect {
                id: glassShader
                anchors.fill: parent
                visible: false
                vertexShader: controller.vertShaderUrl
                fragmentShader: controller.fragShaderUrl
                property vector4d uDims: Qt.vector4d(
                    width,
                    height,
                    0.0,
                    1.0
                )
                property vector4d uRadii: Qt.vector4d(
                    shell.topRadius,
                    shell.bottomRadius,
                    shell.shapeExp,
                    0.0
                )
                property color uTopColor: controller.topColor
                property color uBottomColor: controller.bottomColor
                property color uBorderColor: controller.borderColor
                property color uAccentColor: Qt.rgba(
                    controller.accentQColor.r,
                    controller.accentQColor.g,
                    controller.accentQColor.b,
                    0.30
                )
            }

            MultiEffect {
                anchors.fill: glassShader
                source: glassShader
                autoPaddingEnabled: true
                shadowEnabled: true
                shadowColor: controller.shadowColor
                shadowBlur: 0.35
                shadowVerticalOffset: 4
                shadowHorizontalOffset: 0
            }

            // Rounded clip container with blur-dissolve content transitions
            Item {
                anchors.fill: parent
                clip: true

                // 1. Collapsed Pill layer
                Item {
                    id: pillLayer
                    anchors.centerIn: parent
                    width: pillContent.implicitWidth
                    height: pillContent.implicitHeight
                    property bool active: controller.mode === "pill"
                    property real blurAmount: active ? 0.0 : 0.38
                    opacity: active ? 1.0 : 0.0
                    visible: opacity > 0.01
                    enabled: active

                    Behavior on opacity { NumberAnimation { duration: 170; easing.type: Easing.OutCubic } }
                    Behavior on blurAmount { NumberAnimation { duration: 170; easing.type: Easing.OutCubic } }

                    layer.enabled: blurAmount > 0.01
                    layer.effect: MultiEffect {
                        blurEnabled: true
                        blurMax: 10
                        blur: pillLayer.blurAmount
                    }

                    PillContent {
                        id: pillContent
                        anchors.fill: parent
                        controller: win.controller
                    }
                }

                // 2. Transient Peek layer
                Item {
                    id: peekLayer
                    anchors.centerIn: parent
                    width: peekContent.implicitWidth
                    height: peekContent.implicitHeight
                    property bool active: controller.mode === "peek"
                    property real blurAmount: active ? 0.0 : 0.38
                    property real slide: active ? 0.0 : -6.0
                    opacity: active ? 1.0 : 0.0
                    visible: opacity > 0.01
                    enabled: active

                    Behavior on opacity { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                    Behavior on slide { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                    Behavior on blurAmount { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }

                    transform: Translate { y: peekLayer.slide }

                    layer.enabled: blurAmount > 0.01
                    layer.effect: MultiEffect {
                        blurEnabled: true
                        blurMax: 10
                        blur: peekLayer.blurAmount
                    }

                    PeekContent {
                        id: peekContent
                        anchors.fill: parent
                        controller: win.controller
                    }
                }

                // 3. Expanded Dashboard Card layer
                Item {
                    id: cardLayer
                    anchors.top: parent.top
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: cardContent.implicitWidth
                    height: cardContent.implicitHeight
                    property bool active: controller.mode === "expanded"
                    property real blurAmount: active ? 0.0 : 0.38
                    property real slide: active ? 0.0 : -6.0
                    opacity: active ? 1.0 : 0.0
                    visible: opacity > 0.01
                    enabled: active

                    Behavior on opacity { NumberAnimation { duration: 190; easing.type: Easing.OutCubic } }
                    Behavior on slide { NumberAnimation { duration: 190; easing.type: Easing.OutCubic } }
                    Behavior on blurAmount { NumberAnimation { duration: 190; easing.type: Easing.OutCubic } }

                    transform: Translate { y: cardLayer.slide }

                    layer.enabled: blurAmount > 0.01
                    layer.effect: MultiEffect {
                        blurEnabled: true
                        blurMax: 10
                        blur: cardLayer.blurAmount
                    }

                    CardContent {
                        id: cardContent
                        anchors.fill: parent
                        controller: win.controller
                    }
                }
            }
        }
    }
}
