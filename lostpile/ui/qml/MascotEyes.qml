import QtQuick

Item {
    id: root
    required property var controller

    implicitWidth: 24
    implicitHeight: 14

    property real gazeX: 0.0
    property real gazeY: 0.0
    property bool sleeping: false
    // Punched-paper eye: ink sclera, paper pupil on every stock.
    property color sclera: controller.inkColor
    property color pupil: controller.paperColor
    property color iris: controller.accentQColor
    property color catchlight: Qt.rgba(1.0, 1.0, 1.0, 0.7)

    property real smoothX: gazeX
    property real smoothY: gazeY
    property real blinkScale: 1.0
    property real sleepBlend: sleeping ? 1.0 : 0.0

    Behavior on smoothX {
        SpringAnimation { spring: 4.0; damping: 0.46; epsilon: 0.002 }
    }
    Behavior on smoothY {
        SpringAnimation { spring: 4.0; damping: 0.46; epsilon: 0.002 }
    }
    Behavior on sleepBlend {
        NumberAnimation { duration: 260; easing.type: Easing.InOutCubic }
    }

    onSmoothXChanged: canvas.requestPaint()
    onSmoothYChanged: canvas.requestPaint()
    onBlinkScaleChanged: canvas.requestPaint()
    onSleepBlendChanged: canvas.requestPaint()
    onScleraChanged: canvas.requestPaint()
    onPupilChanged: canvas.requestPaint()
    onIrisChanged: canvas.requestPaint()

    Timer {
        interval: 4100
        repeat: true
        running: root.visible && !root.sleeping
        onTriggered: blinkSeq.restart()
    }

    SequentialAnimation {
        id: blinkSeq
        NumberAnimation { target: root; property: "blinkScale"; to: 0.14; duration: 70; easing.type: Easing.InQuad }
        NumberAnimation { target: root; property: "blinkScale"; to: 1.0; duration: 110; easing.type: Easing.OutBack }
    }

    Canvas {
        id: canvas
        anchors.fill: parent
        antialiasing: true
        onPaint: {
            var ctx = getContext("2d");
            ctx.reset();
            var w = width;
            var h = height;
            if (w <= 1 || h <= 1)
                return;

            var cxs = [w * 0.29, w * 0.71];
            var cy = h * 0.50;
            var sx = w / 24.0;
            var sy = h / 14.0;
            var sr = root.sclera;
            var pr = root.pupil;
            var ir = root.iris;

            for (var i = 0; i < cxs.length; ++i) {
                var cx = cxs[i];

                if (root.sleepBlend > 0.55) {
                    var lidAlpha = 0.55 + 0.45 * ((root.sleepBlend - 0.55) / 0.45);
                    ctx.lineCap = "round";
                    ctx.beginPath();
                    ctx.arc(cx, cy + 0.6, 3.8 * sx, 0.16 * Math.PI, 0.84 * Math.PI);
                    ctx.lineWidth = 2.2;
                    ctx.strokeStyle = Qt.rgba(sr.r, sr.g, sr.b, 0.9 * lidAlpha);
                    ctx.stroke();
                    continue;
                }

                var open = root.blinkScale * (1.0 - root.sleepBlend * 0.7);

                ctx.beginPath();
                ctx.ellipse(cx - 4.4 * sx, cy - 4.4 * sy * open, 8.8 * sx, Math.max(1.7, 8.8 * sy * open));
                ctx.fillStyle = sr;
                ctx.fill();

                if (open > 0.45) {
                    var ix = cx + root.smoothX * 1.45;
                    var iy = cy + root.smoothY * 1.25;

                    ctx.beginPath();
                    ctx.arc(ix, iy, 2.25 * sx, 0, Math.PI * 2);
                    ctx.fillStyle = ir;
                    ctx.fill();

                    var px = cx + root.smoothX * 1.70;
                    var py = cy + root.smoothY * 1.45;
                    ctx.beginPath();
                    ctx.arc(px, py, 1.05 * sx, 0, Math.PI * 2);
                    ctx.fillStyle = pr;
                    ctx.fill();

                    ctx.beginPath();
                    ctx.arc(ix - 0.58 * sx, iy - 0.58 * sy, 0.58 * sx, 0, Math.PI * 2);
                    ctx.fillStyle = root.catchlight;
                    ctx.fill();
                }
            }
        }
    }
}
