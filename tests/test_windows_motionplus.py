#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Prueba la activación y lectura del Motion Plus en Windows con un Wiimote simulado.

    python3 tests/test_windows_motionplus.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import wii_windows_motionplus as mp  # noqa: E402


def datos_mp(rx, ry, rz, lentos=(True, True, True), extension=False):
    """Los 6 bytes que manda el Motion Plus para esas lecturas crudas (0..16383)."""
    ext = [rx & 0xFF, ry & 0xFF, rz & 0xFF,
           (rx >> 6) & 0xFC | (0x02 if lentos[0] else 0) | (0x01 if lentos[2] else 0),
           (ry >> 6) & 0xFC | (0x02 if lentos[1] else 0) | (0x01 if extension else 0),
           (rz >> 6) & 0xFC | 0x02]
    return bytes(ext)


class WiimoteFalso:
    """Contesta como un Wiimote con Motion Plus (o sin él)."""

    def __init__(self, con_mp=True, manda_estado=True):
        self.con_mp, self.manda_estado = con_mp, manda_estado
        self.registros = {}
        self.salida = []  # reportes que manda el Wiimote
        self.recibidos = []

    def escribir(self, r):
        r = bytes(r)
        self.recibidos.append(r)
        if r[0] == 0x16:
            direccion = int.from_bytes(r[2:5], "big")
            self.registros[direccion] = r[6]
            error = 0 if self.con_mp or direccion < 0xA60000 else 7
            self.salida.append(bytes((0x22, 0, 0, 0x16, error)))
            if direccion == mp.ACTIVAR_MP and self.con_mp and self.manda_estado:
                self.salida.append(bytes((0x20, 0, 0, 0x02, 0, 0, 0xC0)))
        elif r[0] == 0x17:
            direccion = int.from_bytes(r[2:5], "big")
            if direccion == mp.ID_MP and self.con_mp:
                ident, error = bytes((0, 0, 0xA6, 0x20, 0, 5)), 0
            elif direccion == mp.ID_EXTENSION and self.registros.get(mp.ACTIVAR_MP) == 4:
                ident, error = bytes((0, 0, 0xA4, 0x20, 4, 5)), 0
            else:
                ident, error = bytes(6), 8
            self.salida.append(bytes((0x21, 0, 0, 0x50 | error, 0, 0xFA)) + ident + bytes(10))

    def llegan(self, sonda):
        while self.salida:
            sonda.reporte(self.salida.pop(0))


class Lectura(unittest.TestCase):
    def test_reposo_y_lento(self):
        ejes, lentos, ext = mp.motion_plus(datos_mp(8192 + 100, 8192, 8192 - 50))
        self.assertEqual(ejes, (900, 0, -450))  # como hid-wiimote: x9 en modo lento
        self.assertEqual(lentos, (True, True, True))
        self.assertFalse(ext)

    def test_modo_rapido(self):
        ejes, lentos, _ = mp.motion_plus(datos_mp(8192 + 1000, 8192, 8192, lentos=(False, True, True)))
        self.assertEqual(lentos, (False, True, True))
        self.assertAlmostEqual(ejes[0] / 185, 1000 * 9 * 2000 / 440 / 185, delta=1)  # ~221 °/s

    def test_extremos(self):
        ejes, _, _ = mp.motion_plus(datos_mp(16383, 0, 8192))
        self.assertEqual(ejes[:2], (8191 * 9, -8192 * 9))

    def test_no_son_del_motion_plus(self):
        ext = bytearray(datos_mp(8192, 8192, 8192))
        ext[5] &= ~0x02  # datos de un accesorio enchufado de paso
        self.assertIsNone(mp.motion_plus(bytes(ext)))

    def test_ids(self):
        self.assertTrue(mp.es_motion_plus(bytes((0, 0, 0xA6, 0x20, 0, 5))))
        self.assertTrue(mp.es_motion_plus(bytes((0, 0, 0xA4, 0x20, 4, 5)), activo=True))
        self.assertFalse(mp.es_motion_plus(bytes((0, 0, 0xA4, 0x20, 0, 0))))  # un Nunchuk


class Activacion(unittest.TestCase):
    def armar(self, **kw):
        self.t = 0.0
        self.wii = WiimoteFalso(**kw)
        self.pasos, self.datos = [], []
        sonda = mp.Sonda(self.wii.escribir, lambda txt, ok: self.pasos.append((txt, ok)),
                         lambda *d: self.datos.append(d), reloj=lambda: self.t)
        return sonda

    def test_activa_y_lee(self):
        s = self.armar()
        s.iniciar()
        for _ in range(5):
            self.wii.llegan(s)
        self.assertEqual(s.estado, "leyendo", self.pasos)
        self.assertEqual(self.wii.recibidos[-1], mp.MODO_MOTION_PLUS)
        s.reporte(bytes((0x35, 0, 0, 0x80, 0x80, 0x80)) + datos_mp(8192 + 20, 8192, 8192) + bytes(10))
        self.assertEqual(self.datos[0][1], (180, 0, 0))
        self.assertEqual(self.datos[0][4], (0x80, 0x80, 0x80))  # acelerómetro

    def test_sin_reporte_de_estado_confirma_igual(self):
        s = self.armar(manda_estado=False)
        s.iniciar()
        for _ in range(5):
            self.wii.llegan(s)
        self.assertEqual(s.estado, "esperar_estado")
        self.t += mp.ESPERA + 0.1
        s.tic()
        self.wii.llegan(s)
        self.assertEqual(s.estado, "leyendo", self.pasos)

    def test_sin_motion_plus(self):
        s = self.armar(con_mp=False)
        s.iniciar()
        for _ in range(5):
            self.wii.llegan(s)
        self.assertEqual(s.estado, "error")
        self.assertFalse(self.pasos[-1][1])

    def test_repite_si_no_contesta_y_se_rinde(self):
        s = self.armar()
        s.iniciar()
        self.wii.salida.clear()  # se perdió la respuesta
        for _ in range(mp.REINTENTOS):
            self.t += mp.ESPERA + 0.1
            s.tic()
            self.wii.salida.clear()
        self.assertEqual(sum(r[0] == 0x16 for r in self.wii.recibidos), mp.REINTENTOS)
        self.assertEqual(s.estado, "error")

    def test_tras_un_estado_repite_el_modo(self):
        s = self.armar()
        s.iniciar()
        for _ in range(5):
            self.wii.llegan(s)
        self.wii.recibidos.clear()
        s.reporte(bytes((0x20, 0, 0, 0x02, 0, 0, 0xC0)))
        self.assertEqual(self.wii.recibidos, [mp.MODO_MOTION_PLUS])

    def test_apagar(self):
        s = self.armar()
        s.apagar()
        self.assertEqual(self.wii.registros[mp.APAGAR], 0x55)


if __name__ == "__main__":
    unittest.main()
