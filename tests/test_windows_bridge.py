#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Prueba el puente de Windows (wii_windows.py) con un Wiimote, un vgamepad y un SendInput
falsos, sin Windows. No demuestra que ViGEmBus ni SendInput se comporten igual de verdad.

    python3 tests/test_windows_bridge.py
"""
import contextlib
import ctypes
import io
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import wii_gamepad as wg  # noqa: E402
import wii_windows as ww  # noqa: E402
import wii_windows_pair as wp  # noqa: E402

RUTA = r"\\?\hid#{00001124-0000-1000-8000-00805f9b34fb}_vid&0002057e_pid&0306#9&1&0000"
NOMBRES_XUSB = ["A", "B", "X", "Y", "LEFT_SHOULDER", "RIGHT_SHOULDER", "BACK", "START", "GUIDE",
                "LEFT_THUMB", "RIGHT_THUMB", "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT"]


class GamepadFalso:
    def __init__(self):
        self.botones, self.estado, self.updates, self.vibrar = set(), {}, 0, None

    def press_button(self, button):
        self.botones.add(button)

    def release_button(self, button):
        self.botones.discard(button)

    def left_trigger(self, value):
        self.estado["lt"] = value

    def right_trigger(self, value):
        self.estado["rt"] = value

    def left_joystick(self, x_value, y_value):
        self.estado["l"] = (x_value, y_value)

    def right_joystick(self, x_value, y_value):
        self.estado["r"] = (x_value, y_value)

    def update(self):
        self.updates += 1

    def register_notification(self, callback_function):
        self.vibrar = callback_function


VGAMEPAD = types.SimpleNamespace(
    VX360Gamepad=GamepadFalso,
    XUSB_BUTTON=types.SimpleNamespace(**{"XUSB_GAMEPAD_" + n: n for n in NOMBRES_XUSB}))


class MandoFalso:
    """Se comporta como wii_windows_pair.MandoHid."""

    def __init__(self, acepta=True):
        self.acepta, self.escritos, self.reportes = acepta, [], []
        self.cerrado = self.desconectado = False
        self.pendiente = False

    def escribir(self, reporte):
        self.escritos.append(bytes(reporte))
        return "WriteFile" if self.acepta else None

    def leer(self, _ms):
        if self.desconectado:
            raise OSError(1167, "desconectado")
        return self.reportes.pop(0) if self.reportes else None

    def cerrar(self):
        self.cerrado = True


def botones(byte0=0, byte1=0):
    return bytes((0x30, byte0, byte1))


SOLTAR = botones()
A = botones(0, 0x08)
DERECHA = botones(0x02, 0)
MAS_MENOS = botones(0x10, 0x10)


class Base(unittest.TestCase):
    """Un puente con un Wiimote falso enchufado en RUTA."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Path(self.tmp.name) / "config.json"
        self.enviados = []
        self.mandos = {RUTA: MandoFalso()}
        self.rutas = [RUTA]
        crear = lambda n: ww.PadWindows(n, vgamepad=VGAMEPAD)  # noqa: E731
        with contextlib.redirect_stdout(io.StringIO()):
            self.bridge = ww.BridgeWindows(crear(1), ww.MouseWindows(self.enviados.extend), self.config,
                                           rutas=lambda: list(self.rutas), abrir=self.mandos.get,
                                           esperar=lambda _m, _s: None, crear_pad=crear)

    def tearDown(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.bridge.close()
        self.tmp.cleanup()

    @property
    def mando(self):
        return self.mandos[RUTA]

    @property
    def gamepad(self):
        return self.bridge.pads[1].gamepad

    def conectar(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.bridge.scan()
        return self.bridge.players.get(RUTA)

    def pulsar(self, *reportes):
        self.mando.reportes.extend(reportes)
        with contextlib.redirect_stdout(io.StringIO()):
            self.bridge.players[RUTA].leer()

    def perfil(self, nombre):
        cfg = wg.load_config(self.config)
        cfg["active"] = nombre
        wg.save_config(cfg, self.config)
        with contextlib.redirect_stdout(io.StringIO()):
            self.bridge.reload()


class Puente(Base):
    def test_conecta_enciende_su_led_y_pide_botones_y_estado(self):
        self.assertIsNotNone(self.conectar())
        self.assertEqual(self.mando.escritos[:3], [bytes((0x11, 0x10)), wp.MODO_BOTONES, wp.PEDIR_ESTADO])

    def test_dos_wiimotes_llevan_led_y_mando_distintos(self):
        otra = RUTA.replace("9&1", "9&2")
        self.mandos[otra] = MandoFalso()
        self.rutas.append(otra)
        self.conectar()
        self.assertEqual(self.mandos[otra].escritos[0], bytes((0x11, 0x20)))
        self.assertEqual(self.bridge.players[otra].number, 2)
        self.assertIsNot(self.bridge.players[otra].pad, self.bridge.players[RUTA].pad)

    def test_perfil_recomendado(self):
        self.conectar()
        self.pulsar(A)
        self.assertEqual(self.gamepad.botones, {"A"})
        self.pulsar(DERECHA)  # Recomendado: cruceta → = B
        self.assertEqual(self.gamepad.botones, {"B"})
        self.pulsar(SOLTAR)
        self.assertEqual(self.gamepad.botones, set())

    def test_b_es_el_gatillo_derecho(self):
        self.conectar()
        self.pulsar(botones(0, 0x04))
        self.assertEqual(self.gamepad.estado["rt"], 255)
        self.pulsar(SOLTAR)
        self.assertEqual(self.gamepad.estado["rt"], 0)

    def test_cruceta_de_xbox(self):
        self.perfil(wg.STEAM_INPUT)
        self.conectar()
        self.pulsar(botones(0x08 | 0x02, 0))  # arriba y derecha
        self.assertEqual(self.gamepad.botones, {"DPAD_UP", "DPAD_RIGHT"})
        self.pulsar(SOLTAR)
        self.assertEqual(self.gamepad.botones, set())

    def test_stick_de_lado_con_y_al_reves(self):
        self.perfil("Wiimote de lado (sin Nunchuk)")
        self.conectar()
        self.pulsar(botones(0x08, 0))  # arriba del Wiimote = stick a la izquierda
        self.assertEqual(self.gamepad.estado["l"], (-32767, 0))
        self.pulsar(botones(0x01, 0))  # izquierda = stick abajo; XInput lo quiere negativo
        self.assertEqual(self.gamepad.estado["l"], (0, -32767))

    def test_modo_mouse_clic_y_puntero(self):
        self.conectar()
        self.pulsar(MAS_MENOS, SOLTAR)
        self.assertIsNotNone(self.bridge.mouse_owner)
        self.assertEqual(self.gamepad.botones, set())  # + y − no llegan al juego
        self.pulsar(A)
        self.assertIn(("mouse", 0x0002, 0), self.enviados)
        self.pulsar(SOLTAR)
        self.assertIn(("mouse", 0x0004, 0), self.enviados)
        self.enviados.clear()
        self.pulsar(DERECHA)
        p = self.bridge.players[RUTA]
        for _ in range(3):
            self.bridge.mouse.velocity = p.mouse_velocity(time.monotonic())
            self.bridge.mouse.tick(time.monotonic())
            time.sleep(0.02)
        movs = [ev for ev in self.enviados if ev[0] == "mover"]
        self.assertTrue(movs and all(dx > 0 and dy == 0 for _, dx, dy in movs))
        self.pulsar(SOLTAR, MAS_MENOS, SOLTAR)
        self.assertIsNone(self.bridge.mouse_owner)

    def test_combinacion_del_modo_mouse_con_teclas(self):
        self.conectar()
        self.pulsar(MAS_MENOS, SOLTAR)
        self.enviados.clear()
        self.pulsar(botones(0, 0x02))  # 1 = Esc
        self.assertEqual(self.enviados, [("tecla", 0x1B, 0)])
        self.pulsar(SOLTAR)
        self.assertEqual(self.enviados[-1], ("tecla", 0x1B, ww.KEYEVENTF_KEYUP))

    def test_dormido_no_se_conecta_y_se_reintenta(self):
        self.mando.acepta = False
        self.assertIsNone(self.conectar())
        self.assertTrue(self.mando.cerrado)
        self.mandos[RUTA] = MandoFalso()
        self.assertIsNone(self.conectar())  # aún no toca reintentar
        self.bridge.dormidos[RUTA] = 0
        self.assertIsNotNone(self.conectar())

    def test_al_esperar_se_llama_y_puede_salir(self):
        vueltas = []

        def tecla():
            vueltas.append(1)
            if len(vueltas) == 3:
                self.bridge.salir = True
        self.bridge.al_esperar = tecla
        with contextlib.redirect_stdout(io.StringIO()):
            self.bridge.run(hasta=time.monotonic() + 5)
        self.assertEqual(len(vueltas), 3)

    def test_desconectado_se_quita(self):
        self.conectar()
        self.pulsar(A)
        self.mando.desconectado = True
        with contextlib.redirect_stdout(io.StringIO()):
            self.bridge.run(hasta=time.monotonic() + 0.05)
        self.assertEqual(self.bridge.players, {})
        self.assertEqual(self.gamepad.botones, set())  # el juego no se queda con A apretado

    def test_apagado_por_inactividad(self):
        apagados = []
        self.bridge.desconectar = lambda ruta: apagados.append(ruta) or True
        p = self.conectar()
        self.assertEqual(self.bridge.idle_timeout, 600)  # 10 min, como en Linux
        ahora = time.monotonic()
        with contextlib.redirect_stdout(io.StringIO()):
            p.tick(ahora)
            self.assertEqual(apagados, [])
            p.last_input = ahora - 601
            p.tick(ahora)
        self.assertEqual((apagados, p.idle_off), ([RUTA], True))

    def test_apagado_sin_bluetooth_no_falla(self):
        p = self.conectar()
        p.last_input = time.monotonic() - 601
        with contextlib.redirect_stdout(io.StringIO()) as salida:
            p.tick(time.monotonic())
        self.assertFalse(p.idle_off)
        self.assertNotIn("bluetoothctl", salida.getvalue())

    def test_asistente_detecta_sin_mandar_al_juego(self):
        self.conectar()
        self.bridge.aprender = True
        with contextlib.redirect_stdout(io.StringIO()):
            self.bridge.check_learning()
        self.pulsar(A, SOLTAR)
        self.assertEqual(self.bridge.aprendidos, ["A"])
        self.assertEqual(self.gamepad.botones, set())
        self.bridge.aprender = False
        with contextlib.redirect_stdout(io.StringIO()):
            self.bridge.check_learning()
        self.pulsar(A)
        self.assertIn("A", self.gamepad.botones)

    def test_cada_wiimote_con_su_nombre_y_perfil_por_mac(self):
        cfg = wg.load_config(self.config)
        cfg["devices"]["D8:6B:F7:EC:72:19"] = {"name": "Rojo", "profile": "Roblox"}
        wg.save_config(cfg, self.config)
        with contextlib.redirect_stdout(io.StringIO()):
            self.bridge.reload()
        self.bridge.identificar = lambda ruta: "D8:6B:F7:EC:72:19"
        p = self.conectar()
        self.assertEqual((p.id, p.label, p.profile_name), ("D8:6B:F7:EC:72:19", "Rojo", "Roblox"))

    def test_pila(self):
        p = self.conectar()
        antes = len(self.mando.escritos)
        self.pulsar(bytes((0x20, 0, 0, 0, 0, 0, 0x64)))
        self.assertEqual(self.mando.escritos[antes:], [wp.MODO_BOTONES])  # tras el estado se repite el modo
        with contextlib.redirect_stdout(io.StringIO()):
            p.tick(time.monotonic())
        self.assertEqual(p.battery_level, 50)

    def test_vibracion_del_juego(self):
        p = self.conectar()
        self.gamepad.vibrar(None, None, 255, 0, 0, None)
        p.rumble.pulse_until = 0
        p.tick(time.monotonic())
        self.assertEqual(self.mando.escritos[-1], bytes((0x10, 0x01)))
        self.pulsar(A)
        self.gamepad.vibrar(None, None, 0, 0, 0, None)
        p.tick(time.monotonic())
        self.assertEqual(self.mando.escritos[-1], bytes((0x10, 0x00)))

    def test_los_leds_conservan_la_vibracion(self):
        p = self.conectar()
        p.wiimote.vibrando = 1
        p.wiimote.leds(2)
        self.assertEqual(self.mando.escritos[-1], bytes((0x11, 0x21)))


REPOSO_CLASSIC = bytes((0xA0, 0x20, 0x10, 0x00, 0xFF, 0xFF))  # sticks al centro, nada apretado


def estado(enchufado):
    return bytes((0x20, 0, 0, 0x02 if enchufado else 0, 0, 0, 0xC8))


def id_leido(ident, error=0):
    return bytes((0x21, 0, 0, 0x50 | error, 0x00, 0xFA, *ident)) + bytes(10)


def con_classic(ext, byte0=0, byte1=0):
    return bytes((0x32, byte0, byte1, *ext, 0, 0))


class Classic(Base):
    def enchufar(self, primer_byte=0x00):
        p = self.conectar()
        antes = len(self.mando.escritos)
        self.pulsar(estado(True))
        self.assertEqual(self.mando.escritos[antes:], [*ww.ACTIVAR_EXTENSION, ww.MODO_EXTENSION])
        self.pulsar(id_leido((primer_byte, 0x00, 0xA4, 0x20, 0x01, 0x01)))
        self.assertIn(wg.CLASSIC, p.extras)
        self.pulsar(con_classic(REPOSO_CLASSIC))
        return p

    def test_decodificar(self):
        self.assertEqual(ww.classic(REPOSO_CLASSIC),
                         (set(), {wg.e.ABS_HAT1X: 0, wg.e.ABS_HAT1Y: 0, wg.e.ABS_HAT2X: 0, wg.e.ABS_HAT2Y: 0}))
        todo = ww.classic(bytes((0xFF, 0xFF, 0xFF, 0xFF, 0x00, 0x00)))
        self.assertEqual(todo[0], set(ww.BOTONES_CLASSIC))
        self.assertEqual(set(todo[1].values()), {31, 30})  # izq. de 6 bits, der. de 5
        self.assertEqual(set(ww.BOTONES_CLASSIC), set(wg.CLASSIC_BUTTONS))

    def test_botones_por_posicion_como_en_xbox(self):
        self.enchufar()
        ext = bytearray(REPOSO_CLASSIC)
        ext[5] &= ~0x40  # b, abajo = A de Xbox
        self.pulsar(con_classic(ext))
        self.assertEqual(self.gamepad.botones, {"A"})
        ext[5] &= ~0x80  # ZL = LT
        self.pulsar(con_classic(ext))
        self.assertEqual(self.gamepad.estado["lt"], 255)
        self.pulsar(con_classic(REPOSO_CLASSIC))
        self.assertEqual(self.gamepad.botones, set())
        self.assertEqual(self.gamepad.estado["lt"], 0)

    def test_classic_pro(self):
        self.enchufar(primer_byte=0x01)

    def test_sticks(self):
        self.enchufar()
        ext = bytearray(REPOSO_CLASSIC)
        ext[0] = (ext[0] & 0xC0) | 0x3F  # izquierdo a la derecha del todo
        ext[1] = (ext[1] & 0xC0) | 0x3F  # y arriba del todo
        self.pulsar(con_classic(ext))
        x, y = self.gamepad.estado["l"]
        self.assertGreater(x, 30000)
        self.assertGreater(y, 30000)  # XInput: arriba es positivo
        ext[2] = (ext[2] & 0xE0) | 0x00  # derecho abajo del todo
        self.pulsar(con_classic(ext))
        self.assertLess(self.gamepad.estado["r"][1], -30000)

    def test_reposo_movido_al_enchufarlo_no_se_toma_como_centro(self):
        p = self.conectar()
        self.pulsar(estado(True), id_leido((0, 0, 0xA4, 0x20, 0x01, 0x01)))
        ext = bytearray(REPOSO_CLASSIC)
        ext[0] = (ext[0] & 0xC0) | 0x3F  # empujado al tope
        self.pulsar(con_classic(ext))
        self.assertEqual(p.classic_center[wg.e.ABS_HAT1X], 0)

    def test_quitarlo_suelta_todo(self):
        p = self.enchufar()
        ext = bytearray(REPOSO_CLASSIC)
        ext[5] &= ~0x40
        self.pulsar(con_classic(ext))
        self.pulsar(estado(False))
        self.assertNotIn(wg.CLASSIC, p.extras)
        self.assertEqual(self.gamepad.botones, set())
        self.assertEqual(self.mando.escritos[-1], wp.MODO_BOTONES)

    def test_modo_mouse_con_el_classic(self):
        self.enchufar()
        ext = bytearray(REPOSO_CLASSIC)
        ext[4] &= ~(0x04 | 0x10)  # + y −
        self.pulsar(con_classic(ext), con_classic(REPOSO_CLASSIC))
        self.assertIsNotNone(self.bridge.mouse_owner)
        self.enviados.clear()
        ext = bytearray(REPOSO_CLASSIC)
        ext[5] &= ~0x40  # b hace de A del Wiimote: clic
        self.pulsar(con_classic(ext))
        self.assertIn(("mouse", 0x0002, 0), self.enviados)

    def test_error_al_leer_el_id_reintenta(self):
        p = self.conectar()
        self.pulsar(estado(True), id_leido((0,) * 6, error=0x07))
        self.assertEqual(p.extras, {})
        antes = len(self.mando.escritos)
        self.pulsar(estado(True))
        self.assertEqual(self.mando.escritos[antes:antes + 3], list(ww.ACTIVAR_EXTENSION))


REPOSO_NUNCHUK = bytes((0x80, 0x80, 0x80, 0x80, 0x80, 0x03))  # stick al centro, C y Z sueltos


class Nunchuk(Base):
    def enchufar(self, primer=REPOSO_NUNCHUK):
        p = self.conectar()
        salida = io.StringIO()
        self.mando.reportes.extend((estado(True), id_leido((0, 0, 0xA4, 0x20, 0, 0)), con_classic(primer)))
        with contextlib.redirect_stdout(salida):
            p.leer()
        self.assertIn("Nunchuk conectado", salida.getvalue())
        self.assertIn(wg.NUNCHUK, p.extras)
        return p

    def test_decodificar(self):
        self.assertEqual(ww.nunchuk(REPOSO_NUNCHUK), (set(), (0, 0)))
        self.assertEqual(ww.nunchuk(bytes((0xFF, 0x00, 0, 0, 0, 0x00))), ({"C", "Z"}, (127, -128)))
        self.assertEqual(ww.nunchuk(bytes((0x80, 0x80, 0, 0, 0, 0x01)))[0], {"C"})

    def test_stick_mueve_el_izquierdo(self):
        self.enchufar()
        ext = bytearray(REPOSO_NUNCHUK)
        ext[0], ext[1] = 0xFF, 0xFF  # derecha y arriba del todo
        self.pulsar(con_classic(ext))
        x, y = self.gamepad.estado["l"]
        self.assertGreater(x, 30000)
        self.assertGreater(y, 30000)  # XInput: arriba es positivo
        self.pulsar(con_classic(REPOSO_NUNCHUK))
        self.assertEqual(self.gamepad.estado["l"], (0, 0))

    def test_c_y_z(self):
        self.enchufar()
        ext = bytearray(REPOSO_NUNCHUK)
        ext[5] = 0x00  # C (LB en el recomendado) y Z (LT)
        self.pulsar(con_classic(ext))
        self.assertEqual(self.gamepad.botones, {"LEFT_SHOULDER"})
        self.assertEqual(self.gamepad.estado["lt"], 255)
        self.pulsar(con_classic(REPOSO_NUNCHUK))
        self.assertEqual(self.gamepad.botones, set())
        self.assertEqual(self.gamepad.estado["lt"], 0)

    def test_reposo_movido_al_enchufarlo_no_se_toma_como_centro(self):
        movido = bytearray(REPOSO_NUNCHUK)
        movido[0] = 0xFF
        p = self.enchufar(bytes(movido))
        self.assertEqual(p.nunchuk_center, (0, 0))
        ligero = self.enchufar_otra_vez(p, 0x85)
        self.assertEqual(ligero.nunchuk_center, (5, 0))

    def enchufar_otra_vez(self, p, x):
        ext = bytearray(REPOSO_NUNCHUK)
        ext[0] = x
        with contextlib.redirect_stdout(io.StringIO()):
            self.mando.reportes.extend((estado(False), estado(True), id_leido((0, 0, 0xA4, 0x20, 0, 0)),
                                        con_classic(ext)))
            p.leer()
        return p

    def test_quitarlo_suelta_todo(self):
        p = self.enchufar()
        ext = bytearray(REPOSO_NUNCHUK)
        ext[0], ext[5] = 0xFF, 0x01  # stick a la derecha y C apretado
        self.pulsar(con_classic(ext))
        salida = io.StringIO()
        self.mando.reportes.append(estado(False))
        with contextlib.redirect_stdout(salida):
            p.leer()
            self.assertNotIn("Nunchuk desconectado", salida.getvalue())  # espera, como en Linux
            p.tick(time.monotonic() + wg.UNPLUG_GRACE + 0.1)
        self.assertIn("Nunchuk desconectado", salida.getvalue())
        self.assertNotIn(wg.NUNCHUK, p.extras)
        self.assertEqual(self.gamepad.botones, set())
        self.assertEqual(self.gamepad.estado["l"], (0, 0))
        self.assertEqual(self.mando.escritos[-1], wp.MODO_BOTONES)

    def test_falso_contacto_sin_avisos(self):
        p = self.enchufar()
        avisos = []
        self.bridge.notify = lambda evento, *a, **k: avisos.append(evento)
        salida = io.StringIO()
        self.mando.reportes.extend((estado(False), estado(True), id_leido((0, 0, 0xA4, 0x20, 0, 0)),
                                    con_classic(REPOSO_NUNCHUK)))
        with contextlib.redirect_stdout(salida):
            p.leer()
            p.tick(time.monotonic() + wg.UNPLUG_GRACE + 0.1)
        self.assertIn(wg.NUNCHUK, p.extras)
        self.assertIn("se soltó un instante", salida.getvalue())
        self.assertNotIn("desconectado", salida.getvalue())
        self.assertEqual(avisos, [])

    def test_modo_mouse_con_el_stick(self):
        self.enchufar()
        self.pulsar(MAS_MENOS, SOLTAR)  # + y − activan el modo mouse
        self.assertIsNotNone(self.bridge.mouse_owner)
        ext = bytearray(REPOSO_NUNCHUK)
        ext[0] = 0xFF
        self.pulsar(con_classic(ext))
        self.assertGreater(self.bridge.players[RUTA].mouse_stick[0], 0.5)


class SinEvdev(unittest.TestCase):
    def test_se_importa_sin_evdev_ni_fcntl(self):
        codigo = ("import sys; sys.modules['evdev'] = sys.modules['fcntl'] = None; sys.path.insert(0, '.'); "
                  "import wii_windows, wii_gamepad; assert wii_gamepad.UInput is None; print('ok')")
        r = subprocess.run([sys.executable, "-c", codigo], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "ok", r.stderr)

    def test_los_codigos_coinciden_con_evdev(self):
        import wii_ecodes
        try:
            from evdev import ecodes
        except ImportError:
            self.skipTest("evdev solo existe en Linux")
        for nombre, valor in vars(wii_ecodes.e).items():
            if nombre.isupper():
                self.assertEqual(valor, getattr(ecodes, nombre), nombre)


class ProcesoFalso:
    """Hace de la ventana del teclado: guarda los estados que le manda el puente."""

    def __init__(self):
        self.stdin = io.BytesIO()
        self.stdin.close = lambda: None

    def poll(self):
        return None

    def wait(self, timeout=None):
        return 0

    def estados(self):
        import json
        return [json.loads(linea) for linea in self.stdin.getvalue().splitlines()]


class Teclado(Base):
    """El teclado en pantalla de Linux en Windows: la cruceta elige, A escribe en Unicode."""

    def setUp(self):
        super().setUp()
        self.proceso = ProcesoFalso()
        kb = self.bridge.kb
        kb._spawn = lambda _flag: self.proceso
        kb._hay_qt = lambda: True
        self.conectar()
        self.pulsar(MAS_MENOS, SOLTAR)  # modo mouse
        self.pulsar(botones(0, 0x01), SOLTAR)  # 2 = teclado
        self.enviados.clear()

    def escrito(self):
        return "".join(chr(c) for tipo, c, flags in self.enviados
                       if tipo == "unicode" and not flags & ww.KEYEVENTF_KEYUP)

    def test_2_lo_abre_en_su_ventana(self):
        self.assertTrue(self.bridge.kb.visible)
        self.assertTrue(self.proceso.estados()[-1]["show"])

    def test_cruceta_elige_y_a_escribe_sin_mover_el_mouse(self):
        self.pulsar(DERECHA, SOLTAR, A, SOLTAR)  # fila de qwerty: q -> w
        self.assertEqual(self.escrito(), "w")
        self.assertFalse([ev for ev in self.enviados if ev[0] == "mover"])
        self.assertEqual(self.proceso.estados()[-1]["col"], 1)

    def test_tecla_muerta_junta_el_acento(self):
        kb = self.bridge.kb
        for accion in ("dead:dead_acute", "a", "dead:dead_acute", "x", "dead:dead_diaeresis", "u"):
            kb.activate(accion)
        self.assertEqual(self.escrito(), "á´xü")

    def test_mayusculas_y_enie(self):
        kb = self.bridge.kb
        kb.activate("shift")
        kb.activate("ñ")
        kb.activate("ñ")
        self.assertEqual(self.escrito(), "Ññ")

    def test_borrar_y_enter_son_teclas_de_windows(self):
        self.bridge.kb.activate("backspace")
        self.bridge.kb.activate("enter")
        self.assertEqual([vk for tipo, vk, flags in self.enviados if tipo == "tecla" and not flags & 2], [0x08, 0x0D])

    def test_c_lo_cierra(self):
        self.bridge.kb.activate("hide")
        self.assertFalse(self.bridge.kb.visible)
        self.assertFalse(self.proceso.estados()[-1]["show"])

    def test_sin_pyside_abre_el_de_windows(self):
        kb = self.bridge.kb
        kb.hide()
        kb.sin_ventana, abiertos = True, []
        kb._abrir_osk = lambda: abiertos.append(True)
        kb.show()
        self.assertEqual((abiertos, kb.visible), ([True], False))


class Avisos(Base):
    def test_sonido_y_notificacion_al_conectar(self):
        sonidos, notas = [], []
        ww.sonar, original = (lambda nombre: sonidos.append(nombre)), ww.sonar
        try:
            self.bridge.al_notificar = lambda *aviso: notas.append(aviso)
            self.conectar()
        finally:
            ww.sonar = original
        self.assertEqual(sonidos, ["maximize_006.ogg"])
        self.assertEqual(notas, [("Jugador 1 conectado", "Mando virtual 1", "normal")])

    def test_sin_notificacion_si_esta_apagada(self):
        notas = []
        self.bridge.al_notificar = lambda *aviso: notas.append(aviso)
        self.bridge.notify("mouse", "modo mouse")  # apagada por defecto
        self.assertEqual(notas, [])

    def test_los_sonidos_incluidos_tienen_su_wav(self):
        for ogg in (ROOT / "sonidos").glob("*.ogg"):
            self.assertIsNotNone(ww.ruta_sonido(ogg.name), ogg.name)
        sonados = []
        self.assertTrue(ww.sonar("bong_001.ogg", reproducir=sonados.append))
        self.assertEqual(sonados[0].name, "bong_001.wav")
        self.assertFalse(ww.sonar(""))


class SendInput(unittest.TestCase):
    @unittest.skipUnless(ctypes.sizeof(ctypes.c_void_p) == 8, "tamaños de 64 bits")
    def test_input_mide_lo_mismo_que_en_windows(self):
        self.assertEqual(ctypes.sizeof(ww.Input), 40)
        self.assertEqual(ctypes.sizeof(ww.MouseInput), 32)
        self.assertEqual(ctypes.sizeof(ww.KeybdInput), 24)

    def test_a_inputs(self):
        arreglo = ww.a_inputs([("mover", 3, -2), ("mouse", ww.MOUSEEVENTF_WHEEL, 120), ("tecla", 0x41, 2)])
        self.assertEqual((arreglo[0].type, arreglo[0].u.mi.dx, arreglo[0].u.mi.dy), (0, 3, -2))
        self.assertEqual((arreglo[1].u.mi.dwFlags, arreglo[1].u.mi.mouseData), (0x0800, 120))
        self.assertEqual((arreglo[2].type, arreglo[2].u.ki.wVk, arreglo[2].u.ki.dwFlags), (1, 0x41, 2))
        arreglo = ww.a_inputs([("unicode", ord("ñ"), ww.KEYEVENTF_UNICODE)])
        self.assertEqual((arreglo[0].type, arreglo[0].u.ki.wVk, arreglo[0].u.ki.wScan), (1, 0, ord("ñ")))

    def test_todas_las_teclas_de_las_acciones_tienen_tecla_de_windows(self):
        codigos = {c for teclas, _ in wg.MOUSE_ACTIONS.values() for c in teclas}
        self.assertEqual(codigos - set(ww.VK) - set(ww.CLICS), set())


if __name__ == "__main__":
    unittest.main(buffer=True)
