#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Prueba el reemparejado de Linux con un bluetoothctl falso, sin Wiimote ni Bluetooth.
No demuestra que BlueZ acepte el PIN: eso solo se ve con un Wiimote de verdad.

    python3 tests/test_pair.py
"""
import io
import queue
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import wii_pair as wp  # noqa: E402

wp.LOG = None  # las pruebas no escriben en el log del usuario

MANDO = "D8:6B:F7:EC:72:19"
OTRO = "41:42:A8:62:D2:84"
P = "\x1b[0;94m[bluetoothctl]> \x1b[0m"


class Salida(io.TextIOBase):
    """El stdout de un proceso: líneas que se van poniendo mientras alguien las lee."""

    def __init__(self):
        self.q = queue.Queue()

    def put(self, line):
        self.q.put(line + "\n")

    def end(self):
        self.q.put(None)

    def __iter__(self):
        while (line := self.q.get()) is not None:
            yield line


class Entrada(io.TextIOBase):
    def __init__(self, ctl):
        self.ctl, self.buf = ctl, ""

    def write(self, text):
        self.buf += text
        while "\n" in self.buf:
            cmd, self.buf = self.buf.split("\n", 1)
            self.ctl.order(cmd)
        return len(text)

    def flush(self):
        pass


class Bluetoothctl:
    """Responde como bluetoothctl. respuestas: orden -> líneas a sacar."""

    def __init__(self, respuestas):
        self.respuestas = respuestas
        self.orders = []
        self.stdout = Salida()
        self.stdin = Entrada(self)

    def order(self, cmd):
        self.orders.append(cmd)
        for line in self.respuestas.get(cmd, []):
            self.stdout.put(line)
        if cmd == "quit":
            self.stdout.end()

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.stdout.end()


def bien(mac=MANDO, sin_nombre=False):
    scan = [f"[\x1b[0;92mNEW\x1b[0m] Device {OTRO} HAVIT SQ133BT",
            f"[\x1b[0;93mCHG\x1b[0m] Device {OTRO} Connected: yes"]
    scan += ([f"[NEW] Device {mac} {mac.replace(':', '-')}", f"[CHG] Device {mac} Class: 0x00002504"]
             if sin_nombre else [f"{P}[\x1b[0;92mNEW\x1b[0m] Device {mac} Nintendo RVL-CNT-01"])
    return {
        f"remove {mac}": [f"[\x1b[0;91mDEL\x1b[0m] Device {mac} Nintendo RVL-CNT-01", "Device has been removed"],
        "scan on": ["Discovery started"] + scan,
        f"pair {mac}": [f"Attempting to pair with {mac}", f"[CHG] Device {mac} Paired: yes", "Pairing successful"],
        f"trust {mac}": [f"Changing {mac} trust succeeded"],
        f"info {mac}": [f"Device {mac} (public)", "\tPaired: yes",
                        "\tUUID: Human Interface Device... (00001124-0000-1000-8000-00805f9b34fb)"],
        f"connect {mac}": [f"Attempting to connect to {mac}", "Connection successful"],
    }


def correr(respuestas, mac=None, **kw):
    fake = Bluetoothctl(respuestas)
    textos = []
    ok, info = wp.pair(mac, status=textos.append, spawn=lambda: fake, **kw)
    return ok, info, fake.orders, textos


class Limpiar(unittest.TestCase):
    def test_quita_colores_y_prompt(self):
        self.assertEqual(wp.clean(f"{P}[\x1b[0;92mNEW\x1b[0m] Device {MANDO} X"), f"[NEW] Device {MANDO} X")
        self.assertEqual(wp.clean("\x1b[0;94m[Nintendo RVL-CNT-01]> \x1b[0mscan on"), "scan on")

    def test_reconoce_wiimotes(self):
        self.assertEqual(wp.wiimote_in(f"[NEW] Device {MANDO} Nintendo RVL-CNT-01-TR"), MANDO)
        self.assertEqual(wp.wiimote_in(f"[CHG] Device {MANDO} Class: 0x00002504"), MANDO)
        self.assertIsNone(wp.wiimote_in(f"[NEW] Device {OTRO} HAVIT SQ133BT"))
        self.assertIsNone(wp.wiimote_in(f"[NEW] Device {OTRO} Nintendo RVL-CNT-01", MANDO))
        self.assertEqual(wp.wiimote_in(f"[NEW] Device {MANDO.lower()} ?", MANDO), MANDO)


class Emparejar(unittest.TestCase):
    def test_reemparejar(self):
        ok, info, orders, textos = correr(bien(), MANDO)
        self.assertTrue(ok, info)
        self.assertEqual(info, MANDO)
        hechas = [o for o in orders if o.split()[0] in ("remove", "pair", "trust", "connect")]
        self.assertIn(f"info {MANDO}", orders)
        self.assertEqual(hechas, [f"remove {MANDO}", f"pair {MANDO}", f"trust {MANDO}", f"connect {MANDO}"])
        self.assertIn(wp.SYNC_HINT, textos)
        self.assertEqual(orders[-1], "quit")

    def test_nuevo_sin_nombre(self):
        ok, info, orders, _ = correr(bien(sin_nombre=True))
        self.assertTrue(ok, info)
        self.assertNotIn(f"remove {MANDO}", orders)
        self.assertNotIn(f"pair {OTRO}", orders)

    def test_otro_aparato_no_cuenta_como_conectado(self):
        r = bien()
        r[f"connect {MANDO}"] = [f"[CHG] Device {OTRO} Connected: yes", "Failed to connect: org.bluez.Error.Failed"]
        ok, info, _, _ = correr(r, MANDO)
        self.assertFalse(ok)
        self.assertIn("1+2", info)

    def test_sin_hid_no_dice_que_basta_1_2(self):
        """Lo que pasó de verdad: se empareja, pero el Wiimote se apaga antes de dar su HID."""
        r = bien()
        r[f"info {MANDO}"] = [f"Device {MANDO} (public)", "\tPaired: yes",
                              f"[CHG] Device {OTRO} UUIDs: 00001124-0000-1000-8000-00805f9b34fb"]
        r[f"connect {MANDO}"] = ["Failed to connect: org.bluez.Error.Failed br-connection-profile-unavailable"]
        ok, info, orders, _ = correr(r, MANDO, services_time=0.2)
        self.assertFalse(ok)
        self.assertIn("SYNC", info)
        self.assertEqual(orders.count(f"connect {MANDO}"), 3)

    def test_rechazado_explica_sync(self):
        r = bien()
        r[f"pair {MANDO}"] = ["Failed to pair: org.bluez.Error.AuthenticationRejected"]
        ok, info, _, _ = correr(r, MANDO)
        self.assertFalse(ok)
        self.assertIn("SYNC", info)
        self.assertNotIn("org.bluez", info)

    def test_ya_conectado(self):
        r = bien()
        r[f"connect {MANDO}"] = ["Failed to connect: org.bluez.Error.AlreadyConnected"]
        self.assertTrue(correr(r, MANDO)[0])

    def test_no_aparece(self):
        r = bien()
        r["scan on"] = ["Discovery started", f"[NEW] Device {OTRO} HAVIT SQ133BT"]
        ok, info, orders, _ = correr(r, MANDO, search_time=0.5)
        self.assertFalse(ok)
        self.assertIn("SYNC", info)
        self.assertFalse(any(o.startswith("pair") for o in orders))

    def test_reintenta_el_pair(self):
        r = bien()
        intentos = []

        def pair():
            intentos.append(1)
            return (["Failed to pair: org.bluez.Error.AuthenticationTimeout"] if len(intentos) == 1
                    else ["Pairing successful"])

        class Lista(list):
            def __iter__(self):
                return iter(pair())
        r[f"pair {MANDO}"] = Lista()
        ok, info, _, _ = correr(r, MANDO)
        self.assertTrue(ok, info)
        self.assertEqual(len(intentos), 2)

    def test_cancelar(self):
        r = bien()
        r["scan on"] = ["Discovery started"]
        cancel = threading.Event()
        threading.Timer(0.3, cancel.set).start()
        ok, info, orders, _ = correr(r, MANDO, cancel=cancel)
        self.assertFalse(ok)
        self.assertEqual(info, "Cancelado")
        self.assertEqual(orders[-1], "quit")

    def test_sin_bluetoothctl(self):
        def falta():
            raise FileNotFoundError("bluetoothctl")
        ok, info = wp.pair(MANDO, status=lambda _s: None, spawn=falta)
        self.assertFalse(ok)
        self.assertIn("BlueZ", info)


class Adaptador(unittest.TestCase):
    def run_con(self, salidas):
        """run falso: cmd[0] (o 'cmd[0] cmd[1]') -> (código, texto)."""
        hechas = []

        def run(cmd, timeout=6):
            hechas.append(cmd)
            for clave in (" ".join(cmd[:3]), " ".join(cmd[:2]), cmd[0]):
                if clave in salidas:
                    v = salidas[clave]
                    return v(hechas) if callable(v) else v
            return 0, ""
        return run, hechas

    BIEN = {"rfkill list": (0, "2: hci0: Bluetooth\n\tSoft blocked: no\n\tHard blocked: no\n"),
            "systemctl is-active": (0, "active\n"),
            "bluetoothctl show": (0, "Controller 14:61:A4:47:2A:1C (public)\n\tPowered: yes\n")}

    def test_ok(self):
        run, _ = self.run_con(self.BIEN)
        self.assertEqual(wp.adapter_status(run), wp.OK)

    def test_apagado_y_encender(self):
        estado = {"on": False}
        salidas = dict(self.BIEN)
        salidas["bluetoothctl show"] = lambda _h: (0, "Controller X\n\tPowered: " + ("yes" if estado["on"] else "no"))
        salidas["bluetoothctl power on"] = lambda _h: (estado.update(on=True), (0, "Changing power on succeeded"))[1]
        run, hechas = self.run_con(salidas)
        self.assertEqual(wp.adapter_status(run), wp.APAGADO)
        self.assertEqual(wp.turn_on(run=run, sleep=lambda _s: None), (True, ""))
        self.assertIn(["bluetoothctl", "power", "on"], hechas)

    def test_bloqueado_usa_rfkill(self):
        estado = {"bloq": True}
        salidas = dict(self.BIEN)
        salidas["rfkill list"] = lambda _h: (0, f"Soft blocked: {'yes' if estado['bloq'] else 'no'}")
        salidas["rfkill unblock"] = lambda _h: (estado.update(bloq=False), (0, ""))[1]
        run, hechas = self.run_con(salidas)
        self.assertEqual(wp.adapter_status(run), wp.BLOQUEADO)
        self.assertTrue(wp.turn_on(run=run, sleep=lambda _s: None)[0])
        self.assertIn(["rfkill", "unblock", "bluetooth"], hechas)

    def test_bloqueo_fisico_no_se_puede(self):
        salidas = dict(self.BIEN)
        salidas["rfkill list"] = (0, "Soft blocked: no\n\tHard blocked: yes")
        run, hechas = self.run_con(salidas)
        self.assertEqual(wp.adapter_status(run), wp.BLOQUEO_FISICO)
        ok, why = wp.turn_on(run=run, sleep=lambda _s: None)
        self.assertFalse(ok)
        self.assertIn("Fn", why)

    def test_sin_servicio_pide_pkexec(self):
        estado = {"activo": False}
        salidas = dict(self.BIEN)
        salidas["systemctl is-active"] = lambda _h: (0, "active") if estado["activo"] else (3, "inactive\n")
        salidas["pkexec"] = lambda _h: (estado.update(activo=True), (0, ""))[1]
        run, hechas = self.run_con(salidas)
        self.assertEqual(wp.adapter_status(run), wp.SIN_SERVICIO)
        self.assertTrue(wp.turn_on(run=run, sleep=lambda _s: None)[0])
        self.assertEqual(hechas[[c[0] for c in hechas].index("pkexec")][:3], ["pkexec", "systemctl", "enable"])


if __name__ == "__main__":
    unittest.main()
