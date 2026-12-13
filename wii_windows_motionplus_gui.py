#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Prueba del Motion Plus en Windows (WiiGamepad.exe --motionplus): lo activa por HID, muestra
cada paso, las lecturas en vivo y un punto que sigue al Wiimote, y guarda todo en
%LOCALAPPDATA%\\Wii Gamepad\\motionplus.txt para revisarlo.

Hay que cerrar antes Wii Gamepad (bandeja del sistema → Salir): los dos no pueden hablar con el
Wiimote a la vez. Con --demo se prueba sin Windows, con lecturas inventadas."""

import math
import os
import queue
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QLockFile, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

import wii_pointer as wptr
import wii_windows_motionplus as mp

DURACION_REGISTRO = 300  # s de lecturas que se guardan (luego solo los pasos y el resumen)
GRADOS_A_PX = 12         # el punto: píxeles por grado de giro


def carpeta():
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Wii Gamepad"
    base.mkdir(parents=True, exist_ok=True)
    return base


class Lector(threading.Thread):
    """Busca el Wiimote, lo activa con mp.Sonda y lee. Todo lo del HID pasa en este hilo;
    a la ventana le llegan ("paso", texto, ok) y ("dato", t, ejes, lentos, ext, acel) por la cola."""

    def __init__(self, cola, abrir_todos):
        super().__init__(daemon=True)
        self.cola, self.abrir_todos = cola, abrir_todos
        self.seguir = True
        self.sonda = None

    def paso(self, texto, ok):
        self.cola.put(("paso", texto, ok))

    def buscar(self):
        avisado = False
        while self.seguir:
            for ruta, mando in self.abrir_todos():
                if mando.escribir(bytes((0x11, 0x10))):  # LED 1: responde, está encendido
                    return ruta, mando
                mando.cerrar()
            if not avisado:
                self.paso("Presiona 1+2 en el Wiimote (y espera a que deje de parpadear)…", None)
                avisado = True
            time.sleep(1)
        return None, None

    def run(self):
        ruta, mando = self.buscar()
        if not mando:
            return
        self.paso(f"Wiimote encontrado: {ruta}", True)
        self.sonda = mp.Sonda(mando.escribir, self.paso, lambda *d: self.cola.put(("dato", *d)))
        self.sonda.iniciar()
        try:
            while self.seguir:
                self.sonda.reporte(mando.leer(5))
                self.sonda.tic()
        except OSError as err:
            self.paso(f"Se desconectó el Wiimote ({err})", False)
            return
        self.sonda.apagar()
        mando.cerrar()


class Ventana(QWidget):
    def __init__(self, lector, registro):
        super().__init__()
        self.setWindowTitle("Wii Gamepad · prueba del Motion Plus")
        self.resize(1000, 680)
        self.lector, self.registro = lector, registro
        self.inicio = time.monotonic()
        self.pasos = []
        self.motor = wptr.Engine((0, 2))
        self.ultimo = None  # (ejes, lentos, acel)
        self.lecturas = []  # tiempos de las últimas lecturas, para las lecturas por segundo
        self.rapidas = [0, 0, 0]
        self.cambios = []  # (eje, valor antes, valor después, lento->rápido) al cambiar de modo
        self.anterior = None
        self.centro = (0.0, 0.0)
        self.rastro = []
        self.timer = QTimer(self, interval=15)
        self.timer.timeout.connect(self.tic)
        self.timer.start()

    def escribir(self, linea):
        if self.registro:
            self.registro.write(linea + "\n")

    def tic(self):
        while True:
            try:
                msg = self.lector.cola.get_nowait()
            except queue.Empty:
                break
            if msg[0] == "paso":
                self.pasos.append((msg[1], msg[2]))
                self.escribir(f"# {time.monotonic() - self.inicio:8.3f} PASO {msg[1]}")
            else:
                self.dato(*msg[1:])
        self.update()

    def dato(self, t, ejes, lentos, ext, acel):
        self.ultimo = (ejes, lentos, acel)
        self.lecturas = [x for x in self.lecturas if t - x < 1] + [t]
        for i in range(3):
            self.rapidas[i] += not lentos[i]
        if self.anterior:  # para comprobar la escala del modo rápido
            for i in range(3):
                if self.anterior[1][i] != lentos[i] and len(self.cambios) < 200:
                    self.cambios.append((i, self.anterior[0][i], ejes[i], self.anterior[1][i]))
        self.anterior = (ejes, lentos)
        self.motor.sample(t, ejes)
        if t - self.inicio < DURACION_REGISTRO:
            self.escribir(f"{t - self.inicio:.4f} {ejes[0]} {ejes[1]} {ejes[2]} "
                          f"{''.join('L' if x else 'R' for x in lentos)} {int(ext)} {acel[0]} {acel[1]} {acel[2]}")

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_R:
            self.centro = (self.motor.yaw, self.motor.pitch)
            self.rastro = []
        elif ev.key() == Qt.Key.Key_Escape:
            self.close()

    def closeEvent(self, ev):
        self.lector.seguir = False
        self.lector.join(timeout=2)
        self.escribir(f"# RESUMEN lecturas={len(self.lecturas)}/s rapidas={self.rapidas} "
                      f"sesgo={self.motor.bias} cambios_de_modo={self.cambios}")
        if self.registro:
            self.registro.close()
        super().closeEvent(ev)

    # --- dibujo ----------------------------------------------------------------------------
    def texto(self, p, x, y, txt, size=12, color="#e8e8ee", bold=False):
        f = QFont("Segoe UI", size)
        f.setBold(bold)
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(int(x), int(y), txt)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#17171c"))
        self.texto(p, 24, 40, "Prueba del Motion Plus", 18, bold=True)
        y = 76
        for txt, ok in self.pasos[-7:]:
            color = {True: "#6fdc8c", False: "#ff8a80"}.get(ok, "#c8c8d0")
            self.texto(p, 24, y, ("✔ " if ok else "✘ " if ok is False else "• ") + txt, 11, color)
            y += 24
        if not self.ultimo:
            self.texto(p, 24, h - 30, "Si no avanza: cierra Wii Gamepad desde la bandeja del sistema (Salir) "
                                      "y vuelve a abrir esta prueba.", 10, "#9a9aa5")
            return
        ejes, lentos, acel = self.ultimo
        y += 10
        self.texto(p, 24, y, f"{len(self.lecturas)} lecturas/s · acelerómetro {acel}", 11, "#9a9aa5")
        for i, nombre in enumerate(("Izq/der (RX)", "Muñeca (RY)", "Arriba/abajo (RZ)")):
            y += 34
            dps = (ejes[i] - (self.motor.bias[i] if self.motor.bias else 0)) / wptr.UNITS_PER_DPS
            self.texto(p, 24, y, f"{nombre}: {dps:+7.1f} °/s  {'lento' if lentos[i] else 'RÁPIDO'}  "
                                 f"(rápidas: {self.rapidas[i]})", 11)
            largo = max(-1.0, min(1.0, dps / 400)) * 110
            p.fillRect(int(560 + min(0, largo)), int(y - 12), int(abs(largo)), 12,
                       QColor("#7c9cff" if lentos[i] else "#ffb74d"))
            p.fillRect(560, int(y - 14), 1, 16, QColor("#55555f"))
        # instrucciones según cómo va
        if self.motor.bias is None:
            guia = "1. Deja el Wiimote QUIETO sobre la mesa unos segundos."
        elif sum(self.rapidas) < 30:
            guia = ("2. Tómalo y gíralo con la muñeca: el punto lo sigue (R recentra). "
                    "Luego haz giros MUY rápidos, como un latigazo, a los lados y arriba-abajo.")
        else:
            guia = "3. ¡Listo! Ya se midió el modo rápido. Cierra la ventana: el registro quedó guardado."
        f = QFont("Segoe UI", 12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#ffd166"))
        p.drawText(QRectF(24, h - 110, w - 48, 70), int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignBottom), guia)
        self.texto(p, 24, h - 12, f"Registro: {getattr(self.registro, 'name', '-')}", 9, "#9a9aa5")
        # el punto que sigue al Wiimote (la izquierda/derecha puede salir al revés: se ajusta al calibrar)
        cx, cy = w * 0.75, h * 0.42
        x = min(max(cx + (self.motor.yaw - self.centro[0]) * GRADOS_A_PX, w * 0.55), w - 20)
        yy = min(max(cy + (self.motor.pitch - self.centro[1]) * GRADOS_A_PX, 20), h - 130)
        self.rastro = (self.rastro + [(x, yy)])[-60:]
        p.setPen(QPen(QColor("#3a3a44"), 1))
        p.drawLine(int(cx - 15), int(cy), int(cx + 15), int(cy))
        p.drawLine(int(cx), int(cy - 15), int(cx), int(cy + 15))
        for i, (a, b) in enumerate(self.rastro):
            c = QColor("#7c9cff")
            c.setAlphaF(i / len(self.rastro) * 0.6)
            p.setBrush(c)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(int(a - 3), int(b - 3), 6, 6)
        p.setBrush(QColor("#6fdc8c" if self.motor.frozen else "#ffffff"))
        p.drawEllipse(int(x - 9), int(yy - 9), 18, 18)


def demo_abrir():
    """Un Wiimote inventado que contesta como uno real y gira despacio (para probar sin Windows)."""
    class Mando:
        def __init__(self):
            self.cola, self.t0, self.activo = [], time.monotonic(), False

        def escribir(self, r):
            r = bytes(r)
            if r[0] == 0x16:
                self.cola.append(bytes((0x22, 0, 0, 0x16, 0)))
                if int.from_bytes(r[2:5], "big") == mp.ACTIVAR_MP:
                    self.activo = True
                    self.cola.append(bytes((0x20, 0, 0, 0x02, 0, 0, 0xC0)))
            elif r[0] == 0x17:
                ident = (0xA4, 0x20, 4, 5) if int.from_bytes(r[2:5], "big") == mp.ID_EXTENSION else (0xA6, 0x20, 0, 5)
                self.cola.append(bytes((0x21, 0, 0, 0x50, 0, 0xFA, 0, 0, *ident)) + bytes(10))
            return "demo"

        def leer(self, ms):
            if self.cola:
                return self.cola.pop(0)
            time.sleep(0.01)
            if not self.activo:
                return None
            t = time.monotonic() - self.t0
            giro = 0 if t < 3 else 30 * math.sin(t)  # °/s
            raw = [8192 + 50 + round(giro * 20.5), 8192, 8192 + round(giro * 10)]
            ext = [raw[0] & 0xFF, raw[1] & 0xFF, raw[2] & 0xFF, (raw[0] >> 6) & 0xFC | 3,
                   (raw[1] >> 6) & 0xFC | 2, (raw[2] >> 6) & 0xFC | 2]
            return bytes((0x35, 0, 0, 0x80, 0x80, 0x9A, *ext)) + bytes(10)

        def cerrar(self):
            pass
    mando = Mando()
    return lambda: iter([("demo", mando)])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    app = QApplication.instance() or QApplication(sys.argv[:1])
    if "--demo" in argv:
        abrir = demo_abrir()
    else:
        candado = QLockFile(str(Path(os.environ.get("TEMP") or "/tmp") / "wii-gamepad-ventana.lock"))
        if not candado.tryLock(100):
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(None, "Wii Gamepad", "Primero cierra Wii Gamepad: clic derecho en su icono de "
                                    "la bandeja del sistema → Salir. Luego vuelve a abrir esta prueba.")
            return 1
        import wii_windows_pair as wp
        hid, setupapi, kernel32 = wp.cargar_hid()
        abrir = lambda: wp.abrir_wiimotes(hid, setupapi, kernel32)  # noqa: E731
    try:
        registro = open(carpeta() / "motionplus.txt", "w", encoding="utf-8")
    except OSError:
        registro = None
    lector = Lector(queue.Queue(), abrir)
    ventana = Ventana(lector, registro)
    ventana.escribir("# t rx ry rz lentos(L/R) accesorio acel_x acel_y acel_z")
    lector.start()
    ventana.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
