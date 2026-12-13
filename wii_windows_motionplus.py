#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Motion Plus en Windows (prototipo): activarlo por HID y leerlo con las mismas unidades que
el driver hid-wiimote de Linux, así el puntero «apuntar» (wii_pointer) funciona igual.

Secuencia (wiibrew.org/wiki/Wiimote/Extension_Controllers/Wii_Motion_Plus y hid-wiimote):
1. Escribir 0x55 en 0xA600F0 (prepara el Motion Plus, que vive aparte del accesorio).
2. Leer su id en 0xA600FA: «?? ?? A6 20 ?? 05» si hay Motion Plus.
3. Escribir 0x04 en 0xA600FE: se activa y pasa a ser «el accesorio» (llega un reporte de
   estado con el accesorio enchufado). Su id en 0xA400FA queda «?? ?? A4 20 04 05».
4. Modo 0x35 continuo: botones, acelerómetro y 16 bytes del accesorio, ~100 por segundo.
Para apagarlo: escribir 0x55 en 0xA400F0 (lo mismo que activa un accesorio normal).

Los datos (6 bytes): 14 bits por eje con 8192 en reposo y un bit «lento» por eje. hid-wiimote
multiplica por 9 en modo lento y por 18 en el rápido; aquí el rápido usa la escala de verdad
(~4.5 veces menos sensible que el lento), que el prototipo mide para confirmarla.
"""

import time

INIT_MP = 0xA600F0
ID_MP = 0xA600FA
ACTIVAR_MP = 0xA600FE
ID_EXTENSION = 0xA400FA
APAGAR = 0xA400F0
SOLO_MOTION_PLUS = 0x04  # 0x05: con el Nunchuk de paso, 0x07: con el Classic (aún no)

MODO_BOTONES = bytes((0x12, 0x00, 0x30))
MODO_MOTION_PLUS = bytes((0x12, 0x04, 0x35))  # continuo: botones + acelerómetro + 16 del accesorio
PEDIR_ESTADO = bytes((0x15, 0x00))
LENTO = 9          # unidades de hid-wiimote por unidad cruda en modo lento (185 ≈ 1 °/s)
RAPIDO = 9 * 2000 / 440  # modo rápido: hasta ~2000 °/s con los mismos 14 bits que ~440 °/s del lento
ESPERA = 1.0       # s para que conteste cada paso antes de repetirlo
REINTENTOS = 3


def escribir_registro(direccion, valor):
    return bytes((0x16, 0x04, *direccion.to_bytes(3, "big"), 1, valor)) + bytes(15)


def leer_registro(direccion, largo):
    return bytes((0x17, 0x04, *direccion.to_bytes(3, "big"), *largo.to_bytes(2, "big")))


def es_motion_plus(ident, activo=False):
    """El id de 6 bytes es de un Motion Plus (sin activar en 0xA600FA, o ya activo en 0xA400FA)."""
    return len(ident) >= 6 and ident[2] == (0xA4 if activo else 0xA6) and ident[3] == 0x20 and ident[5] == 0x05


def motion_plus(ext, rapido=RAPIDO):
    """Los 6 bytes del Motion Plus: ((rx, ry, rz) con las unidades de hid-wiimote en Linux,
    (lentos x, y, z), accesorio enchufado en el Motion Plus), o None si no son del Motion Plus.
    rx = izquierda/derecha, ry = muñeca, rz = arriba/abajo (como ABS_RX/RY/RZ en Linux)."""
    if len(ext) < 6 or not ext[5] & 0x02:
        return None
    crudos = [(ext[i] | (ext[3 + i] << 6) & 0xFF00) - 8192 for i in range(3)]
    lentos = (bool(ext[3] & 0x02), bool(ext[4] & 0x02), bool(ext[3] & 0x01))
    ejes = tuple(round(c * (LENTO if lento else rapido)) for c, lento in zip(crudos, lentos))
    return ejes, lentos, bool(ext[4] & 0x01)


class Sonda:
    """Activa el Motion Plus paso a paso con lo que conteste el Wiimote.

    enviar(reporte) manda un reporte de salida; al_paso(texto, ok) cuenta cómo va;
    al_dato(t, ejes, lentos, ext, acel) recibe cada lectura. Se le pasan los reportes que
    llegan (reporte()) y se le llama seguido (tic()) para repetir lo que no contestó."""

    def __init__(self, enviar, al_paso, al_dato, reloj=time.monotonic):
        self.enviar, self.al_paso, self.al_dato, self.reloj = enviar, al_paso, al_dato, reloj
        self.estado = "inicio"
        self.ultimo = None  # (reporte, cuándo, intentos) del paso que espera respuesta
        self.leyendo = False
        self.lecturas = 0

    # --- pasos --------------------------------------------------------------------------
    def pedir(self, estado, reporte):
        self.estado = estado
        self.ultimo = (reporte, self.reloj(), 1)
        self.enviar(reporte)

    def iniciar(self):
        self.enviar(MODO_BOTONES)
        self.al_paso("Preparando el Motion Plus (0x55 en 0xA600F0)…", None)
        self.pedir("init", escribir_registro(INIT_MP, 0x55))

    def fallar(self, texto):
        self.estado, self.ultimo = "error", None
        self.al_paso(texto, False)

    def tic(self):
        if not self.ultimo:
            return
        reporte, desde, intentos = self.ultimo
        if self.reloj() - desde < ESPERA:
            return
        if self.estado == "esperar_estado":  # el reporte de estado no llegó: se confirma igual
            self.confirmar()
        elif intentos >= REINTENTOS:
            self.fallar(f"El Wiimote no contestó al paso «{self.estado}» ({REINTENTOS} intentos)")
        else:
            self.ultimo = (reporte, self.reloj(), intentos + 1)
            self.enviar(reporte)

    def confirmar(self):
        self.al_paso("Confirmando que quedó activo (id en 0xA400FA)…", None)
        self.pedir("confirmar", leer_registro(ID_EXTENSION, 6))

    def apagar(self):
        """Deja el Wiimote como estaba: sin Motion Plus y solo con botones."""
        self.enviar(escribir_registro(APAGAR, 0x55))
        self.enviar(MODO_BOTONES)

    # --- lo que llega ---------------------------------------------------------------------
    def reporte(self, r):
        if not r:
            return
        kind = r[0]
        if kind == 0x22 and len(r) >= 5 and r[3] == 0x16:  # confirmación de una escritura
            self.escrito(r[4])
        elif kind == 0x21 and len(r) >= 12:
            self.leido(r[3] & 0x0F, bytes(r[6:12]))
        elif kind == 0x20:
            self.al_estado(len(r) > 3 and bool(r[3] & 0x02))
        elif kind == 0x35 and len(r) >= 12 and self.leyendo:
            dato = motion_plus(r[6:12])
            if dato:
                self.lecturas += 1
                self.al_dato(self.reloj(), *dato, tuple(r[3:6]))

    def escrito(self, error):
        if self.estado == "init":
            if error:
                return self.fallar(f"No se pudo preparar el Motion Plus (error {error}): ¿tiene Motion Plus?")
            self.al_paso("Leyendo el id del Motion Plus (0xA600FA)…", None)
            self.pedir("id", leer_registro(ID_MP, 6))
        elif self.estado == "activar":
            if error:
                return self.fallar(f"No se pudo activar el Motion Plus (error {error})")
            self.al_paso("Activado: esperando que el Wiimote avise…", None)
            self.estado, self.ultimo = "esperar_estado", (None, self.reloj(), 1)

    def leido(self, error, ident):
        hexa = " ".join(f"{b:02X}" for b in ident)
        if self.estado == "id":
            if error or not es_motion_plus(ident):
                return self.fallar(f"Este Wiimote no tiene Motion Plus (error {error}, id {hexa})")
            self.al_paso(f"Motion Plus encontrado (id {hexa})", True)
            self.pedir("activar", escribir_registro(ACTIVAR_MP, SOLO_MOTION_PLUS))
        elif self.estado == "confirmar":
            if error or not es_motion_plus(ident, activo=True):
                return self.fallar(f"El Motion Plus no quedó activo (error {error}, id {hexa})")
            self.al_paso(f"Motion Plus activo (id {hexa}): leyendo", True)
            self.estado, self.ultimo, self.leyendo = "leyendo", None, True
            self.enviar(MODO_MOTION_PLUS)

    def al_estado(self, accesorio):
        if self.estado == "esperar_estado" and accesorio:
            self.confirmar()
        elif self.leyendo:  # tras un reporte de estado hay que repetir el modo
            self.enviar(MODO_MOTION_PLUS)
