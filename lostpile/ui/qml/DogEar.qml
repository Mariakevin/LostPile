import QtQuick

Item {
    id: root
    required property var controller

    property color fillColor: controller.slipLoColor
    property color edgeColor: controller.ruleColor

    implicitWidth: 12
    implicitHeight: 12

    onFillColorChanged: canvas.requestPaint()
    onEdgeColorChanged: canvas.requestPaint()
    onWidthChanged: canvas.requestPaint()
    onHeightChanged: canvas.requestPaint()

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

            ctx.beginPath();
            ctx.moveTo(0, 0);
            ctx.lineTo(w, 0);
            ctx.lineTo(w, h);
            ctx.closePath();
            ctx.fillStyle = root.fillColor;
            ctx.fill();

            ctx.beginPath();
            ctx.moveTo(0, 0);
            ctx.lineTo(w, h);
            ctx.lineWidth = 1;
            ctx.strokeStyle = root.edgeColor;
            ctx.stroke();
        }
    }
}
