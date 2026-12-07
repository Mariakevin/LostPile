import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Window {
    id: prefWin
    required property var settingsCtrl

    readonly property color accent: settingsCtrl.accentQColor

    title: "LostPile Preferences"
    width: 520
    height: 660
    minimumWidth: 460
    minimumHeight: 560
    color: settingsCtrl.paperColor
    visible: false

    onClosing: settingsCtrl.notifyClosed()

    ButtonGroup { id: shapeGroup }
    ButtonGroup { id: layerGroup }
    ButtonGroup { id: themeGroup }
    ButtonGroup { id: accentModeGroup }

    // -- Controls ---------------------------------------------------------

    component CloseButton: Button {
        id: closeBtn
        implicitWidth: 28
        implicitHeight: 28
        padding: 0
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: "Close preferences"
        Accessible.role: Accessible.Button

        background: Rectangle {
            radius: 2
            color: (closeBtn.hovered || closeBtn.down)
                ? settingsCtrl.paperHiColor
                : "transparent"
            border.width: 1
            border.color: settingsCtrl.ruleColor
        }

        contentItem: Item {
            y: closeBtn.down ? 1 : 0

            Image {
                anchors.centerIn: parent
                width: 12
                height: 12
                sourceSize: Qt.size(24, 24)
                smooth: true
                source: "image://lpicon/window-close-symbolic?color="
                    + encodeURIComponent(settingsCtrl.inkColor.toString().replace("#", ""))
            }
        }

        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            z: 1
            radius: 4
            color: "transparent"
            border.width: 2
            border.color: prefWin.accent
            visible: closeBtn.activeFocus
        }
    }

    component LeverSwitch: Switch {
        id: lever
        property string label: ""
        implicitWidth: 34
        implicitHeight: 18
        padding: 0
        spacing: 0
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: label

        contentItem: Item {
            implicitWidth: 0
            implicitHeight: 0
        }

        indicator: Item {
            x: 0
            y: 0
            implicitWidth: 34
            implicitHeight: 18

            Rectangle {
                anchors.fill: parent
                radius: 2
                color: lever.checked
                    ? Qt.rgba(prefWin.accent.r, prefWin.accent.g, prefWin.accent.b, 0.18)
                    : "transparent"
                border.width: 1
                border.color: lever.checked ? prefWin.accent : settingsCtrl.ruleColor
                Behavior on color { ColorAnimation { duration: 90 } }
                Behavior on border.color { ColorAnimation { duration: 90 } }
            }

            Rectangle {
                width: 14
                height: 12
                y: 3
                x: lever.checked ? 18 : 2
                radius: 1
                color: lever.checked ? prefWin.accent : settingsCtrl.mutedColor
                Behavior on x {
                    NumberAnimation { duration: 90; easing.type: Easing.OutCubic }
                }
                Behavior on color { ColorAnimation { duration: 90 } }
            }
        }

        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            radius: 4
            color: "transparent"
            border.width: 2
            border.color: prefWin.accent
            visible: lever.activeFocus
        }
    }

    component RuledSlider: Slider {
        id: slider
        property string label: ""
        implicitWidth: 210
        implicitHeight: 24
        padding: 0
        focusPolicy: Qt.StrongFocus
        Accessible.name: label

        background: Item {
            x: slider.leftPadding
            y: slider.topPadding
            width: slider.availableWidth
            height: slider.availableHeight

            Item {
                id: track
                x: 0
                y: parent.height / 2 - height / 2
                width: parent.width
                height: 2

                Rectangle {
                    anchors.fill: parent
                    color: settingsCtrl.ruleColor
                }

                Rectangle {
                    width: track.width * slider.visualPosition
                    height: parent.height
                    color: prefWin.accent
                }

                Repeater {
                    model: 12
                    delegate: Rectangle {
                        required property int index
                        x: index * (track.width - 1) / 11
                        y: -7
                        width: 1
                        height: 4
                        color: settingsCtrl.ruleStrongColor
                    }
                }
            }
        }

        handle: Rectangle {
            x: slider.leftPadding + slider.visualPosition * (slider.availableWidth - width)
            y: slider.topPadding + slider.availableHeight / 2 - height / 2
            width: 3
            height: 16
            radius: 1
            color: prefWin.accent
        }

        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            radius: 3
            color: "transparent"
            border.width: 2
            border.color: prefWin.accent
            visible: slider.activeFocus
        }
    }

    component StampChoice: Button {
        id: stamp
        property string label: ""
        text: label
        checkable: true
        implicitHeight: 30
        implicitWidth: Math.max(64, labelText.implicitWidth + 22)
        padding: 0
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.role: Accessible.RadioButton
        Accessible.name: text

        contentItem: Text {
            id: labelText
            text: stamp.text
            color: settingsCtrl.inkColor
            font.family: settingsCtrl.fontMono
            font.pixelSize: 11
            font.weight: Font.Medium
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }

        background: Rectangle {
            radius: 2
            color: stamp.checked
                ? Qt.rgba(prefWin.accent.r, prefWin.accent.g, prefWin.accent.b, 0.14)
                : (stamp.hovered ? settingsCtrl.paperHiColor : "transparent")
            border.width: 1
            border.color: stamp.checked ? prefWin.accent : settingsCtrl.ruleColor
        }

        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            radius: 4
            color: "transparent"
            border.width: 2
            border.color: prefWin.accent
            visible: stamp.activeFocus
        }
    }

    component Picker: ComboBox {
        id: picker
        property string label: ""
        implicitWidth: 190
        implicitHeight: 30
        leftPadding: 10
        rightPadding: 10
        topPadding: 0
        bottomPadding: 0
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: label.length > 0 ? label : displayText

        background: Rectangle {
            radius: 2
            color: picker.hovered ? settingsCtrl.paperHiColor : "transparent"
            border.width: 1
            border.color: settingsCtrl.ruleColor
        }

        contentItem: Item {
            Text {
                anchors.left: parent.left
                anchors.right: chevron.left
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                text: picker.displayText
                color: settingsCtrl.inkColor
                font.family: settingsCtrl.fontMono
                font.pixelSize: 11
                elide: Text.ElideRight
                verticalAlignment: Text.AlignVCenter
            }

            Canvas {
                id: chevron
                width: 8
                height: 8
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                property color strokeColor: settingsCtrl.mutedColor

                onStrokeColorChanged: requestPaint()
                onPaint: {
                    var ctx = getContext("2d");
                    ctx.reset();
                    ctx.strokeStyle = strokeColor;
                    ctx.lineWidth = 1;
                    ctx.beginPath();
                    ctx.moveTo(0.5, 2.5);
                    ctx.lineTo(4, 6);
                    ctx.lineTo(7.5, 2.5);
                    ctx.stroke();
                }
            }
        }

        indicator: null

        delegate: ItemDelegate {
            id: pickerItem
            width: ListView.view ? ListView.view.width : 0
            height: 32
            hoverEnabled: true
            highlighted: picker.highlightedIndex === index

            background: Rectangle {
                color: pickerItem.highlighted
                    ? settingsCtrl.paperHiColor
                    : (picker.currentIndex === pickerItem.index
                        ? Qt.rgba(prefWin.accent.r, prefWin.accent.g, prefWin.accent.b, 0.10)
                        : "transparent")
            }

            contentItem: Text {
                leftPadding: 8
                rightPadding: 8
                text: modelData
                color: picker.currentIndex === pickerItem.index
                    ? prefWin.accent
                    : settingsCtrl.inkColor
                font.family: settingsCtrl.fontMono
                font.pixelSize: 11
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
            }
        }

        popup: Popup {
            y: picker.height + 2
            width: picker.width
            padding: 4

            background: Rectangle {
                radius: 2
                color: settingsCtrl.paperColor
                border.width: 1
                border.color: settingsCtrl.ruleColor
            }

            contentItem: ListView {
                implicitHeight: contentHeight
                model: picker.popup.visible ? picker.delegateModel : null
                clip: true
            }
        }

        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            radius: 4
            color: "transparent"
            border.width: 2
            border.color: prefWin.accent
            visible: picker.activeFocus
        }
    }

    component AccentSwatch: Button {
        id: swatch
        property string preset: ""
        property bool selected: false
        implicitWidth: 26
        implicitHeight: 26
        padding: 0
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.role: Accessible.RadioButton
        Accessible.name: "Accent " + preset

        onClicked: settingsCtrl.setStr("accent", preset)

        background: Item {
            Rectangle {
                anchors.centerIn: parent
                width: 18
                height: 18
                radius: 2
                color: swatch.preset
                border.width: swatch.hovered ? 1 : 0
                border.color: prefWin.accent
            }

            Rectangle {
                anchors.fill: parent
                radius: 3
                color: "transparent"
                border.width: 2
                border.color: settingsCtrl.inkColor
                visible: swatch.selected
            }
        }

        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            radius: 4
            color: "transparent"
            border.width: 2
            border.color: prefWin.accent
            visible: swatch.activeFocus
        }
    }

    // -- Row and heading primitives --------------------------------------

    component SettingRow: Item {
        id: row
        property string label: ""
        property string description: ""
        property string valueText: ""
        property bool last: false
        property Component control: null

        Layout.fillWidth: true
        implicitHeight: Math.max(50, body.implicitHeight + 16)

        RowLayout {
            id: body
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.rightMargin: 2
            anchors.verticalCenter: parent.verticalCenter
            spacing: 16

            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                spacing: 2

                RowLayout {
                    spacing: 8

                    Text {
                        text: row.label
                        color: settingsCtrl.inkColor
                        font.family: settingsCtrl.fontMono
                        font.pixelSize: 12
                        font.weight: Font.Medium
                    }

                    Text {
                        visible: row.valueText.length > 0
                        text: row.valueText
                        color: settingsCtrl.mutedColor
                        font.family: settingsCtrl.fontMono
                        font.pixelSize: 11
                    }
                }

                Text {
                    visible: row.description.length > 0
                    Layout.fillWidth: true
                    text: row.description
                    color: settingsCtrl.mutedColor
                    font.family: settingsCtrl.fontMono
                    font.pixelSize: 10
                    wrapMode: Text.WordWrap
                }
            }

            Loader {
                Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
                sourceComponent: row.control
                Layout.preferredWidth: item ? Math.max(item.implicitWidth, item.width) : 0
                Layout.preferredHeight: item ? Math.max(item.implicitHeight, item.height) : 0
            }
        }

        Rectangle {
            visible: !row.last
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: settingsCtrl.ruleColor
        }
    }

    component SectionHeading: RowLayout {
        id: heading
        property string title: ""

        Layout.fillWidth: true
        Layout.bottomMargin: 6
        spacing: 12

        Text {
            text: heading.title
            color: settingsCtrl.inkColor
            font.family: settingsCtrl.fontDisplay
            font.pixelSize: 18
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            Layout.alignment: Qt.AlignVCenter
            color: settingsCtrl.ruleColor
        }
    }

    // -- Window chrome ----------------------------------------------------

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Item {
            Layout.fillWidth: true
            implicitHeight: headerRow.implicitHeight + 28

            RowLayout {
                id: headerRow
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.leftMargin: 20
                anchors.rightMargin: 20
                anchors.topMargin: 16
                spacing: 8

                Text {
                    Layout.alignment: Qt.AlignBaseline
                    text: "LostPile"
                    color: settingsCtrl.inkColor
                    font.family: settingsCtrl.fontDisplay
                    font.pixelSize: 20
                }

                Text {
                    Layout.alignment: Qt.AlignBaseline
                    text: "Preferences"
                    color: settingsCtrl.mutedColor
                    font.family: settingsCtrl.fontMono
                    font.pixelSize: 11
                    font.capitalization: Font.AllUppercase
                    font.letterSpacing: 0.9
                }

                Item { Layout.fillWidth: true }

                CloseButton {
                    Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
                    onClicked: prefWin.close()
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: settingsCtrl.ruleColor
        }

        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            contentHeight: page.height

            background: Rectangle { color: "transparent" }

            ScrollBar.vertical: ScrollBar {
                parent: scroll
                x: scroll.width - width
                y: scroll.topPadding
                height: scroll.availableHeight
                z: 1
                padding: 0
                policy: ScrollBar.AsNeeded
                implicitWidth: 2

                background: Rectangle {
                    implicitWidth: 2
                    color: "transparent"
                }

                contentItem: Rectangle {
                    implicitWidth: 2
                    radius: 1
                    color: settingsCtrl.ruleStrongColor
                }
            }

            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            Item {
                id: page
                width: scroll.availableWidth
                height: content.implicitHeight + 18 + 24

                ColumnLayout {
                    id: content
                    x: 20
                    y: 18
                    width: page.width - 40
                    spacing: 22

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0

                        SectionHeading {
                            title: "Placement"
                        }

                        SettingRow {
                            label: "Shape"
                            description: "Silhouette of the collapsed island."
                            control: GridLayout {
                                columns: 2
                                columnSpacing: 6
                                rowSpacing: 6

                                Repeater {
                                    model: settingsCtrl.shapeKeys
                                    delegate: StampChoice {
                                        required property int index
                                        required property string modelData
                                        label: settingsCtrl.shapeLabels[index]
                                        checked: settingsCtrl.shape === modelData
                                        Layout.preferredWidth: 106
                                        ButtonGroup.group: shapeGroup
                                        onClicked: settingsCtrl.setStr("shape", modelData)
                                    }
                                }
                            }
                        }

                        SettingRow {
                            label: "Layer"
                            description: "Top stays under panels. Overlay floats above."
                            control: RowLayout {
                                spacing: 6

                                StampChoice {
                                    label: "Top"
                                    checked: settingsCtrl.layer === "top"
                                    implicitWidth: 84
                                    Layout.preferredWidth: 84
                                    ButtonGroup.group: layerGroup
                                    onClicked: settingsCtrl.setStr("layer", "top")
                                }

                                StampChoice {
                                    label: "Overlay"
                                    checked: settingsCtrl.layer === "overlay"
                                    implicitWidth: 84
                                    Layout.preferredWidth: 84
                                    ButtonGroup.group: layerGroup
                                    onClicked: settingsCtrl.setStr("layer", "overlay")
                                }
                            }
                        }

                        SettingRow {
                            label: "Overlap panel"
                            description: "Reserve space so panels do not cover the island."
                            control: LeverSwitch {
                                label: "Overlap panel"
                                checked: settingsCtrl.overlapPanel
                                onToggled: function(value) {
                                    settingsCtrl.setBool("overlap_panel", value);
                                }
                            }
                        }

                        SettingRow {
                            label: "Top margin"
                            description: "Distance from the top edge."
                            valueText: settingsCtrl.shape === "notch"
                                ? "Flush (notch)"
                                : settingsCtrl.marginTop + " px"
                            control: RuledSlider {
                                label: "Top margin"
                                from: 0
                                to: 80
                                stepSize: 2
                                value: settingsCtrl.marginTop
                                onMoved: settingsCtrl.setInt("margin_top", Math.round(value))
                            }
                        }

                        SettingRow {
                            label: "Monitor"
                            last: true
                            control: Picker {
                                label: "Monitor"
                                model: settingsCtrl.monitorLabels
                                currentIndex: settingsCtrl.monitorIndex
                                onActivated: function(index) {
                                    settingsCtrl.selectMonitorIndex(index);
                                }
                            }
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0

                        SectionHeading {
                            title: "Surface"
                        }

                        SettingRow {
                            label: "Theme"
                            description: "Paper stock and ink."
                            control: GridLayout {
                                columns: 2
                                columnSpacing: 6
                                rowSpacing: 6

                                Repeater {
                                    model: settingsCtrl.themeKeys
                                    delegate: StampChoice {
                                        required property int index
                                        required property string modelData
                                        label: settingsCtrl.themeLabels[index]
                                        checked: settingsCtrl.theme === modelData
                                        Layout.preferredWidth: 106
                                        ButtonGroup.group: themeGroup
                                        onClicked: settingsCtrl.setStr("theme", modelData)
                                    }
                                }
                            }
                        }

                        SettingRow {
                            label: "Surface opacity"
                            description: "How solid the card stock reads."
                            valueText: Math.round(settingsCtrl.opacity * 100) + "%"
                            control: RuledSlider {
                                label: "Surface opacity"
                                from: 0.30
                                to: 1.00
                                stepSize: 0.01
                                value: settingsCtrl.opacity
                                onMoved: settingsCtrl.setFloat(
                                    "opacity", Math.round(value * 100) / 100
                                )
                            }
                        }

                        SettingRow {
                            label: "24-hour clock"
                            description: "Show 09:41 instead of 9:41 AM."
                            last: true
                            control: LeverSwitch {
                                label: "24-hour clock"
                                checked: settingsCtrl.clock24h
                                onToggled: function(value) {
                                    settingsCtrl.setBool("clock_24h", value);
                                }
                            }
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0

                        SectionHeading {
                            title: "Accent"
                        }

                        SettingRow {
                            label: "Accent mode"
                            description: "Where the stamp ink comes from."
                            control: GridLayout {
                                columns: 2
                                columnSpacing: 6
                                rowSpacing: 6

                                Repeater {
                                    model: settingsCtrl.accentModeKeys
                                    delegate: StampChoice {
                                        required property int index
                                        required property string modelData
                                        label: settingsCtrl.accentModeLabels[index]
                                        checked: settingsCtrl.accentMode === modelData
                                        Layout.preferredWidth: 106
                                        ButtonGroup.group: accentModeGroup
                                        onClicked: settingsCtrl.setStr("accent_mode", modelData)
                                    }
                                }
                            }
                        }

                        SettingRow {
                            label: "Fallback accent"
                            description: "Used when artwork has no colour."
                            last: true
                            control: Flow {
                                width: 230
                                height: 28
                                spacing: 8

                                Repeater {
                                    model: settingsCtrl.accentPresets
                                    delegate: AccentSwatch {
                                        required property string modelData
                                        preset: modelData
                                        selected: settingsCtrl.fallbackAccent === modelData
                                    }
                                }
                            }
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0

                        SectionHeading {
                            title: "Peeks"
                        }

                        SettingRow {
                            label: "Peek duration"
                            description: "How long a peek stays before it retracts."
                            valueText: settingsCtrl.peekSeconds.toFixed(1) + " s"
                            control: RuledSlider {
                                label: "Peek duration"
                                from: 0.8
                                to: 8.0
                                stepSize: 0.2
                                value: settingsCtrl.peekSeconds
                                onMoved: settingsCtrl.setFloat(
                                    "peek_seconds", Math.round(value * 10) / 10
                                )
                            }
                        }

                        SettingRow {
                            label: "Do not disturb"
                            description: "Silence peeks and show the DND stamp."
                            last: true
                            control: LeverSwitch {
                                label: "Do not disturb"
                                checked: settingsCtrl.dnd
                                onToggled: function(value) {
                                    settingsCtrl.setBool("dnd", value);
                                }
                            }
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0

                        SectionHeading {
                            title: "Modules"
                        }

                        Repeater {
                            model: settingsCtrl.moduleKeys
                            delegate: SettingRow {
                                id: moduleRow
                                required property int index
                                required property string modelData
                                property string moduleKey: modelData

                                label: settingsCtrl.moduleTitles[index]
                                description: settingsCtrl.moduleSubtitles[index]
                                last: index === settingsCtrl.moduleKeys.length - 1

                                control: LeverSwitch {
                                    label: moduleRow.label
                                    checked: settingsCtrl.isModuleEnabled(moduleRow.moduleKey)
                                    onToggled: function(value) {
                                        settingsCtrl.setModule(moduleRow.moduleKey, value);
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: settingsCtrl.ruleColor
        }

        Item {
            Layout.fillWidth: true
            implicitHeight: footerRow.implicitHeight + 24

            RowLayout {
                id: footerRow
                anchors.fill: parent
                anchors.leftMargin: 20
                anchors.rightMargin: 20
                anchors.topMargin: 12
                anchors.bottomMargin: 12
                spacing: 8

                Text {
                    text: "Changes save automatically"
                    color: settingsCtrl.mutedColor
                    font.family: settingsCtrl.fontMono
                    font.pixelSize: 9
                    font.capitalization: Font.AllUppercase
                    font.letterSpacing: 0.9
                }

                Item { Layout.fillWidth: true }

                Text {
                    text: "v" + settingsCtrl.version
                    color: settingsCtrl.mutedColor
                    font.family: settingsCtrl.fontMono
                    font.pixelSize: 9
                }
            }
        }
    }

    Shortcut {
        sequence: "Escape"
        onActivated: prefWin.close()
    }
}
