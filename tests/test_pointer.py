#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Prueba el motor del puntero «apuntar» (Motion Plus) con lecturas sintéticas.

    python3 tests/test_pointer.py
"""
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import wii_pointer as wp  # noqa: E402

BIAS = (426.0, 1340.0, -1182.0)  # reposo medido en un Wiimote real
DT = 0.01  # el Motion Plus manda ~98 lecturas/s


def lecturas(engine, segundos, dps=(0.0, 0.0), ruido=70, t0=0.0, rng=None):
    """Alimenta el motor girando dps (yaw, pitch) en °/s; devuelve el tiempo final."""
    rng = rng or random.Random(1)
    jy, jp = engine.axes
    t = t0
    for _ in range(int(segundos / DT)):
        t += DT
        raw = list(BIAS)
        raw[jy] += dps[0] * wp.UNITS_PER_DPS
        raw[jp] += dps[1] * wp.UNITS_PER_DPS
        raw = [v + rng.gauss(0, ruido) for v in raw]
        engine.sample(t, raw)
    return t


SCREEN = {"connector": "HDMI-1", "x": 0, "y": 0, "w": 1920, "h": 1080, "desk_w": 3286, "desk_h": 1080}


class Filtros(unittest.TestCase):
    def test_mediana_quita_un_dato_basura(self):
        m = wp.Median3()
        m((10, 10, 10))
        m((11, 9, 10))
        self.assertEqual(m((321872, -332713, 12)), (11, 9, 10))  # el dato basura no pasa

    def test_one_euro_quieto_no_tiembla(self):
        f = wp.OneEuro2D()
        rng = random.Random(2)
        xs = [f(500 + rng.gauss(0, 10), 300 + rng.gauss(0, 10), i * DT)[0] for i in range(300)]
        self.assertLess(max(xs[100:]) - min(xs[100:]), 20)  # el dato crudo varía ±30 (60 de punta a punta)

    def test_one_euro_sigue_un_movimiento_rapido(self):
        f = wp.OneEuro2D()
        for i in range(50):
            f(0, 0, i * DT)
        for i in range(50, 80):  # barrido a 3000 px/s
            x, _ = f((i - 50) * 30, 0, i * DT)
        self.assertGreater(x, 0.8 * 29 * 30)


class Motor(unittest.TestCase):
    def test_aprende_el_sesgo_en_reposo(self):
        e = wp.Engine((0, 2))
        lecturas(e, 2.0)
        for j in (0, 2):
            self.assertAlmostEqual(e.bias[j], BIAS[j], delta=30)

    def test_suma_el_giro(self):
        e = wp.Engine((0, 2), BIAS)
        lecturas(e, 1.0, dps=(20.0, -10.0))
        self.assertAlmostEqual(e.yaw, 20.0, delta=1.0)
        self.assertAlmostEqual(e.pitch, -10.0, delta=1.0)

    def test_quieto_se_congela_y_no_deriva(self):
        e = wp.Engine((0, 2), [b + 60 for b in BIAS])  # sesgo un poco mal: 0.3 °/s de deriva
        t = lecturas(e, 1.0)
        self.assertTrue(e.frozen)
        yaw = e.yaw
        lecturas(e, 10.0, t0=t)
        self.assertAlmostEqual(e.yaw, yaw, delta=0.05)  # sin congelación serían ~3°
        self.assertAlmostEqual(e.bias[0], BIAS[0], delta=40)  # y aprendió el sesgo

    def test_se_suelta_al_moverse(self):
        e = wp.Engine((0, 2), BIAS)
        t = lecturas(e, 1.0)
        self.assertTrue(e.frozen)
        lecturas(e, 0.5, dps=(15.0, 0.0), t0=t)
        self.assertFalse(e.frozen)
        self.assertAlmostEqual(e.yaw, 7.5, delta=0.3)  # no se pierde el arranque

    def test_un_sesgo_viejo_se_corrige_en_el_primer_reposo(self):
        e = wp.Engine((0, 2), [b + 1500 for b in BIAS], trusted=False)
        lecturas(e, 2.0)
        self.assertAlmostEqual(e.bias[0], BIAS[0], delta=30)

    def test_un_giro_lento_y_parejo_no_es_reposo(self):
        e = wp.Engine((0, 2), BIAS)
        lecturas(e, 3.0, dps=(4.0, 0.0), ruido=20)
        self.assertAlmostEqual(e.yaw, 12.0, delta=0.6)
        self.assertAlmostEqual(e.bias[0], BIAS[0], delta=30)

    def test_ejes_de_otro_wiimote(self):
        e = wp.Engine((1, 2), BIAS)  # un -TR: izq/der = RY
        lecturas(e, 1.0, dps=(10.0, 0.0))
        self.assertAlmostEqual(e.yaw, 10.0, delta=1.0)


class Calibracion(unittest.TestCase):
    def test_detectar_ejes(self):
        # energías medidas con el Wiimote del usuario (RX = izq/der, RZ = arriba/abajo)
        h = [1755989216.0, 22844066.4, 24109640.7]
        v = [127507010.9, 94680737.7, 2603937135.9]
        self.assertEqual(wp.detect_axes(h, v), (0, 2, True))
        self.assertFalse(wp.detect_axes([10, 9, 8], [1, 2, 3])[2])

    def dianas(self):
        return [(x * 1920, y * 1080) for x, y in wp.TARGETS]

    def test_ajuste(self):
        # 14° de ancho y 8° de alto para el 60 % de la pantalla, con el eje Y invertido
        ang = [(-100 + 14 * (x - 0.2) / 0.6, 80 - 8 * (y - 0.2) / 0.6) for x, y in wp.TARGETS]
        m = wp.fit(ang, self.dianas())
        p = wp.Pointer({"axes": [0, 2], "bias": list(BIAS), "matrix": m, "screen": SCREEN})
        for (ya, pa), (tx, ty) in zip(ang, self.dianas()):
            x, y = p._map(ya, pa)
            self.assertAlmostEqual(x, tx, delta=1)
            self.assertAlmostEqual(y, ty, delta=1)
        x, y = p._map(-100 + 14 * 0.3 / 0.6, 80 - 8 * 0.3 / 0.6)  # el centro, sin haberlo medido
        self.assertAlmostEqual(x, 960, delta=1)
        self.assertAlmostEqual(y, 540, delta=1)

    def test_rechaza_dianas_juntas(self):
        ang = [(-100, 80), (-99.5, 80), (-99.5, 80.2), (-100, 80.2)]
        with self.assertRaises(ValueError):
            wp.fit(ang, self.dianas())

    def test_acepta_una_calibracion_real(self):
        wp.fit([(-91.66, 75.19), (-104.43, 74.56), (-104.15, 89.03), (-88.72, 86.71)], self.dianas())

    def test_rechaza_una_diana_corrida(self):
        ang = [(-100, 80), (-86, 80), (-86, 72), (-100, 79)]  # la cuarta se midió a medio camino
        with self.assertRaises(ValueError):
            wp.fit(ang, self.dianas())

    def test_recentrar_y_escritorio(self):
        ang = [(14 * (x - 0.2) / 0.6, -8 * (y - 0.2) / 0.6) for x, y in wp.TARGETS]
        p = wp.Pointer({"axes": [0, 2], "bias": list(BIAS), "matrix": wp.fit(ang, self.dianas()),
                        "screen": SCREEN})
        p.engine.yaw, p.engine.pitch = 3.0, 1.0  # apunta al centro, pero se movió de lugar
        p.recenter()
        x, y = p.position(1.0)
        self.assertAlmostEqual(x, 960, delta=0.5)
        self.assertAlmostEqual(y, 540, delta=0.5)
        fx, fy = p.desktop(x, y)  # el monitor grande a la izquierda de un escritorio de 3286 px
        self.assertAlmostEqual(fx, 960 / 3286, places=3)
        self.assertAlmostEqual(fy, 0.5, places=3)
        self.assertEqual(p.desktop(5000, -40), (1919 / 3286, 0.0))  # recortado a su monitor
        self.assertTrue(wp.valid(p.calibration()))

    def test_clic_firme(self):
        ang = [(14 * (x - 0.2) / 0.6, -8 * (y - 0.2) / 0.6) for x, y in wp.TARGETS]
        p = wp.Pointer({"axes": [0, 2], "bias": list(BIAS), "matrix": wp.fit(ang, self.dianas()), "screen": SCREEN})
        t = 0.0
        for _ in range(100):  # quieto apuntando a un sitio
            t += DT
            before = p.position(t)
        p.engine.yaw += 1.0  # al apretar el botón el Wiimote se mueve 1° (~137 px)
        held = p.hold(t + DT)
        self.assertLess(math.dist(held, before), 2)
        self.assertEqual(p.position(t + 2 * DT), held)  # se queda ahí un momento
        self.assertNotEqual(p.position(t + 1.0), held)  # y después sigue al Wiimote

    def test_estabilidad(self):
        e = wp.Engine((0, 2), BIAS, stability=2.5)
        lecturas(e, 1.0, dps=(2.0, 0.0), ruido=20)  # una mano que tiembla a 2 °/s
        self.assertTrue(e.frozen)

    def test_valid(self):
        self.assertFalse(wp.valid({}))
        self.assertFalse(wp.valid({"axes": [0, 0], "matrix": [[1, 0, 0], [0, 1, 0]], "screen": SCREEN}))
        self.assertFalse(wp.valid({"axes": [0, 2], "matrix": [[1, 0, math.nan], [0, 1, 0]], "screen": SCREEN}))


class Puente(unittest.TestCase):
    """El código del puente que lleva las lecturas al puntero absoluto, sin dispositivos reales."""

    def test_lecturas_al_puntero_absoluto(self):
        from types import SimpleNamespace
        from evdev import ecodes as e
        import wii_gamepad as wg
        calib = {"axes": [0, 2], "bias": [0.0, 0.0, 0.0], "matrix": [[100.0, 0.0, 1000.0], [0.0, -100.0, 500.0]],
                 "screen": {"connector": "T", "x": 0, "y": 0, "w": 2000, "h": 1000, "desk_w": 4000, "desk_h": 1000}}
        moves = []
        player = SimpleNamespace(aim_ptr=wp.Pointer(calib), mp_raw={}, last_input=0.0,
                                 bridge=SimpleNamespace(mouse=SimpleNamespace(absolute=lambda x, y: moves.append((x, y)))))
        t = 0.0
        for i in range(250):  # 1 s quieto, 1 s girando a 5 °/s y medio segundo quieto
            t += DT
            rx = 925 if 100 <= i < 200 else 0
            player.mp_raw = {e.ABS_RX: rx, e.ABS_RY: 0, e.ABS_RZ: 0}
            wg.Player.aim_sample(player, t)
        x, y = moves[-1]
        self.assertAlmostEqual(x * 4000, 1500, delta=25)  # 5° * 100 px/° desde el centro; escritorio de 4000 px
        self.assertAlmostEqual(y, 0.5, delta=0.01)
        self.assertGreater(player.last_input, 0)  # girar cuenta como usar el Wiimote


    def test_ejes_del_giroscopio_viejo(self):
        from types import SimpleNamespace
        from evdev import ecodes as e
        import wii_gamepad as wg
        # la calibración de un Wiimote con el accesorio Motion Plus: izq/der = RX (al revés), arriba/abajo = RZ
        calib = {"axes": [0, 2], "bias": [0.0, 0.0, 0.0], "matrix": [[-67.1, 4.7, 1201.2], [-2.4, 65.8, -615.0]],
                 "screen": SCREEN}
        player = SimpleNamespace(aim_calibration=lambda: calib)
        self.assertEqual(wg.Player.gyro_axes_map(player), {e.ABS_RX: (0, True), e.ABS_RZ: (1, False)})
        player = SimpleNamespace(aim_calibration=lambda: None)  # sin calibrar: lo de siempre (un -TR)
        self.assertEqual(wg.Player.gyro_axes_map(player), wg.GYRO_AXES)


if __name__ == "__main__":
    unittest.main()
