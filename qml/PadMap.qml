// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 AlexDev07
// El mando dibujado del editor de perfiles, como ControllerMap en wii_mapper.py (Linux): cada
// botón tiene a un lado una etiqueta con lo que hace, unida por una línea. Al tocar la
// etiqueta o el botón del dibujo se emite picked(spot, etiqueta). Los datos vienen de
// app.padMap (wii_layouts.py), así que los botones están donde mismo que en Linux.
import QtQuick
import QtQuick.Controls.Basic

Item {
    id: map

    property var model: ({ key: "wiimote", w: 300, h: 440, spots: [] })
    property color fg: "white"
    property color accent: "#3584e4"
    property color chipBg: "#3a3a3a"
    property color chipHover: "#444444"
    property color textColor: "white"
    property string fontFamily: "Sans"
    property string hover: ""       // botón bajo el puntero o con su menú abierto
    property real maxScale: 1.25

    readonly property real gap: 30
    readonly property real minScale: 0.62
    readonly property real chipSpacing: 6
    readonly property var faceColors: ({ A: "#2ec27e", B: "#e01b24", X: "#3584e4", Y: "#f6d32d" })
    property var geo: ({ scale: 1, ox: 0, oy: 0, rects: ({}), height: 200 })

    signal picked(var spot, Item chip)

    implicitHeight: geo.height

    onWidthChanged: relayout()
    onModelChanged: Qt.callLater(relayout)
    onHoverChanged: canvas.requestPaint()

    // --- colocación: la misma cuenta que ControllerMap.geometry ---------------------------
    function relayout() {
        const spots = model.spots || []
        if (width <= 0 || chipRep.count !== spots.length)
            return
        const sizes = {}
        for (let i = 0; i < spots.length; i++) {
            const it = chipRep.itemAt(i)
            if (it && spots[i].chip !== false)  // en el modo mouse, x, y y el stick derecho no llevan
                sizes[spots[i].src] = [it.implicitWidth, it.implicitHeight]
        }
        const sideW = { l: 0, r: 0 }
        for (const sp of spots)
            if (sizes[sp.src])
                sideW[sp.side] = Math.max(sideW[sp.side], sizes[sp.src][0])
        const avail = width - sideW.l - sideW.r - 2 * gap
        const scale = Math.max(minScale, Math.min(maxScale, avail / model.w))
        const artW = model.w * scale, artH = model.h * scale
        const total = sideW.l + gap + artW + gap + sideW.r
        const left = Math.max(0, (width - total) / 2)
        const ox = left + sideW.l + gap
        const pad = 6
        const columns = { l: [], r: [] }
        for (const sp of spots)
            if (sizes[sp.src])
                columns[sp.side].push(sp)
        columns.l.sort((a, b) => a.y - b.y || a.x - b.x)
        columns.r.sort((a, b) => a.y - b.y || b.x - a.x)
        let contentH = artH
        for (const s of ["l", "r"]) {
            const col = columns[s]
            if (col.length)
                contentH = Math.max(contentH, col.reduce((acc, sp) => acc + sizes[sp.src][1] + chipSpacing, 0) - chipSpacing)
        }
        const oy = pad + (contentH - artH) / 2
        const rects = {}
        for (const s of ["l", "r"]) {
            // Cada etiqueta a la altura de su botón; si se pisan, se empujan hacia abajo y,
            // si se salen por abajo, hacia arriba.
            const col = columns[s], ys = []
            let prev = pad
            for (const sp of col) {
                const h = sizes[sp.src][1]
                const y = Math.max(oy + sp.y * scale - h / 2, prev)
                ys.push(y)
                prev = y + h + chipSpacing
            }
            let limit = pad + contentH
            for (let i = col.length - 1; i >= 0; i--) {
                const h = sizes[col[i].src][1]
                ys[i] = Math.min(ys[i], limit - h)
                limit = ys[i] - chipSpacing
            }
            for (let i = 0; i < col.length; i++) {
                const sp = col[i], w = sizes[sp.src][0], h = sizes[sp.src][1]
                const x = s === "l" ? left + sideW.l - w : ox + artW + gap
                rects[sp.src] = [x, ys[i], w, h]
            }
        }
        geo = { scale: scale, ox: ox, oy: oy, rects: rects, height: Math.ceil(contentH + 2 * pad) }
        canvas.requestPaint()
    }

    function spotAt(px, py) {
        const bx = (px - geo.ox) / geo.scale, by = (py - geo.oy) / geo.scale
        let best = null, bestD = 0
        for (let i = 0; i < model.spots.length; i++) {
            const sp = model.spots[i]
            if (sp.chip === false)
                continue
            const reach = (sp.circle ? sp.r : Math.max(sp.w, sp.h) / 2) + 8
            const d = Math.hypot(bx - sp.x, by - sp.y)
            if (d <= reach && (best === null || d < bestD)) {
                best = i
                bestD = d
            }
        }
        return best
    }

    // --- dibujo ---------------------------------------------------------------------------
    Canvas {
        id: canvas
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative

        function rgba(c, a) { return Qt.rgba(c.r, c.g, c.b, c.a * a) }

        function rounded(ctx, x, y, w, h, r) {
            r = Math.min(r, w / 2, h / 2)
            ctx.moveTo(x + r, y)
            ctx.arcTo(x + w, y, x + w, y + h, r)
            ctx.arcTo(x + w, y + h, x, y + h, r)
            ctx.arcTo(x, y + h, x, y, r)
            ctx.arcTo(x, y, x + w, y, r)
            ctx.closePath()
        }

        function body(ctx) {
            ctx.fillStyle = rgba(map.fg, 0.07)
            ctx.fill()
            ctx.strokeStyle = rgba(map.fg, 0.38)
            ctx.lineWidth = 1.6
            ctx.stroke()
        }

        function part(ctx, alpha) {
            ctx.fillStyle = rgba(map.fg, alpha === undefined ? 0.16 : alpha)
            ctx.fill()
            ctx.strokeStyle = rgba(map.fg, 0.3)
            ctx.lineWidth = 1
            ctx.stroke()
        }

        function spotPath(ctx, sp, grow) {
            ctx.beginPath()
            if (sp.circle)
                ctx.arc(sp.x, sp.y, sp.r + grow, 0, 2 * Math.PI)
            else
                rounded(ctx, sp.x - sp.w / 2 - grow, sp.y - sp.h / 2 - grow, sp.w + 2 * grow, sp.h + 2 * grow, sp.rad + grow)
        }

        function label(ctx, text, x, y, size, color, alpha) {
            ctx.font = "bold " + Math.round(size * 1.33) + "px '" + map.fontFamily + "'"
            ctx.textAlign = "center"
            ctx.textBaseline = "middle"
            ctx.fillStyle = rgba(color, alpha)
            ctx.fillText(text, x, y)
        }

        function spotText(sp) { return sp.label.length <= 4 ? sp.label : sp.label[sp.label.length - 1] }

        function drawSpots(ctx, spots, skip) {
            for (const sp of spots) {
                if (skip && skip.indexOf(sp.src) >= 0)
                    continue
                if (sp.kind === "stick") {
                    ctx.beginPath(); ctx.arc(sp.x, sp.y, sp.r, 0, 2 * Math.PI); part(ctx, 0.12)
                    ctx.beginPath(); ctx.arc(sp.x, sp.y, sp.r * 0.6, 0, 2 * Math.PI); part(ctx, 0.28)
                    continue
                }
                spotPath(ctx, sp, 0)
                if (sp.back) {
                    ctx.setLineDash([3, 3])
                    ctx.fillStyle = rgba(map.fg, 0.05)
                    ctx.fill()
                    ctx.strokeStyle = rgba(map.fg, 0.45)
                    ctx.lineWidth = 1.2
                    ctx.stroke()
                    ctx.setLineDash([])
                } else {
                    part(ctx)
                }
                const size = (sp.circle && sp.r < 12) || sp.label.length > 2 ? 8 : 10
                label(ctx, spotText(sp), sp.x, sp.y, size, map.fg, 0.85)
            }
        }

        function drawNunchuk(ctx) {
            ctx.beginPath()  // cable al Wiimote
            ctx.strokeStyle = rgba(map.fg, 0.3)
            ctx.lineWidth = 2
            ctx.moveTo(85, 318)
            ctx.bezierCurveTo(85, 410, 232, 400, 232, 430)
            ctx.stroke()
            ctx.beginPath()
            ctx.moveTo(23, 140)
            ctx.arc(85, 140, 62, Math.PI, 2 * Math.PI)
            ctx.bezierCurveTo(147, 195, 122, 240, 120, 300)
            ctx.bezierCurveTo(119, 324, 51, 324, 50, 300)
            ctx.bezierCurveTo(48, 240, 23, 195, 23, 140)
            ctx.closePath()
            body(ctx)
        }

        function drawWiimote(ctx) {
            ctx.beginPath(); rounded(ctx, 190, 8, 84, 420, 26); body(ctx)
            ctx.beginPath(); ctx.arc(232, 34, 7, 0, 2 * Math.PI); part(ctx, 0.1)  // encendido
            ctx.beginPath(); rounded(ctx, 222, 82, 20, 20, 3); part(ctx, 0.16)    // centro de la cruceta
            ctx.fillStyle = rgba(map.fg, 0.35)
            for (let row = 0; row < 3; row++)  // bocina
                for (let col = 0; col < 5; col++) {
                    ctx.beginPath(); ctx.arc(212 + col * 10, 302 + row * 8, 1.4, 0, 2 * Math.PI); ctx.fill()
                }
            ctx.fillStyle = rgba(map.fg, 0.25)
            for (let i = 0; i < 4; i++) {  // LEDs
                ctx.beginPath(); rounded(ctx, 207 + i * 14, 412, 8, 5, 2); ctx.fill()
            }
        }

        function drawClassic(ctx, spots) {
            const shoulders = ["cZL", "cZR", "cL", "cR"]
            drawSpots(ctx, spots.filter(sp => shoulders.indexOf(sp.src) >= 0))
            ctx.beginPath()
            ctx.moveTo(110, 38)
            ctx.lineTo(330, 38)
            ctx.bezierCurveTo(395, 38, 425, 62, 425, 112)
            ctx.bezierCurveTo(425, 172, 420, 238, 382, 250)
            ctx.bezierCurveTo(348, 260, 322, 232, 302, 192)
            ctx.lineTo(138, 192)
            ctx.bezierCurveTo(118, 232, 92, 260, 58, 250)
            ctx.bezierCurveTo(20, 238, 15, 172, 15, 112)
            ctx.bezierCurveTo(15, 62, 45, 38, 110, 38)
            ctx.closePath()
            body(ctx)
            ctx.beginPath(); rounded(ctx, 79, 83, 18, 18, 3); part(ctx, 0.16)
            ctx.fillStyle = rgba(map.fg, 0.25)
            for (let i = 0; i < 4; i++) {
                ctx.beginPath(); rounded(ctx, 199 + i * 12, 52, 6, 4, 2); ctx.fill()
            }
            drawSpots(ctx, spots, shoulders)
        }

        // Punto del borde del botón en dirección a (tx, ty), como edge_point en wii_mapper.py
        function edgePoint(sp, tx, ty) {
            const dx = tx - sp.x, dy = ty - sp.y
            const d = Math.hypot(dx, dy) || 1
            let k
            if (sp.circle)
                k = sp.r / d
            else
                k = Math.min(dx ? (sp.w / 2) / Math.abs(dx) : Infinity, dy ? (sp.h / 2) / Math.abs(dy) : Infinity)
            k = Math.min(k, 1)
            return [sp.x + dx * k, sp.y + dy * k]
        }

        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            const g = map.geo, spots = map.model.spots || []
            if (!spots.length)
                return
            ctx.save()
            ctx.translate(g.ox, g.oy)
            ctx.scale(g.scale, g.scale)
            if (map.model.key.endsWith("classic")) {
                drawClassic(ctx, spots)
            } else if (map.model.key === "mouse-wiimote") {
                // El Wiimote sin Nunchuk: el mismo dibujo corrido (sus botones ya vienen corridos)
                ctx.save()
                ctx.translate(-180, 0)
                drawWiimote(ctx)
                ctx.restore()
                drawSpots(ctx, spots)
            } else {
                drawNunchuk(ctx)
                drawWiimote(ctx)
                drawSpots(ctx, spots)
            }
            ctx.restore()
            // Líneas de las etiquetas: del borde de la etiqueta a su botón
            for (const sp of spots) {
                const r = g.rects[sp.src]
                if (!r)
                    continue
                const on = sp.src === map.hover
                const ex = sp.side === "l" ? r[0] + r[2] : r[0]
                const ey = r[1] + r[3] / 2
                const elbow = ex + (sp.side === "l" ? 10 : -10)
                const p = edgePoint(sp, (elbow - g.ox) / g.scale, (ey - g.oy) / g.scale)
                const px = g.ox + p[0] * g.scale, py = g.oy + p[1] * g.scale
                const c = on ? rgba(map.accent, 0.9) : rgba(map.fg, 0.28)
                ctx.beginPath()
                ctx.strokeStyle = c
                ctx.lineWidth = on ? 1.6 : 1
                ctx.moveTo(ex, ey)
                ctx.lineTo(elbow, ey)
                ctx.lineTo(px, py)
                ctx.stroke()
                ctx.beginPath()
                ctx.fillStyle = c
                ctx.arc(px, py, 2.4, 0, 2 * Math.PI)
                ctx.fill()
            }
            // El botón iluminado
            for (const sp of spots) {
                if (sp.src !== map.hover)
                    continue
                ctx.save()
                ctx.translate(g.ox, g.oy)
                ctx.scale(g.scale, g.scale)
                spotPath(ctx, sp, 7)
                ctx.fillStyle = rgba(map.accent, 0.22)
                ctx.fill()
                spotPath(ctx, sp, 0)
                ctx.fillStyle = rgba(map.accent, 0.9)
                ctx.fill()
                ctx.strokeStyle = map.accent
                ctx.lineWidth = 2 / g.scale
                ctx.stroke()
                if (sp.kind !== "stick")
                    label(ctx, spotText(sp), sp.x, sp.y, 10, Qt.color("white"), 1)
                ctx.restore()
            }
        }
    }

    // Tocar un botón del dibujo abre su etiqueta
    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: map.spotAt(mouseX, mouseY) !== null ? Qt.PointingHandCursor : Qt.ArrowCursor
        onPositionChanged: {
            const i = map.spotAt(mouseX, mouseY)
            map.hover = i === null ? "" : map.model.spots[i].src
        }
        onExited: map.hover = ""
        onClicked: {
            const i = map.spotAt(mouseX, mouseY)
            if (i !== null)
                map.picked(map.model.spots[i], chipRep.itemAt(i))
        }
    }

    // --- etiquetas ------------------------------------------------------------------------
    Repeater {
        id: chipRep
        model: map.model.spots
        onItemAdded: Qt.callLater(map.relayout)

        delegate: Rectangle {
            id: chip
            required property var modelData
            required property int index
            readonly property var rect: map.geo.rects[modelData.src]
            readonly property bool lit: map.hover === modelData.src
            x: rect ? Math.round(rect[0]) : 0
            y: rect ? Math.round(rect[1]) : 0
            visible: rect !== undefined
            implicitWidth: row.implicitWidth + 18
            implicitHeight: Math.max(26, row.implicitHeight + 6)
            radius: 9
            color: lit ? Qt.rgba(map.accent.r, map.accent.g, map.accent.b, 0.25) : chipHit.containsMouse ? map.chipHover : map.chipBg
            border.color: lit ? map.accent : "transparent"
            border.width: 1

            ToolTip.visible: chipHit.containsMouse
            ToolTip.delay: 600
            ToolTip.text: modelData.tip

            Row {
                id: row
                anchors.centerIn: parent
                spacing: 6
                Label {
                    anchors.verticalCenter: parent.verticalCenter
                    text: chip.modelData.title
                    color: map.textColor
                    opacity: 0.62
                    font.pixelSize: 11
                }
                Rectangle {
                    visible: chip.modelData.face !== ""
                    anchors.verticalCenter: parent.verticalCenter
                    width: 22; height: 22; radius: 11
                    color: map.faceColors[chip.modelData.face] || "transparent"
                    Label {
                        anchors.centerIn: parent
                        text: chip.modelData.face
                        color: chip.modelData.face === "Y" ? "#1e1e1e" : "white"
                        font.pixelSize: 13
                        font.weight: Font.ExtraBold
                    }
                }
                Label {
                    visible: chip.modelData.face === ""
                    anchors.verticalCenter: parent.verticalCenter
                    text: chip.modelData.text
                    color: map.textColor
                    opacity: chip.modelData.value === "none" ? 0.5 : 1
                    font.pixelSize: 13
                    font.weight: chip.modelData.value === "none" ? Font.Normal : Font.Bold
                }
            }

            MouseArea {
                id: chipHit
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onEntered: map.hover = chip.modelData.src
                onExited: if (map.hover === chip.modelData.src) map.hover = ""
                onClicked: map.picked(chip.modelData, chip)
            }
        }
    }
}
