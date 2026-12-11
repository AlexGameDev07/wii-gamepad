#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Ventana del teclado en pantalla en Windows: la misma que dibuja wii_keyboard.py en Linux,
hecha con Qt porque en Windows tiene que mostrarse sin quitarle el foco al campo de texto.

El puente (wii_windows.TecladoWindows) lleva el estado y escribe con SendInput; este proceso
solo dibuja. Lee el estado por stdin, una línea JSON por cambio, y sale al cerrarse stdin.

    python wii_windows_teclado.py --demo   # pruebas: muestra el teclado con un estado fijo
"""
import json
import sys
import threading

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QPainter,
                           QPalette, QPen)
from PySide6.QtWidgets import QApplication, QWidget

import wii_keyboard as kb

UNIDAD, HUECO, MARGEN, RADIO = 52, 6, 14, 10
FUENTES = ("Segoe UI Variable Text", "Segoe UI", "Adwaita Sans", "Cantarell", "Sans Serif")


def color(hexa):
    return QColor(hexa)


def mezclar(c, k):
    """Como wii_keyboard.shade: más claro (k > 0) o más oscuro (k < 0)."""
    return QColor(kb.shade(c.name(), k))


class Lector(QObject):
    """Lee stdin en otro hilo y avisa de cada estado nuevo."""
    estado = Signal(dict)
    fin = Signal()

    def correr(self):
        for linea in sys.stdin:
            try:
                self.estado.emit(json.loads(linea))
            except ValueError:
                pass
        self.fin.emit()


class Teclado(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Teclado de Wii Gamepad")
        acento = QGuiApplication.palette().color(QPalette.ColorRole.Accent)
        self.acento = acento if acento.isValid() and acento.saturation() > 30 else color(kb.ACCENTS["blue"])
        familias = set(QFontDatabase.families())
        self.familia = next((f for f in FUENTES if f in familias), QFont().family())
        self.estado = None

    def fuente(self, puntos, negrita=False):
        f = QFont(self.familia)
        f.setPointSizeF(puntos)
        f.setBold(negrita)
        return f

    def ancho_texto(self, texto, puntos, negrita=False):
        return QFontMetricsF(self.fuente(puntos, negrita)).horizontalAdvance(texto)

    # --- tamaño ---------------------------------------------------------------------------
    def ancho(self, estado):
        filas = kb.page_rows(estado["page"])
        return int(max(sum(w for *_, w in fila) for fila in filas) * (UNIDAD + HUECO) - HUECO + 2 * MARGEN)

    def alto(self, estado):
        if estado.get("help") is not None:
            return int(self.dibujar_atajos(None, estado["help"], self.ancho(estado)) + 8)
        filas = len(kb.page_rows(estado["page"]))
        return int(MARGEN + 30 + filas * (UNIDAD + HUECO) + 30)

    def mostrar(self, estado):
        self.estado = estado
        if not estado.get("show"):
            self.hide()
            return
        ancho, alto = self.ancho(estado), self.alto(estado)
        pantalla = QGuiApplication.primaryScreen().availableGeometry()
        self.setGeometry(pantalla.x() + (pantalla.width() - ancho) // 2,
                         pantalla.y() + pantalla.height() - alto - 24, ancho, alto)
        if not self.isVisible():
            self.show()
        self.update()

    # --- dibujo ---------------------------------------------------------------------------
    def paintEvent(self, _evento):
        if not self.estado:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        estado, ancho = self.estado, self.width()
        p.setPen(QPen(color(kb.BORDER), 1))
        p.setBrush(color(kb.BG))
        p.drawRoundedRect(QRectF(0.5, 0.5, ancho - 1, self.height() - 1), 12, 12)
        ayuda = estado.get("help")
        self.texto(p, MARGEN + 2, MARGEN + 10, "Atajos del Wiimote" if ayuda is not None else "Teclado",
                   11, True, kb.FG)
        derecha = ("cualquier botón: volver al teclado" if ayuda is not None else
                   "mayúsculas" if estado["shift"] else "")
        self.texto(p, ancho - MARGEN - 2, MARGEN + 10, derecha, 9, False, kb.MUTED, ancla="e")
        if ayuda is not None:
            self.dibujar_atajos(p, ayuda, ancho)
        else:
            y = self.dibujar_teclas(p, estado)
            self.linea_ayuda(p, kb.HINT_CLASSIC if estado.get("classic") else kb.HINT, y + 12, ancho)
        p.end()

    def texto(self, p, x, y, texto, puntos, negrita, tinta, ancla="w", ancho_max=None):
        """Texto centrado en vertical en y; ancla w = empieza en x, e = termina, c = centrado."""
        p.setFont(self.fuente(puntos, negrita))
        p.setPen(tinta if isinstance(tinta, QColor) else color(tinta))
        w = ancho_max or self.ancho_texto(texto, puntos, negrita) + 2
        x0 = {"w": x, "e": x - w, "c": x - w / 2}[ancla]
        alineado = {"w": Qt.AlignmentFlag.AlignLeft, "e": Qt.AlignmentFlag.AlignRight,
                    "c": Qt.AlignmentFlag.AlignHCenter}[ancla]
        flags = alineado | Qt.AlignmentFlag.AlignVCenter | (Qt.TextFlag.TextWordWrap if ancho_max else 0)
        p.drawText(QRectF(x0, y - 40, w, 80), flags, texto)

    def tecla(self, p, rect, relleno, borde=None):
        p.setPen(QPen(borde, 2) if borde else Qt.PenStyle.NoPen)
        p.setBrush(relleno)
        p.drawRoundedRect(rect, RADIO, RADIO)

    def dibujar_teclas(self, p, estado):
        filas = kb.page_rows(estado["page"])
        y = MARGEN + 30
        for r, fila in enumerate(filas):
            x = MARGEN
            for c, (etiqueta, accion, w) in enumerate(fila):
                kw = w * (UNIDAD + HUECO) - HUECO
                elegida = (r, c) == (estado["row"], estado["col"])
                activa = accion == "shift" and estado["shift"]
                especial = len(accion) != 1
                relleno = (self.acento if elegida else mezclar(self.acento, -0.45) if activa
                           else color(kb.CARD if especial else kb.KEY_BG))
                sube = 1 if elegida else 0
                if not elegida:  # canto de la tecla: le da relieve
                    self.tecla(p, QRectF(x, y + 2, kw, UNIDAD), color(kb.KEY_EDGE))
                self.tecla(p, QRectF(x, y - sube, kw, UNIDAD), relleno,
                           mezclar(self.acento, 0.25) if elegida or activa else None)
                if len(accion) == 1 and estado["shift"]:
                    etiqueta = etiqueta.upper()
                largo = len(etiqueta) > 1
                self.texto(p, x + kw / 2, y + UNIDAD / 2 - sube, etiqueta, 10 if largo else 15, largo, kb.FG,
                           ancla="c")
                x += kw + HUECO
            y += UNIDAD + HUECO
        return y

    def ancho_tecla(self, texto, puntos=9):
        return max(self.ancho_texto(texto, puntos, True) + 12, 22)

    def teclita(self, p, x, y, texto, puntos=9):
        """Un botón del Wiimote dibujado como tecla pequeña; devuelve dónde termina."""
        w, h = self.ancho_tecla(texto, puntos), puntos * 2 + 6
        if p:
            self.tecla_chica(p, QRectF(x, y - h / 2, w, h))
            self.texto(p, x + w / 2, y, texto, puntos, True, kb.FG, ancla="c")
        return x + w

    def tecla_chica(self, p, rect):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color(kb.KEY_BG))
        p.drawRoundedRect(rect, 6, 6)

    def linea_ayuda(self, p, items, y, ancho):
        total = sum(self.ancho_tecla(b) + 5 + self.ancho_texto(q, 9) for b, q in items) + 14 * (len(items) - 1)
        x = (ancho - total) / 2
        for boton, que in items:
            x = self.teclita(p, x, y, boton) + 5
            self.texto(p, x, y, que, 9, False, kb.MUTED)
            x += self.ancho_texto(que, 9) + 14

    def dibujar_atajos(self, p, secciones, ancho):
        """Los atajos en columnas; con p None solo mide. Devuelve dónde terminan."""
        y0 = MARGEN + 30
        columnas = [s for s in secciones if s[1]]
        if not columnas:
            if p:
                self.texto(p, ancho / 2, y0 + 40, "No hay atajos configurados", 11, False, kb.MUTED, ancla="c")
            return y0 + 80
        pesos = [1.6 if max(len(b) for b, _ in filas) > 1 else 1.0 for _, filas in columnas]
        libre = ancho - 2 * MARGEN - (len(columnas) - 1) * 14
        fondo, x = y0, MARGEN
        for (titulo, filas), peso in zip(columnas, pesos):
            ancho_col = libre * peso / sum(pesos)
            alto_col = 44 + sum(self.alto_fila(b, q, x, ancho_col) for b, q in filas) + 4
            if p:
                self.tarjeta(p, QRectF(x, y0, ancho_col, alto_col))
                self.texto(p, x + 14, y0 + 18, titulo, 10, True, self.acento)
                y = y0 + 44
                for botones, que in filas:
                    alto = self.alto_fila(botones, que, x, ancho_col)
                    medio = y + alto / 2 - 13
                    bx = x + 14
                    for j, b in enumerate(botones):
                        if j:
                            self.texto(p, bx + 4, medio, "+", 9, True, kb.MUTED)
                            bx += 8 + self.ancho_texto("+", 9, True)
                        bx = self.teclita(p, bx, medio, b, 8)
                    self.texto(p, bx + 8, medio, que, 9, False, kb.FG,
                               ancho_max=max(40, x + ancho_col - bx - 20))
                    y += alto
            fondo = max(fondo, y0 + alto_col)
            x += ancho_col + 14
        return fondo + HUECO

    def alto_fila(self, botones, que, x, ancho_col):
        bx = x + 14 + sum(self.ancho_tecla(b, 8) for b in botones) + (len(botones) - 1) * (
            8 + self.ancho_texto("+", 9, True))
        disponible = max(40, x + ancho_col - bx - 20)
        alto = QFontMetricsF(self.fuente(9)).boundingRect(QRectF(0, 0, disponible, 1000),
                                                            Qt.TextFlag.TextWordWrap, que).height()
        return 26 + max(0, alto - 18)

    def tarjeta(self, p, rect):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color(kb.CARD))
        p.drawRoundedRect(rect, RADIO, RADIO)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    ventana = Teclado()
    if "--demo" in argv:  # pruebas: un estado fijo; con --atajos, la pantalla de atajos
        ayuda = [("Teclado", [([b], q) for b, q in kb.HINT]),
                 ("Modo mouse", [(["A"], "Clic izquierdo"), (["B"], "Clic derecho")]),
                 ("Combinaciones", [(["C", "Z"], "Salir del modo mouse"), (["B", "↓"], "Recentrar")])]
        ventana.mostrar({"show": True, "page": 0, "row": 2, "col": 3, "shift": False, "classic": False,
                         "help": ayuda if "--atajos" in argv else None})
        if i := next((i for i, a in enumerate(argv) if a == "--captura"), None):
            from PySide6.QtCore import QTimer

            def capturar():
                ventana.grab().save(argv[i + 1])
                app.quit()
            QTimer.singleShot(500, capturar)
        return app.exec()
    lector = Lector()
    lector.estado.connect(ventana.mostrar)
    lector.fin.connect(app.quit)
    threading.Thread(target=lector.correr, daemon=True).start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
