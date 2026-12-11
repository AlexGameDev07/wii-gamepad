// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 AlexDev07
// Ventana de Wii Gamepad en Windows. Los datos vienen del objeto «app» (wii_windows_gui.py).
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 1040
    height: 700
    minimumWidth: 820
    minimumHeight: 560
    visible: false
    title: "Wii Gamepad"
    color: t.bg

    property int page: 0

    // --- tema: sigue el modo claro/oscuro y el color de acento de Windows
    QtObject {
        id: t
        readonly property bool dark: app.dark
        readonly property color accent: app.accent
        readonly property color bg: dark ? "#1f1f1f" : "#f3f3f3"
        readonly property color side: dark ? "#191919" : "#ebebeb"
        readonly property color card: dark ? "#2a2a2a" : "#ffffff"
        readonly property color cardHover: dark ? "#323232" : "#f7f7f7"
        readonly property color border: dark ? "#383838" : "#e3e3e3"
        readonly property color text: dark ? "#f5f5f5" : "#1b1b1b"
        readonly property color sub: dark ? "#a3a3a3" : "#616161"
        readonly property color danger: "#e5484d"
        readonly property color ok: "#2fb171"
        readonly property color warn: "#e8a33a"
        readonly property color chip: dark ? "#3a3a3a" : "#eeeeee"
        readonly property string font: Qt.platform.os === "windows" ? "Segoe UI Variable Text" : "Sans"
        readonly property string icons: app.iconFont
    }

    font.family: t.font
    font.pixelSize: 14

    palette.window: t.card
    palette.windowText: t.text
    palette.base: t.card
    palette.alternateBase: t.cardHover
    palette.text: t.text
    palette.button: t.card
    palette.buttonText: t.text
    palette.highlight: t.accent
    palette.highlightedText: "#ffffff"
    palette.placeholderText: t.sub
    palette.mid: t.border
    palette.dark: t.border
    palette.light: t.cardHover

    // --- piezas -----------------------------------------------------------------------

    component Icon: Text {
        property string glyph: ""
        text: t.icons ? glyph : ""
        visible: t.icons !== ""
        font.family: t.icons
        font.pixelSize: 16
        color: t.text
    }

    component Card: Rectangle {
        color: t.card
        radius: 10
        border.color: t.border
        border.width: 1
    }

    component Title: Label {
        font.pixelSize: 28
        font.weight: Font.DemiBold
        color: t.text
    }

    component SectionTitle: Label {
        font.pixelSize: 15
        font.weight: Font.DemiBold
        color: t.text
        topPadding: 4
    }

    component Sub: Label {
        color: t.sub
        wrapMode: Text.WordWrap
    }

    component AccentButton: Button {
        id: ab
        property string glyph: ""
        implicitHeight: 36
        leftPadding: 16
        rightPadding: 16
        contentItem: RowLayout {
            spacing: 8
            Icon { glyph: ab.glyph; color: "white"; visible: ab.glyph !== "" && t.icons !== "" }
            Label { text: ab.text; color: "white"; font.weight: Font.DemiBold }
        }
        background: Rectangle {
            radius: 6
            color: !ab.enabled ? Qt.rgba(t.accent.r, t.accent.g, t.accent.b, 0.45)
                   : ab.down ? Qt.darker(t.accent, 1.2) : ab.hovered ? Qt.lighter(t.accent, 1.1) : t.accent
        }
    }

    component SoftButton: Button {
        id: sb
        property string glyph: ""
        property bool danger: false
        implicitHeight: 36
        leftPadding: 14
        rightPadding: 14
        contentItem: RowLayout {
            spacing: 8
            Icon { glyph: sb.glyph; color: sb.danger ? t.danger : t.text; visible: sb.glyph !== "" && t.icons !== "" }
            Label { text: sb.text; color: sb.danger ? t.danger : t.text }
        }
        background: Rectangle {
            radius: 6
            color: sb.down ? t.border : sb.hovered ? t.cardHover : t.card
            border.color: t.border
        }
    }

    component Chip: Rectangle {
        property alias text: chipLabel.text
        property color tint: t.chip
        property color ink: t.text
        implicitWidth: chipLabel.implicitWidth + 16
        implicitHeight: 24
        radius: 12
        color: tint
        Label { id: chipLabel; anchors.centerIn: parent; font.pixelSize: 12; color: parent.ink }
    }

    component Combo: ComboBox {
        id: cb
        implicitHeight: 34
        background: Rectangle {
            radius: 6
            color: cb.hovered ? t.cardHover : t.card
            border.color: cb.activeFocus || cb.popup.visible ? t.accent : t.border
        }
        indicator: Label {
            x: cb.width - width - 12
            y: (cb.height - height) / 2
            text: "\u25BE"
            color: t.sub
        }
        contentItem: Label {
            leftPadding: 12
            rightPadding: 28
            text: cb.displayText
            color: t.text
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
    }

    component Toggle: Switch {
        id: sw
        implicitWidth: 44 + leftPadding + rightPadding
        implicitHeight: 28
        indicator: Rectangle {
            implicitWidth: 44
            implicitHeight: 22
            x: sw.leftPadding
            y: (sw.height - height) / 2
            radius: 11
            color: sw.checked ? t.accent : "transparent"
            border.color: sw.checked ? t.accent : t.sub
            Rectangle {
                x: sw.checked ? parent.width - width - 5 : 5
                y: (parent.height - height) / 2
                width: 12; height: 12; radius: 6
                color: sw.checked ? "white" : t.sub
                Behavior on x { NumberAnimation { duration: 120 } }
            }
        }
        contentItem: Item {}
    }

    component Slider_: Slider {
        id: sl
        background: Rectangle {
            x: sl.leftPadding
            y: sl.topPadding + sl.availableHeight / 2 - height / 2
            width: sl.availableWidth
            height: 4
            radius: 2
            color: t.chip
            Rectangle { width: sl.visualPosition * parent.width; height: parent.height; radius: 2; color: t.accent }
        }
        handle: Rectangle {
            x: sl.leftPadding + sl.visualPosition * (sl.availableWidth - width)
            y: sl.topPadding + sl.availableHeight / 2 - height / 2
            width: 20; height: 20; radius: 10
            color: t.card
            border.color: t.border
            Rectangle { anchors.centerIn: parent; width: sl.pressed ? 10 : 12; height: width; radius: width / 2; color: t.accent }
        }
    }

    // Una fila «nombre ……… [opción ▾]» de un editor
    component OptionRow: RowLayout {
        id: orow
        property string label: ""
        property var options: []
        property string value: ""
        signal picked(string id)
        Layout.fillWidth: true
        spacing: 12
        Label { text: orow.label; color: t.text; Layout.fillWidth: true; elide: Text.ElideRight }
        Combo {
            id: combo
            Layout.preferredWidth: 240
            model: orow.options
            textRole: "label"
            valueRole: "id"
            Component.onCompleted: currentIndex = indexOfValue(orow.value)
            onActivated: orow.picked(currentValue)
            Connections {
                target: orow
                function onValueChanged() { combo.currentIndex = combo.indexOfValue(orow.value) }
            }
        }
    }

    component NavItem: ItemDelegate {
        id: nav
        property string glyph: ""
        property int index: 0
        Layout.fillWidth: true
        implicitHeight: 40
        leftPadding: 14
        highlighted: win.page === index
        onClicked: win.page = index
        contentItem: RowLayout {
            spacing: 12
            Icon { glyph: nav.glyph; color: nav.highlighted ? t.accent : t.text }
            Label {
                text: nav.text
                color: t.text
                font.weight: nav.highlighted ? Font.DemiBold : Font.Normal
                Layout.fillWidth: true
            }
        }
        background: Rectangle {
            radius: 6
            color: nav.highlighted ? (t.dark ? "#2d2d2d" : "#ffffff") : nav.hovered ? (t.dark ? "#242424" : "#f5f5f5") : "transparent"
            Rectangle {
                visible: nav.highlighted
                width: 3; height: 16; radius: 2
                color: t.accent
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }

    // Aviso de una línea arriba de la página
    component Banner: Rectangle {
        property alias text: bannerText.text
        property color tint: t.warn
        Layout.fillWidth: true
        implicitHeight: bannerText.implicitHeight + 24
        radius: 8
        color: Qt.rgba(tint.r, tint.g, tint.b, t.dark ? 0.18 : 0.12)
        border.color: Qt.rgba(tint.r, tint.g, tint.b, 0.5)
        visible: text !== ""
        Label {
            id: bannerText
            anchors.fill: parent
            anchors.margins: 12
            wrapMode: Text.WordWrap
            color: t.text
            verticalAlignment: Text.AlignVCenter
        }
    }

    // Página con título y contenido que se desplaza
    component Page_: ScrollView {
        id: pg
        default property alias content: col.data
        property string title: ""
        property string subtitle: ""
        contentWidth: availableWidth
        clip: true
        ColumnLayout {
            id: col
            width: Math.min(pg.availableWidth - 64, 980)
            x: 32
            spacing: 16
            Item { implicitHeight: 12 }
            Title { text: pg.title }
            Sub { text: pg.subtitle; visible: text !== ""; Layout.fillWidth: true; Layout.topMargin: -8 }
        }
    }

    // --- estructura ---------------------------------------------------------------------

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 232
            color: t.side

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 4

                RowLayout {
                    Layout.margins: 6
                    Layout.bottomMargin: 18
                    spacing: 10
                    Image { source: app.iconUrl; sourceSize.width: 32; sourceSize.height: 32 }
                    ColumnLayout {
                        spacing: 0
                        Label { text: "Wii Gamepad"; font.pixelSize: 16; font.weight: Font.DemiBold; color: t.text }
                        Label { text: "Versión " + app.version; font.pixelSize: 11; color: t.sub }
                    }
                }
                NavItem { id: nav0; text: "Mandos"; glyph: ""; index: 0 }
                NavItem { id: nav1; text: "Perfiles"; glyph: ""; index: 1 }
                NavItem { id: nav2; text: "Modo mouse"; glyph: ""; index: 2 }
                NavItem { id: nav3; text: "Registro"; glyph: ""; index: 3 }
                Item { Layout.fillHeight: true }
                NavItem { id: nav4; text: "Ajustes"; glyph: ""; index: 4 }
            }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: win.page

            // ---- Mandos
            Page_ {
                title: "Mandos"
                subtitle: "Cada Wiimote conectado es un mando de Xbox para los juegos."

                Banner { text: app.error; tint: t.danger }
                Banner { text: app.notice; tint: t.warn }

                // versión nueva en GitHub
                Card {
                    Layout.fillWidth: true
                    visible: app.updateVersion !== ""
                    implicitHeight: updRow.implicitHeight + 28
                    border.color: t.accent
                    RowLayout {
                        id: updRow
                        anchors.fill: parent
                        anchors.margins: 14
                        spacing: 14
                        Text { text: "🎉"; font.pixelSize: 26; font.family: Qt.platform.os === "windows" ? "Segoe UI Emoji" : "Noto Color Emoji" }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Label { text: "Wii Gamepad " + app.updateVersion + " ya salió"; color: t.text; font.weight: Font.DemiBold }
                            Sub {
                                Layout.fillWidth: true
                                text: app.updateBusy ? app.updateState
                                      : app.updateInstallable ? "Se descarga e instala sola; tus perfiles se conservan."
                                      : "Mira las novedades y descárgala desde GitHub."
                            }
                        }
                        AccentButton {
                            text: app.updateInstallable ? "Actualizar" : "Ver novedades"
                            enabled: !app.updateBusy
                            onClicked: app.installUpdate()
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    AccentButton {
                        text: app.pairing ? "Buscando…" : "Emparejar Wiimote"
                        glyph: ""
                        enabled: !app.pairing
                        onClicked: app.pair()
                    }
                    SoftButton { text: "Olvidar emparejados"; glyph: ""; onClicked: forgetDialog.open() }
                    Item { Layout.fillWidth: true }
                }

                Card {
                    Layout.fillWidth: true
                    visible: app.pairing
                    implicitHeight: pairRow.implicitHeight + 32
                    border.color: t.accent
                    RowLayout {
                        id: pairRow
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 16
                        BusyIndicator { running: app.pairing; implicitWidth: 40; implicitHeight: 40 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Label { text: "Buscando Wiimotes"; font.weight: Font.DemiBold; color: t.text }
                            Sub {
                                Layout.fillWidth: true
                                text: "Quita la tapa de las pilas y presiona el botón rojo SYNC. Puedes hacerlo en varios Wiimotes a la vez."
                            }
                        }
                    }
                }

                Flow {
                    Layout.fillWidth: true
                    spacing: 14
                    visible: app.players.length > 0
                    Repeater {
                        model: app.players
                        Card {
                            id: playerCard
                            width: 300
                            height: 164
                            required property var modelData
                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 16
                                spacing: 10
                                RowLayout {
                                    spacing: 12
                                    Rectangle {
                                        width: 44; height: 44; radius: 22
                                        color: t.accent
                                        Label {
                                            anchors.centerIn: parent
                                            text: modelData.number
                                            color: "white"
                                            font.pixelSize: 20
                                            font.weight: Font.Bold
                                        }
                                    }
                                    ColumnLayout {
                                        spacing: 0
                                        Layout.fillWidth: true
                                        Label { text: modelData.name; font.pixelSize: 16; font.weight: Font.DemiBold; color: t.text }
                                        Label {
                                            text: modelData.profile + (modelData.customProfile ? "" : " (por defecto)")
                                            color: t.sub
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }
                                    SoftButton {
                                        text: t.icons === "" ? "Editar" : ""
                                        glyph: "\uE70F"
                                        visible: modelData.id !== undefined
                                        ToolTip.visible: hovered
                                        ToolTip.text: "Nombre y perfil de este Wiimote"
                                        onClicked: deviceDialog.edit(playerCard.modelData)
                                    }
                                }
                                RowLayout {
                                    spacing: 6
                                    Chip { text: "Nunchuk"; visible: modelData.nunchuk }
                                    Chip { text: "Classic Controller"; visible: modelData.classic }
                                    Chip { text: "Modo mouse"; visible: modelData.mouse; tint: t.accent; ink: "white" }
                                    Chip { text: "Solo Wiimote"; visible: !modelData.nunchuk && !modelData.classic }
                                }
                                Item { Layout.fillHeight: true }
                                RowLayout {
                                    spacing: 10
                                    visible: modelData.battery >= 0
                                    Layout.fillWidth: true
                                    Rectangle {
                                        Layout.fillWidth: true
                                        height: 6
                                        radius: 3
                                        color: t.chip
                                        Rectangle {
                                            width: parent.width * modelData.battery / 100
                                            height: parent.height
                                            radius: 3
                                            color: modelData.battery <= 20 ? t.danger : modelData.battery <= 40 ? t.warn : t.ok
                                        }
                                    }
                                    Label { text: modelData.battery + " %"; color: t.sub; font.pixelSize: 12 }
                                }
                                Sub { text: "Batería: leyendo…"; visible: modelData.battery < 0; font.pixelSize: 12 }
                            }
                        }
                    }
                }

                Card {
                    Layout.fillWidth: true
                    implicitHeight: emptyCol.implicitHeight + 64
                    visible: app.players.length === 0 && !app.pairing
                    ColumnLayout {
                        id: emptyCol
                        anchors.centerIn: parent
                        width: parent.width - 64
                        spacing: 8
                        Icon { glyph: ""; font.pixelSize: 40; color: t.sub; Layout.alignment: Qt.AlignHCenter }
                        Label {
                            text: "Ningún Wiimote conectado"
                            font.pixelSize: 18
                            font.weight: Font.DemiBold
                            color: t.text
                            Layout.alignment: Qt.AlignHCenter
                        }
                        Sub {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            text: "Si ya lo emparejaste, presiona cualquier botón del Wiimote. Si es la primera vez (o lo usaste en una Wii), toca «Emparejar Wiimote»."
                        }
                    }
                }

                Item { implicitHeight: 24 }
            }

            // ---- Perfiles
            Page_ {
                title: "Perfiles"
                subtitle: "Qué botón del mando de Xbox hace cada botón. Los cambios se aplican al instante, sin reiniciar."

                Card {
                    Layout.fillWidth: true
                    implicitHeight: profCol.implicitHeight + 32
                    ColumnLayout {
                        id: profCol
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 12
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            Combo {
                                id: editCombo
                                Layout.fillWidth: true
                                Layout.maximumWidth: 380
                                model: app.profiles
                                Component.onCompleted: currentIndex = find(app.editProfile)
                                onActivated: app.editProfile = currentText
                                Connections {
                                    target: app
                                    function onConfigChanged() { editCombo.currentIndex = editCombo.find(app.editProfile) }
                                }
                            }
                            Item { Layout.fillWidth: true }
                            SoftButton { text: "Nuevo"; glyph: ""; onClicked: nameDialog.ask("new") }
                            SoftButton {
                                id: moreBtn
                                text: t.icons === "" ? "Más ▾" : ""
                                glyph: ""
                                onClicked: moreMenu.open()
                                Menu {
                                    id: moreMenu
                                    y: moreBtn.height + 4
                                    MenuItem { text: "Duplicar…"; onTriggered: nameDialog.ask("duplicate") }
                                    MenuItem { text: "Renombrar…"; onTriggered: nameDialog.ask("rename") }
                                    MenuItem { text: "Restaurar valores"; onTriggered: app.resetProfile() }
                                    MenuSeparator {}
                                    MenuItem {
                                        text: "Borrar…"
                                        enabled: app.profiles.length > 1
                                        onTriggered: deleteDialog.open()
                                    }
                                }
                            }
                        }
                        Rectangle { Layout.fillWidth: true; height: 1; color: t.border }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Label { text: "Perfil por defecto"; color: t.text }
                                Sub {
                                    Layout.fillWidth: true
                                    text: "Lo usan los Wiimotes que no tienen un perfil elegido"
                                          + (app.profileUsers !== "" ? ". " + app.profileUsers : "")
                                }
                            }
                            Toggle {
                                checked: app.activeProfile === app.editProfile
                                enabled: !checked
                                onToggled: { app.activeProfile = app.editProfile; checked = Qt.binding(() => app.activeProfile === app.editProfile) }
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12
                    SectionTitle { text: "Botones" }
                    Item { Layout.fillWidth: true }
                    Row {
                        spacing: 0
                        Repeater {
                            model: app.padKeys
                            delegate: Button {
                                id: segBtn
                                required property var modelData
                                required property int index
                                readonly property bool on: app.padKey === modelData.id
                                implicitHeight: 34
                                leftPadding: 14
                                rightPadding: 14
                                contentItem: Label {
                                    text: segBtn.modelData.label
                                    color: t.text
                                    font.weight: segBtn.on ? Font.DemiBold : Font.Normal
                                }
                                background: Rectangle {
                                    color: segBtn.on ? t.chip : segBtn.hovered ? t.cardHover : t.card
                                    border.color: t.border
                                    radius: 6
                                }
                                onClicked: app.padKey = modelData.id
                            }
                        }
                    }
                    AccentButton { text: "Configurar con tu mando"; glyph: ""; onClicked: learnDialog.start() }
                }
                Card {
                    Layout.fillWidth: true
                    implicitHeight: padMap.implicitHeight + 32
                    PadMap {
                        id: padMap
                        x: 16; y: 16
                        width: parent.width - 32
                        model: app.padMap
                        fg: t.text
                        accent: t.accent
                        chipBg: t.chip
                        chipHover: t.border
                        textColor: t.text
                        fontFamily: t.font
                        onPicked: (spot, chip) => targetPicker.show(spot, chip)
                    }
                }
                Sub {
                    Layout.fillWidth: true
                    text: "Toca una etiqueta (o el botón en el dibujo) para elegir qué hace. Con «Configurar con tu mando» vas paso a paso apretando los botones en tu mando."
                }

                SectionTitle { text: "Sticks" }
                Card {
                    Layout.fillWidth: true
                    implicitHeight: dzRow.implicitHeight + 32
                    RowLayout {
                        id: dzRow
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Label { text: "Zona muerta"; color: t.text }
                            Sub { text: "Cuánto hay que mover el stick (del Nunchuk o del Classic) para que cuente"; Layout.fillWidth: true }
                        }
                        Slider_ {
                            id: dz
                            Layout.preferredWidth: 220
                            from: 0; to: 0.4; stepSize: 0.01
                            value: app.deadzone
                            onMoved: app.deadzone = value
                        }
                        Label { text: Math.round(dz.value * 100) + " %"; color: t.sub; Layout.preferredWidth: 40 }
                    }
                }
                Item { implicitHeight: 24 }
            }

            // ---- Modo mouse
            Page_ {
                title: "Modo mouse"
                subtitle: "Usa el Wiimote como mouse para moverte por Windows sin levantarte."

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        SectionTitle { text: "Tu mando" }
                        Sub { Layout.fillWidth: true; text: "Los botones se nombran como en él." }
                    }
                    Row {
                        Repeater {
                            model: app.mousePads
                            delegate: Button {
                                id: mpBtn
                                required property var modelData
                                readonly property bool on: app.mousePad === modelData.id
                                implicitHeight: 34
                                leftPadding: 14
                                rightPadding: 14
                                contentItem: Label { text: mpBtn.modelData.label; color: t.text; font.weight: mpBtn.on ? Font.DemiBold : Font.Normal }
                                background: Rectangle { color: mpBtn.on ? t.chip : mpBtn.hovered ? t.cardHover : t.card; border.color: t.border; radius: 6 }
                                onClicked: app.mousePad = modelData.id
                            }
                        }
                    }
                }

                Card {
                    Layout.fillWidth: true
                    implicitHeight: mouseCol.implicitHeight + 32
                    ColumnLayout {
                        id: mouseCol
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 12
                        OptionRow {
                            label: "Entrar y salir"
                            options: app.mouseToggleOptions
                            value: app.mouseCombo
                            onPicked: id => app.mouseCombo = id
                        }
                        OptionRow {
                            label: "El puntero se mueve con"
                            options: app.mouseMoveOptions
                            value: app.mouseMove
                            onPicked: id => app.mouseMove = id
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            Label { text: "Velocidad del puntero"; color: t.text; Layout.fillWidth: true }
                            Slider_ {
                                id: speed
                                Layout.preferredWidth: 240
                                from: 0.3; to: 3.0; stepSize: 0.1
                                value: app.mouseSpeed
                                onMoved: app.mouseSpeed = value
                            }
                            Label { text: "×" + speed.value.toFixed(1); color: t.sub; Layout.preferredWidth: 36 }
                        }
                    }
                }

                SectionTitle { text: "Botones" }
                Card {
                    Layout.fillWidth: true
                    implicitHeight: mouseMap.implicitHeight + 32
                    PadMap {
                        id: mouseMap
                        x: 16; y: 16
                        width: parent.width - 32
                        model: app.mouseMap
                        fg: t.text
                        accent: t.accent
                        chipBg: t.chip
                        chipHover: t.border
                        textColor: t.text
                        fontFamily: t.font
                        onPicked: (spot, chip) => targetPicker.show(spot, chip, mouseMap)
                    }
                }
                Sub {
                    Layout.fillWidth: true
                    text: "Toca un botón del dibujo o su etiqueta para cambiar lo que hace."
                          + (app.mousePad === "classic" ? " x, y y el stick derecho no se usan en el modo mouse."
                                                        : " El B del Wiimote está por detrás (punteado).")
                }

                RowLayout {
                    Layout.fillWidth: true
                    SectionTitle { text: "Combinaciones"; Layout.fillWidth: true }
                    SoftButton { text: "Añadir"; glyph: ""; onClicked: comboDialog.ask() }
                }
                Card {
                    Layout.fillWidth: true
                    implicitHeight: combosCol.implicitHeight + 24
                    ColumnLayout {
                        id: combosCol
                        anchors.fill: parent
                        anchors.margins: 12
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        spacing: 6
                        Sub {
                            Layout.fillWidth: true
                            text: "De 2 a 4 botones apretados casi a la vez. Si C o Z están en una combinación, su función normal actúa al soltarlos."
                        }
                        Repeater {
                            model: app.mouseCombos
                            delegate: RowLayout {
                                id: comboRow
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: 10
                                opacity: modelData.usable ? 1 : 0.55
                                Label { text: comboRow.modelData.buttons; color: t.text; font.weight: Font.DemiBold }
                                Label { text: comboRow.modelData.action; color: t.sub; Layout.fillWidth: true; elide: Text.ElideRight }
                                SoftButton {
                                    text: t.icons === "" ? "Quitar" : ""
                                    glyph: ""
                                    ToolTip.visible: hovered
                                    ToolTip.text: "Quitar esta combinación"
                                    onClicked: app.removeCombo(comboRow.modelData.index)
                                }
                            }
                        }
                        Sub { visible: app.mouseCombos.length === 0; text: "No hay combinaciones." }
                    }
                }

                Card {
                    Layout.fillWidth: true
                    implicitHeight: kbCol.implicitHeight + 32
                    ColumnLayout {
                        id: kbCol
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 4
                        Label { text: "Teclado en pantalla"; color: t.text; font.weight: Font.DemiBold }
                        Sub {
                            Layout.fillWidth: true
                            text: "Se abre con el botón que tenga «Teclado en pantalla» (el 2, de entrada). Con el teclado visible, la cruceta o el stick eligen la tecla, A la escribe, B borra, C lo cierra, Z pone mayúsculas, 1 es espacio, 2 es Enter y Home muestra los atajos."
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Sub { Layout.fillWidth: true; text: "Vuelve a dejar el modo mouse como venía." }
                    SoftButton { text: "Restaurar el modo mouse"; danger: true; onClicked: app.restoreMouse() }
                }
                Item { implicitHeight: 24 }
            }

            // ---- Registro
            Page_ {
                title: "Registro"
                subtitle: "Lo que va pasando. Si algo falla, copia esto y envíalo."

                RowLayout {
                    spacing: 10
                    SoftButton { text: "Copiar todo"; glyph: ""; onClicked: app.copyLog() }
                    SoftButton { text: "Abrir carpeta"; glyph: ""; onClicked: app.openLogFolder() }
                    SoftButton { text: "Anotar diagnóstico"; glyph: ""; onClicked: app.dumpThreads() }
                }
                Card {
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.max(320, win.height - 260)
                    ScrollView {
                        id: logScroll
                        anchors.fill: parent
                        anchors.margins: 1
                        TextArea {
                            id: logArea
                            text: app.log
                            readOnly: true
                            selectByMouse: true
                            wrapMode: TextEdit.Wrap
                            font.family: Qt.platform.os === "windows" ? "Cascadia Mono" : "Monospace"
                            font.pixelSize: 12
                            color: t.text
                            padding: 12
                            background: null
                            onTextChanged: cursorPosition = length
                        }
                    }
                }
            }

            // ---- Ajustes
            Page_ {
                title: "Ajustes"

                Card {
                    Layout.fillWidth: true
                    implicitHeight: setCol.implicitHeight + 32
                    ColumnLayout {
                        id: setCol
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 14
                        RowLayout {
                            Layout.fillWidth: true
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Label { text: "Abrir al iniciar Windows"; color: t.text }
                                Sub { text: "Arranca en la bandeja, listo para cuando enciendas un Wiimote."; Layout.fillWidth: true }
                            }
                            Toggle { checked: app.startWithWindows; onToggled: app.startWithWindows = checked }
                        }
                        Rectangle { Layout.fillWidth: true; height: 1; color: t.border }
                        RowLayout {
                            Layout.fillWidth: true
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Label { text: "Vibración"; color: t.text }
                                Sub { text: "Los juegos hacen vibrar el Wiimote."; Layout.fillWidth: true }
                            }
                            Toggle { checked: app.rumble; onToggled: app.rumble = checked }
                        }
                        Rectangle { Layout.fillWidth: true; height: 1; color: t.border }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Label { text: "Apagar sin uso"; color: t.text }
                                Sub { text: "Ahorra pilas; para volver a usarlo, pulsa 1+2."; Layout.fillWidth: true }
                            }
                            Combo {
                                id: idleCombo
                                Layout.preferredWidth: 200
                                model: app.idleOptions
                                textRole: "label"
                                valueRole: "id"
                                Component.onCompleted: currentIndex = indexOfValue(app.idleTimeout)
                                onActivated: app.idleTimeout = currentValue
                                Connections {
                                    target: app
                                    function onConfigChanged() { idleCombo.currentIndex = idleCombo.indexOfValue(app.idleTimeout) }
                                }
                            }
                        }
                    }
                }

                SectionTitle { text: "Avisos" }
                Card {
                    Layout.fillWidth: true
                    implicitHeight: alertCol.implicitHeight + 32
                    ColumnLayout {
                        id: alertCol
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 10
                        Sub { text: "Cada aviso puede sonar en la PC y mostrar una notificación."; Layout.fillWidth: true }
                        Repeater {
                            model: app.alertRows
                            delegate: ColumnLayout {
                                id: alertRow
                                required property var modelData
                                required property int index
                                Layout.fillWidth: true
                                spacing: 10
                                Rectangle { visible: alertRow.index > 0; Layout.fillWidth: true; height: 1; color: t.border }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 10
                                    Label { text: alertRow.modelData.label; color: t.text; Layout.fillWidth: true; elide: Text.ElideRight }
                                    Combo {
                                        id: soundCombo
                                        Layout.preferredWidth: 190
                                        model: app.soundOptions
                                        textRole: "label"
                                        valueRole: "id"
                                        Component.onCompleted: currentIndex = Math.max(0, indexOfValue(alertRow.modelData.sound))
                                        onActivated: app.setSound(alertRow.modelData.id, currentValue)
                                    }
                                    SoftButton {
                                        glyph: "\uE768"
                                        text: t.icons === "" ? "▶" : ""
                                        enabled: alertRow.modelData.sound !== ""
                                        ToolTip.visible: hovered
                                        ToolTip.text: "Escuchar"
                                        onClicked: app.playSound(alertRow.modelData.sound)
                                    }
                                    Label { text: "Notificación"; color: t.sub }
                                    Toggle {
                                        checked: alertRow.modelData.notify
                                        onToggled: app.setNotify(alertRow.modelData.id, checked)
                                    }
                                }
                            }
                        }
                        Rectangle { Layout.fillWidth: true; height: 1; color: t.border }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Label { text: "Tus sonidos"; color: t.text }
                                Sub { text: "Copia archivos .wav a " + app.soundFolder; Layout.fillWidth: true; wrapMode: Text.WrapAnywhere }
                            }
                            SoftButton { text: "Abrir carpeta"; onClicked: app.openSoundFolder() }
                        }
                    }
                }

                SectionTitle { text: "Actualizaciones" }
                Card {
                    Layout.fillWidth: true
                    implicitHeight: updCol.implicitHeight + 32
                    ColumnLayout {
                        id: updCol
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 12
                        RowLayout {
                            Layout.fillWidth: true
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Label { text: "Avisar de versiones nuevas"; color: t.text }
                                Sub { text: "Mira en GitHub dos veces al día. Tienes la " + app.version + "."; Layout.fillWidth: true }
                            }
                            Toggle { checked: app.checkUpdatesOn; onToggled: app.checkUpdatesOn = checked }
                        }
                        Sub {
                            Layout.fillWidth: true
                            visible: text !== ""
                            text: app.updateState
                            color: app.updateVersion !== "" ? t.text : t.sub
                        }
                        ProgressBar {
                            id: updBar
                            Layout.fillWidth: true
                            visible: app.updateBusy && app.updateProgress >= 0
                            value: Math.max(0, app.updateProgress)
                            background: Rectangle { implicitHeight: 6; radius: 3; color: t.chip }
                            contentItem: Item {
                                Rectangle { width: updBar.visualPosition * parent.width; height: parent.height; radius: 3; color: t.accent }
                            }
                        }
                        RowLayout {
                            spacing: 10
                            SoftButton { text: "Buscar ahora"; enabled: !app.updateBusy; onClicked: app.checkUpdates(true) }
                            AccentButton {
                                visible: app.updateVersion !== ""
                                enabled: !app.updateBusy
                                text: app.updateInstallable ? "Actualizar a la " + app.updateVersion : "Descargar la " + app.updateVersion
                                onClicked: app.installUpdate()
                            }
                        }
                    }
                }

                SectionTitle { text: "Acerca de" }
                Card {
                    Layout.fillWidth: true
                    implicitHeight: aboutCol.implicitHeight + 32
                    ColumnLayout {
                        id: aboutCol
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 8
                        Label { text: "Wii Gamepad " + app.version + " para Windows (beta)"; color: t.text; font.weight: Font.DemiBold }
                        Sub {
                            Layout.fillWidth: true
                            text: "Software libre (GPL-3.0) de AlexDev07. Usa ViGEmBus para el mando de Xbox virtual."
                        }
                        RowLayout {
                            spacing: 10
                            SoftButton { text: "Ver el tutorial"; onClicked: tour.start("intro") }
                            SoftButton { text: "Tutorial del modo mouse"; onClicked: tour.start("mouse") }
                        }
                        RowLayout {
                            spacing: 10
                            SoftButton { text: "Página del proyecto"; onClicked: app.openUrl("https://github.com/AlexGameDev07/wii-gamepad") }
                            SoftButton { text: "Reportar un problema"; onClicked: app.openUrl("https://github.com/AlexGameDev07/wii-gamepad/issues") }
                        }
                    }
                }
                SoftButton { text: "Salir de Wii Gamepad"; glyph: ""; danger: true; onClicked: app.quit() }
                Item { implicitHeight: 24 }
            }
        }
    }

    // --- tutorial: una burbuja que explica cada apartado y lo ilumina en la barra lateral ---
    readonly property var navItems: [nav0, nav1, nav2, nav3, nav4]

    onVisibleChanged: if (visible) Qt.callLater(tour.auto)
    Connections {
        target: app
        function onPlayersChanged() { Qt.callLater(tour.auto) }
    }

    Item {
        id: tour
        anchors.fill: parent
        z: 1000
        visible: opacity > 0
        opacity: active ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 180 } }

        property bool active: false
        property string name: ""
        property var steps: []
        property int index: 0
        readonly property var step: steps.length ? steps[index] : null
        readonly property Item target: step && step.page >= 0 ? win.navItems[step.page] : null
        property rect spot: Qt.rect(0, 0, 0, 0)
        readonly property bool last: index === steps.length - 1

        function auto() {
            if (active || !win.visible)
                return
            if (app.tourPending("intro"))
                start("intro")
            else if (app.players.some(p => p.mouse) && app.tourPending("mouse"))
                start("mouse")
        }
        function start(n) {
            name = n
            steps = app.tourSteps(n)
            index = 0
            active = true
            show()
            forceActiveFocus()
        }
        function show() {
            if (step && step.page >= 0)
                win.page = step.page
            spot = target ? target.mapToItem(tour, 0, 0, target.width, target.height) : Qt.rect(0, 0, 0, 0)
            bounce.restart()
        }
        function go(d) {
            if (index + d < 0)
                return
            if (index + d >= steps.length)
                return finish()
            index += d
            show()
        }
        function finish() {
            app.tourDone(name)
            active = false
            if (name === "intro")
                win.page = 0
        }
        onWidthChanged: if (active) show()
        onHeightChanged: if (active) show()

        Keys.onEscapePressed: finish()
        Keys.onRightPressed: go(1)
        Keys.onLeftPressed: go(-1)
        Keys.onReturnPressed: go(1)

        // fondo oscuro que no deja tocar lo de atrás
        Rectangle {
            anchors.fill: parent
            color: "#000000"
            opacity: t.dark ? 0.55 : 0.42
            MouseArea { anchors.fill: parent; hoverEnabled: true; onClicked: {} }
        }

        // el apartado del que se habla, iluminado encima del fondo
        ShaderEffectSource {
            visible: tour.target !== null
            sourceItem: tour.target
            x: tour.spot.x; y: tour.spot.y
            width: tour.spot.width; height: tour.spot.height
            live: true
        }
        Rectangle {
            id: ring
            visible: tour.target !== null
            x: tour.spot.x - 4; y: tour.spot.y - 4
            width: tour.spot.width + 8; height: tour.spot.height + 8
            radius: 9
            color: "transparent"
            border.color: t.accent
            border.width: 2
            SequentialAnimation on opacity {
                running: tour.active && ring.visible
                loops: Animation.Infinite
                NumberAnimation { to: 0.35; duration: 700; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 700; easing.type: Easing.InOutSine }
            }
        }

        // la tarjeta: junto al apartado o en el centro
        Rectangle {
            id: bubble
            width: 390
            height: bubbleCol.implicitHeight + 40
            radius: 18
            color: t.card
            border.color: t.border
            x: tour.target ? tour.spot.x + tour.spot.width + 26 : (tour.width - width) / 2
            y: tour.target ? Math.max(16, Math.min(tour.height - height - 16, tour.spot.y + tour.spot.height / 2 - 52))
                           : (tour.height - height) / 2
            Behavior on x { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
            Behavior on y { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }

            // la flechita hacia el apartado
            Rectangle {
                visible: tour.target !== null
                width: 16; height: 16
                rotation: 45
                color: t.card
                border.color: t.border
                x: -8
                y: tour.spot.y + tour.spot.height / 2 - bubble.y - 8
                z: -1
            }

            ColumnLayout {
                id: bubbleCol
                x: 20; y: 20
                width: parent.width - 40
                spacing: 12

                RowLayout {
                    spacing: 14
                    Rectangle {
                        id: blob
                        width: 64; height: 64; radius: 32
                        gradient: Gradient {
                            GradientStop { position: 0; color: Qt.lighter(t.accent, 1.35) }
                            GradientStop { position: 1; color: t.accent }
                        }
                        Text {
                            anchors.centerIn: parent
                            text: tour.step ? tour.step.emoji : ""
                            font.pixelSize: 32
                            font.family: Qt.platform.os === "windows" ? "Segoe UI Emoji" : "Noto Color Emoji"
                        }
                        SequentialAnimation {
                            id: bounce
                            NumberAnimation { target: blob; property: "scale"; from: 0.6; to: 1.12; duration: 190; easing.type: Easing.OutQuad }
                            NumberAnimation { target: blob; property: "scale"; to: 0.95; duration: 120 }
                            NumberAnimation { target: blob; property: "scale"; to: 1; duration: 120 }
                        }
                        SequentialAnimation on rotation {
                            running: tour.active
                            loops: Animation.Infinite
                            NumberAnimation { to: 6; duration: 900; easing.type: Easing.InOutSine }
                            NumberAnimation { to: -6; duration: 900; easing.type: Easing.InOutSine }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Label {
                            text: tour.name === "mouse" ? "Modo mouse · " + (tour.index + 1) + " de " + tour.steps.length
                                                        : "Conoce Wii Gamepad · " + (tour.index + 1) + " de " + tour.steps.length
                            color: t.accent
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                        }
                        Label {
                            Layout.fillWidth: true
                            text: tour.step ? tour.step.title : ""
                            color: t.text
                            font.pixelSize: 19
                            font.weight: Font.Bold
                            wrapMode: Text.WordWrap
                        }
                    }
                }
                Label {
                    Layout.fillWidth: true
                    text: tour.step ? tour.step.text : ""
                    color: t.sub
                    wrapMode: Text.WordWrap
                    lineHeight: 1.15
                }
                RowLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    spacing: 6
                    Repeater {
                        model: tour.steps.length
                        Rectangle {
                            required property int index
                            Layout.preferredWidth: index === tour.index ? 18 : 7
                            Layout.preferredHeight: 7
                            radius: 4
                            color: index === tour.index ? t.accent : t.chip
                            Behavior on Layout.preferredWidth { NumberAnimation { duration: 180 } }
                        }
                    }
                    Item { Layout.fillWidth: true }
                    Button {
                        id: skip
                        visible: !tour.last
                        flat: true
                        contentItem: Label { text: "Saltar"; color: skip.hovered ? t.text : t.sub }
                        background: Item {}
                        onClicked: tour.finish()
                    }
                    SoftButton { text: "Atrás"; visible: tour.index > 0; onClicked: tour.go(-1) }
                    AccentButton {
                        text: tour.last ? (tour.name === "mouse" ? "¡Entendido!" : "¡A jugar!") : "Siguiente"
                        onClicked: tour.go(1)
                    }
                }
            }
        }
    }

    // --- diálogos y avisos -------------------------------------------------------------

    component Dialog_: Dialog {
        modal: true
        anchors.centerIn: parent
        width: 420
        padding: 20
        background: Rectangle { color: t.card; radius: 12; border.color: t.border }
        header: Label {
            text: parent.title
            padding: 20
            bottomPadding: 0
            font.pixelSize: 18
            font.weight: Font.DemiBold
            color: t.text
        }
    }

    Dialog_ {
        id: forgetDialog
        title: "¿Olvidar los Wiimotes?"
        ColumnLayout {
            anchors.fill: parent
            spacing: 16
            Sub {
                Layout.fillWidth: true
                text: "Windows los borra de su lista. Para volver a usarlos habrá que emparejarlos otra vez con el botón rojo SYNC."
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 10
                SoftButton { text: "Cancelar"; onClicked: forgetDialog.close() }
                AccentButton { text: "Olvidar"; onClicked: { app.forget(); forgetDialog.close() } }
            }
        }
    }

    // Nombre para un perfil nuevo, duplicado o renombrado
    Dialog_ {
        id: nameDialog
        property string mode: "new"
        function ask(m) {
            mode = m
            nameField.text = m === "new" ? "Mi perfil" : m === "duplicate" ? app.editProfile + " (copia)" : app.editProfile
            nameError.text = ""
            open()
            nameField.selectAll()
            nameField.forceActiveFocus()
        }
        title: mode === "new" ? "Nuevo perfil" : mode === "duplicate" ? "Duplicar perfil" : "Renombrar perfil"
        ColumnLayout {
            anchors.fill: parent
            spacing: 12
            Sub {
                Layout.fillWidth: true
                visible: nameDialog.mode !== "rename"
                text: nameDialog.mode === "new" ? "Empieza con el layout recomendado." : "Empieza como una copia de «" + app.editProfile + "»."
            }
            TextField {
                id: nameField
                Layout.fillWidth: true
                placeholderText: "Nombre (p. ej. el juego)"
                color: t.text
                onAccepted: nameOk.clicked()
            }
            Label { id: nameError; color: t.danger; visible: text !== "" }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 10
                SoftButton { text: "Cancelar"; onClicked: nameDialog.close() }
                AccentButton {
                    id: nameOk
                    text: nameDialog.mode === "new" ? "Crear" : nameDialog.mode === "duplicate" ? "Duplicar" : "Renombrar"
                    onClicked: {
                        const n = nameField.text
                        nameError.text = nameDialog.mode === "new" ? app.newProfile(n)
                                       : nameDialog.mode === "duplicate" ? app.duplicateProfile(n) : app.renameProfile(n)
                        if (nameError.text === "") nameDialog.close()
                    }
                }
            }
        }
    }

    // Qué hace un botón: los destinos del mando de Xbox (A/B/X/Y con sus colores), como TargetGrid
    Popup {
        id: targetPicker
        property var spot: null
        property Item chip: null
        property Item owner: padMap  // el PadMap de donde viene (perfiles o modo mouse)
        function show(sp, c, from) {
            spot = sp
            chip = c
            owner = from || padMap
            owner.hover = sp.src
            open()
            Qt.callLater(place)
        }
        // Debajo de la etiqueta; si no cabe, encima; y siempre dentro de la ventana.
        function place() {
            if (!chip)
                return
            const top = chip.mapToItem(win.contentItem, 0, 0)
            const h = height
            x = Math.max(8, Math.min(top.x, win.width - width - 8))
            if (top.y + chip.height + 6 + h <= win.height - 8)
                y = top.y + chip.height + 6
            else if (top.y - 6 - h >= 8)
                y = top.y - 6 - h
            else
                y = Math.max(8, win.height - h - 8)
        }
        onClosed: owner.hover = ""
        onHeightChanged: if (visible) place()
        onOpened: place()
        width: 340
        padding: 14
        modal: false
        background: Rectangle { color: t.card; radius: 10; border.color: t.border }
        readonly property var faceColors: ({ A: "#2ec27e", B: "#e01b24", X: "#3584e4", Y: "#f6d32d" })
        readonly property bool mouse: spot !== null && spot.mouse === true
        readonly property string current: spot ? spot.current : ""
        function pick(value) {
            if (mouse)
                app.setMouseSpot(spot.src, value)
            else
                app.setSpot(spot.src, value)
            close()
        }
        contentItem: ColumnLayout {
            spacing: 8
            Label {
                text: targetPicker.spot ? "Qué hace «" + targetPicker.spot.title + "»" : ""
                color: t.text
                font.weight: Font.DemiBold
            }
            Sub {
                Layout.fillWidth: true
                visible: targetPicker.spot !== null && targetPicker.spot.pointer === true
                font.pixelSize: 12
                text: "Ahora la cruceta mueve el puntero. Lo que elijas se usa cuando no lo mueve."
            }
            // sticks: una lista
            Repeater {
                model: !targetPicker.spot || targetPicker.spot.kind !== "stick" ? []
                       : targetPicker.mouse ? app.mouseMoveOptions : app.stickTargets
                delegate: SoftButton {
                    required property var modelData
                    Layout.fillWidth: true
                    text: modelData.label
                    background: Rectangle {
                        radius: 6
                        color: parent.hovered ? t.cardHover : t.card
                        border.color: targetPicker.current === modelData.id ? t.accent : t.border
                        border.width: targetPicker.current === modelData.id ? 2 : 1
                    }
                    onClicked: targetPicker.pick(modelData.id)
                }
            }
            // botones: por secciones (con scroll si no caben, como en el modo mouse)
            ScrollView {
                id: pickScroll
                visible: targetPicker.spot !== null && targetPicker.spot.kind !== "stick"
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(pickInner.implicitHeight, 400)
                contentWidth: availableWidth
                clip: true
                ColumnLayout {
                    id: pickInner
                    width: pickScroll.availableWidth
                    spacing: 8
                    Repeater {
                        model: !targetPicker.spot || targetPicker.spot.kind === "stick" ? []
                               : targetPicker.mouse ? app.mouseActionSections : app.targetSections
                        delegate: ColumnLayout {
                            id: sec
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 6
                            Label { text: sec.modelData.title; color: t.sub; font.pixelSize: 12; font.weight: Font.DemiBold }
                            Flow {
                                Layout.fillWidth: true
                                spacing: 6
                                Repeater {
                                    model: sec.modelData.items
                                    delegate: Button {
                                        id: tb
                                        required property var modelData
                                        readonly property bool current: targetPicker.current === modelData.id
                                        width: modelData.face ? 40 : targetPicker.mouse ? 152 : 52
                                        height: 36
                                        ToolTip.visible: hovered
                                        ToolTip.delay: 500
                                        ToolTip.text: modelData.tip
                                        contentItem: Label {
                                            text: tb.modelData.label
                                            elide: Text.ElideRight
                                            horizontalAlignment: Text.AlignHCenter
                                            verticalAlignment: Text.AlignVCenter
                                            font.weight: Font.Bold
                                            color: tb.modelData.face ? (tb.modelData.id === "Y" ? "#1e1e1e" : "white") : t.text
                                        }
                                        background: Rectangle {
                                            radius: tb.modelData.face ? 18 : 6
                                            color: tb.modelData.face ? targetPicker.faceColors[tb.modelData.id]
                                                   : tb.current ? Qt.rgba(t.accent.r, t.accent.g, t.accent.b, 0.3)
                                                   : tb.hovered ? t.cardHover : t.chip
                                            opacity: tb.modelData.face && !tb.current && !tb.hovered ? 0.8 : 1
                                            border.color: tb.current ? t.accent : "transparent"
                                            border.width: 3
                                        }
                                        onClicked: targetPicker.pick(modelData.id)
                                    }
                                }
                            }
                        }
                    }
                }
            }
            SoftButton {
                visible: targetPicker.spot !== null && targetPicker.spot.kind !== "stick"
                Layout.fillWidth: true
                text: "Nada (desactivar)"
                onClicked: targetPicker.pick("none")
            }
        }
    }

    // Asistente «Configurar con tu mando», como LearnDialog de Linux: ilumina un botón del
    // mando de Xbox y espera a que aprietes en tu mando el que quieres para él.
    Dialog_ {
        id: learnDialog
        width: 520
        title: "Configurar con tu mando"
        closePolicy: Popup.CloseOnEscape
        property string state_: "waiting"   // waiting · steps · summary
        property int index: 0
        property bool busy: false
        property var done: ({})
        property bool undone: false
        readonly property var steps: app.learnSteps
        readonly property var step: steps[Math.min(index, steps.length - 1)]
        readonly property var faceColors: ({ A: "#2ec27e", B: "#e01b24", X: "#3584e4", Y: "#f6d32d" })

        function start() {
            index = 0; busy = false; done = ({}); undone = false
            state_ = "waiting"
            check()
            open()
        }
        function check() {
            if (state_ === "summary")
                return
            if (app.players.length === 0) {
                app.learnStop()
                state_ = "waiting"
            } else if (state_ === "waiting" && app.learnStart()) {
                state_ = "steps"
                go(index)
            }
        }
        function go(i) {
            if (i < 0)
                return
            if (i >= steps.length) {
                finish()
                return
            }
            index = i
            busy = false
            result.text = app.learnCurrent(steps[i].target)
            result.color = t.text
            app.learnTake()  // lo apretado antes de este paso no cuenta
        }
        function pressed(src) {
            const r = app.learnAssign(step.target, src)
            if (!r.ok) {
                result.text = r.text
                result.color = t.warn
                return
            }
            const d = Object.assign({}, done)  // objeto nuevo: si no, QML no avisa del cambio
            d[index] = step.label + " ← " + r.text
            done = d
            busy = true
            result.text = "Listo: " + r.text + " → " + step.label
            result.color = t.ok
            settle.restart()
        }
        function finish() {
            app.learnStop()
            state_ = "summary"
        }
        onClosed: if (!undone) app.learnFinish()

        Timer { interval: 40; repeat: true; running: learnDialog.visible && learnDialog.state_ === "steps"
            onTriggered: {
                const srcs = app.learnTake()
                for (const src of srcs)
                    if (!learnDialog.busy) learnDialog.pressed(src)
            }
        }
        Timer { interval: 1000; repeat: true; running: learnDialog.visible; onTriggered: learnDialog.check() }
        Timer { id: settle; interval: 450; onTriggered: learnDialog.go(learnDialog.index + 1) }

        ColumnLayout {
            anchors.fill: parent
            spacing: 10

            // esperando un Wiimote
            ColumnLayout {
                visible: learnDialog.state_ === "waiting"
                Layout.fillWidth: true
                spacing: 8
                Label { text: "Enciende tu Wiimote"; color: t.text; font.pixelSize: 18; font.weight: Font.DemiBold }
                Sub { Layout.fillWidth: true; text: "Pulsa 1+2. Con el Nunchuk o el Classic enchufados si los vas a usar." }
            }

            // pasos
            ColumnLayout {
                visible: learnDialog.state_ === "steps"
                Layout.fillWidth: true
                spacing: 10
                Rectangle {
                    Layout.fillWidth: true
                    height: 4; radius: 2; color: t.chip
                    Rectangle { width: parent.width * learnDialog.index / learnDialog.steps.length; height: 4; radius: 2; color: t.accent }
                }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 120
                    radius: 10
                    color: t.bg
                    border.color: t.border
                    Rectangle {
                        id: lit
                        anchors.centerIn: parent
                        readonly property string face: learnDialog.step ? learnDialog.step.face : ""
                        width: face !== "" ? 64 : Math.max(96, litLabel.implicitWidth + 36)
                        height: face !== "" ? 64 : 48
                        radius: face !== "" ? 32 : 10
                        color: face !== "" ? learnDialog.faceColors[face] : t.accent
                        SequentialAnimation on opacity {
                            running: learnDialog.state_ === "steps" && !learnDialog.busy
                            loops: Animation.Infinite
                            alwaysRunToEnd: true
                            NumberAnimation { to: 0.45; duration: 550 }
                            NumberAnimation { to: 1; duration: 550 }
                        }
                        Label {
                            id: litLabel
                            anchors.centerIn: parent
                            text: lit.face !== "" ? lit.face : (learnDialog.step ? learnDialog.step.label.split(" (")[0] : "")
                            color: lit.face === "Y" ? "#1e1e1e" : "white"
                            font.pixelSize: lit.face !== "" ? 28 : 18
                            font.weight: Font.ExtraBold
                        }
                    }
                }
                Label { text: "Paso " + (learnDialog.index + 1) + " de " + learnDialog.steps.length; color: t.sub; font.pixelSize: 12 }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    color: t.text
                    font.pixelSize: 20
                    font.weight: Font.Bold
                    text: !learnDialog.step ? "" : learnDialog.step.stick
                          ? "Mueve el stick que quieres usar como " + learnDialog.step.label.toLowerCase()
                          : "Aprieta el botón que quieres para " + learnDialog.step.label
                }
                Sub {
                    Layout.fillWidth: true
                    text: learnDialog.step && learnDialog.step.stick
                          ? "El del Nunchuk o uno de los del Classic. Si no quieres ninguno, salta este paso."
                          : "En tu Wiimote (como lo tengas, de lado o no), el Nunchuk o el Classic."
                }
                Label { id: result; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: t.text; font.weight: Font.DemiBold }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    SoftButton { Layout.fillWidth: true; text: "Anterior"; enabled: learnDialog.index > 0; onClicked: learnDialog.go(learnDialog.index - 1) }
                    SoftButton { Layout.fillWidth: true; text: "Saltar"; onClicked: learnDialog.go(learnDialog.index + 1) }
                }
            }

            // resumen
            ColumnLayout {
                visible: learnDialog.state_ === "summary"
                Layout.fillWidth: true
                spacing: 8
                Label { text: "¡Listo!"; color: t.text; font.pixelSize: 20; font.weight: Font.Bold }
                Repeater {
                    model: Object.keys(learnDialog.done).sort((a, b) => a - b).map(k => learnDialog.done[k])
                    delegate: Label { required property string modelData; text: modelData; color: t.text }
                }
                Sub { visible: Object.keys(learnDialog.done).length === 0; text: "No cambiaste nada." }
            }

            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 10
                SoftButton {
                    visible: learnDialog.state_ === "summary" && Object.keys(learnDialog.done).length > 0
                    text: "Deshacer todo"
                    onClicked: { learnDialog.undone = true; app.learnUndo(); learnDialog.close() }
                }
                SoftButton {
                    visible: learnDialog.state_ !== "summary"
                    text: "Cerrar"
                    onClicked: learnDialog.state_ === "steps" ? learnDialog.finish() : learnDialog.close()
                }
                AccentButton {
                    visible: learnDialog.state_ === "summary"
                    text: "Terminar"
                    onClicked: learnDialog.close()
                }
            }
        }
    }

    // Nombre y perfil de un Wiimote (como su página en Linux)
    Dialog_ {
        id: deviceDialog
        property var player: null
        function edit(p) {
            player = p
            devName.text = p.name.startsWith("Jugador ") ? "" : p.name
            devProfile.currentIndex = p.customProfile ? app.profiles.indexOf(p.profile) + 1 : 0
            open()
        }
        title: "Wiimote del jugador " + (player ? player.number : "")
        ColumnLayout {
            anchors.fill: parent
            spacing: 12
            Label { text: "Nombre"; color: t.text }
            TextField {
                id: devName
                Layout.fillWidth: true
                placeholderText: deviceDialog.player ? "Jugador " + deviceDialog.player.number : ""
                color: t.text
                onAccepted: devOk.clicked()
            }
            Label { text: "Perfil"; color: t.text }
            Combo {
                id: devProfile
                Layout.fillWidth: true
                model: ["Perfil por defecto (" + app.activeProfile + ")"].concat(app.profiles)
            }
            Sub {
                Layout.fillWidth: true
                text: "Se recuerda para este Wiimote aunque lo apagues. Su MAC: " + (deviceDialog.player ? deviceDialog.player.id : "")
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 10
                SoftButton { text: "Cancelar"; onClicked: deviceDialog.close() }
                AccentButton {
                    id: devOk
                    text: "Guardar"
                    onClicked: {
                        app.setDevice(deviceDialog.player.id, devName.text,
                                      devProfile.currentIndex > 0 ? app.profiles[devProfile.currentIndex - 1] : "")
                        deviceDialog.close()
                    }
                }
            }
        }
    }

    // Añadir una combinación del modo mouse (como add_combo en Linux)
    Dialog_ {
        id: comboDialog
        property var chosen: []
        function ask() {
            chosen = []
            comboAction.currentIndex = 0
            comboError.text = ""
            open()
        }
        title: "Añadir combinación"
        ColumnLayout {
            anchors.fill: parent
            spacing: 12
            Sub { Layout.fillWidth: true; text: "Elige de 2 a 4 botones y qué hacen juntos." }
            Flow {
                Layout.fillWidth: true
                spacing: 6
                Repeater {
                    model: app.comboSources
                    delegate: Button {
                        id: cs
                        required property var modelData
                        readonly property bool on: comboDialog.chosen.indexOf(modelData.id) >= 0
                        implicitWidth: 64
                        implicitHeight: 36
                        contentItem: Label { text: cs.modelData.label; color: cs.on ? "white" : t.text; horizontalAlignment: Text.AlignHCenter; font.weight: Font.Bold }
                        background: Rectangle { radius: 6; color: cs.on ? t.accent : cs.hovered ? t.cardHover : t.chip }
                        onClicked: {
                            const c = comboDialog.chosen.slice()
                            const i = c.indexOf(modelData.id)
                            if (i >= 0) c.splice(i, 1); else c.push(modelData.id)
                            comboDialog.chosen = c
                        }
                    }
                }
            }
            Combo {
                id: comboAction
                Layout.fillWidth: true
                model: app.comboActions
                textRole: "label"
                valueRole: "id"
            }
            Label { id: comboError; color: t.danger; visible: text !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 10
                SoftButton { text: "Cancelar"; onClicked: comboDialog.close() }
                AccentButton {
                    text: "Añadir"
                    onClicked: {
                        comboError.text = app.addCombo(comboDialog.chosen, comboAction.currentValue)
                        if (comboError.text === "") comboDialog.close()
                    }
                }
            }
        }
    }

    Dialog_ {
        id: deleteDialog
        title: "¿Borrar el perfil?"
        ColumnLayout {
            anchors.fill: parent
            spacing: 16
            Sub { Layout.fillWidth: true; text: "Se borra «" + app.editProfile + "». Los Wiimotes que lo usaban pasarán al perfil por defecto." }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 10
                SoftButton { text: "Cancelar"; onClicked: deleteDialog.close() }
                AccentButton { text: "Borrar"; onClicked: { app.deleteProfile(app.editProfile); deleteDialog.close() } }
            }
        }
    }

    // Aviso breve abajo (toast)
    Rectangle {
        id: toast
        property alias text: toastText.text
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 24
        width: toastText.implicitWidth + 32
        height: 40
        radius: 20
        color: t.dark ? "#f0f0f0" : "#2b2b2b"
        opacity: 0
        Label { id: toastText; anchors.centerIn: parent; color: t.dark ? "#1b1b1b" : "#ffffff" }
        Behavior on opacity { NumberAnimation { duration: 180 } }
        Timer { id: toastTimer; interval: 2600; onTriggered: toast.opacity = 0 }
    }

    Connections {
        target: app
        function onToast(text) {
            toast.text = text
            toast.opacity = 1
            toastTimer.restart()
        }
    }
}
