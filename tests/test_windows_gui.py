#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Prueba la ventana de Windows (wii_windows_gui.py) sin Windows: lo que guarda en config.json,
los mandos que muestra y el registro. Si no está PySide6, se salta.

    python3 tests/test_windows_gui.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
try:
    from PySide6.QtWidgets import QApplication
    import wii_windows_gui as gui
except ImportError:
    gui = None
import wii_gamepad as wg  # noqa: E402


class MotorFalso(gui.Motor if gui else object):
    def __init__(self, config):
        super().__init__(config)
        self.lista, self.buscando, self.olvidados = [], False, 0

    def arrancar(self):
        pass

    def jugadores(self):
        return self.lista

    def emparejar(self):
        self.buscando = True

    def emparejando(self):
        return self.buscando

    def olvidar(self):
        self.olvidados += 1


@unittest.skipIf(gui is None, "falta PySide6")
class Ventana(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Path(self.tmp.name) / "config.json"
        self.motor = MotorFalso(self.config)
        self.app = gui.App(self.motor, self.config)
        self.avisos = []
        self.app.toast.connect(self.avisos.append)

    def tearDown(self):
        self.tmp.cleanup()

    def guardado(self):
        return wg.load_config(self.config)

    def test_cambiar_un_boton_lo_guarda(self):
        self.app.editProfile = wg.RECOMMENDED
        self.app.setButton("A", "B")
        self.assertEqual(self.guardado()["profiles"][wg.RECOMMENDED]["buttons"]["A"], "B")
        fila = next(r for s in self.app.buttonSections for r in s["rows"] if r["source"] == "A")
        self.assertEqual(fila["target"], "B")

    def test_destino_desconocido_no_se_guarda(self):
        antes = self.guardado()["profiles"][self.app.editProfile]["buttons"]["A"]
        self.app.setButton("A", "inventado")
        self.assertEqual(self.guardado()["profiles"][self.app.editProfile]["buttons"]["A"], antes)

    def test_secciones_incluyen_nunchuk_y_classic(self):
        titulos = [s["title"] for s in self.app.buttonSections]
        self.assertEqual(titulos, ["Wiimote", "Nunchuk", "Classic Controller"])
        self.assertEqual([r["source"] for r in self.app.buttonSections[1]["rows"]], ["C", "Z"])

    def test_perfil_en_uso(self):
        self.app.activeProfile = "Rocket League"
        self.assertEqual(self.guardado()["active"], "Rocket League")
        self.app.activeProfile = "No existe"
        self.assertEqual(self.guardado()["active"], "Rocket League")

    def test_nuevo_perfil_copia_el_que_se_edita(self):
        self.app.editProfile = "Geometry Dash"
        self.assertEqual(self.app.newProfile("  "), "Escribe un nombre")
        self.assertEqual(self.app.newProfile("Geometry Dash"), "Ya hay un perfil con ese nombre")
        self.assertEqual(self.app.newProfile("Mi juego"), "")
        cfg = self.guardado()
        self.assertEqual(cfg["profiles"]["Mi juego"], cfg["profiles"]["Geometry Dash"])
        self.assertEqual(self.app.editProfile, "Mi juego")

    def test_borrar_el_perfil_en_uso(self):
        self.app.activeProfile = "Roblox"
        self.app.deleteProfile("Roblox")
        cfg = self.guardado()
        self.assertNotIn("Roblox", cfg["profiles"])
        self.assertIn(cfg["active"], cfg["profiles"])

    def test_no_se_borra_el_ultimo_perfil(self):
        for nombre in list(self.app.profiles)[1:]:
            self.app.deleteProfile(nombre)
        unico = self.app.profiles[0]
        self.app.deleteProfile(unico)
        self.assertEqual(self.app.profiles, [unico])

    def test_sticks(self):
        self.app.setStick("nunchuk_stick", "right")
        p = self.guardado()["profiles"][self.app.editProfile]
        self.assertEqual(p["nunchuk_stick"], "right")
        self.app.setStick("nunchuk_stick", "gyro")  # no es un destino de stick
        self.assertEqual(self.guardado()["profiles"][self.app.editProfile]["nunchuk_stick"], "right")

    def test_modo_mouse(self):
        self.app.mouseCombo = "1+2"
        self.app.mouseMove = "dpad"
        self.app.mouseSpeed = 1.75
        self.app.setMouseButton("A", "right")
        cfg = self.guardado()
        self.assertEqual(cfg["mouse_combo"], "1+2")
        self.assertEqual(cfg["mouse"]["move"], "dpad")
        self.assertEqual(cfg["mouse"]["speed"], 1.75)
        self.assertEqual(cfg["mouse"]["buttons"]["A"], "right")
        self.assertNotIn("gyro", [o["id"] for o in self.app.mouseMoveOptions])  # sin Motion Plus en Windows

    def test_vibracion(self):
        self.app.rumble = False
        self.assertFalse(self.guardado()["rumble"])

    def test_mandos_y_emparejar(self):
        cambios = []
        self.app.playersChanged.connect(lambda: cambios.append(1))
        self.motor.lista = [{"number": 1, "name": "Jugador 1", "profile": "X", "battery": 50,
                             "nunchuk": True, "classic": False, "mouse": False}]
        self.app._sondear()
        self.assertEqual(self.app.players[0]["number"], 1)
        self.assertEqual(len(cambios), 1)
        self.app._sondear()
        self.assertEqual(len(cambios), 1)  # sin cambios no avisa
        self.app.pair()
        self.assertTrue(self.app.pairing)
        self.app.forget()
        self.assertEqual(self.motor.olvidados, 1)

    def test_registro_desde_otro_hilo(self):
        import threading
        flujo = gui.FlujoVentana(None, self.app._cola, self.app._cerrojo)
        hilo = threading.Thread(target=lambda: flujo.write("hola desde el puente\n"))
        hilo.start()
        hilo.join()
        self.app._sondear()
        self.assertIn("hola desde el puente", self.app.log)

    def test_el_qml_carga(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlApplicationEngine
        engine = QQmlApplicationEngine()
        errores = []
        engine.warnings.connect(lambda ws: errores.extend(w.toString() for w in ws))
        engine.rootContext().setContextProperty("app", self.app)
        engine.load(QUrl.fromLocalFile(str(gui.QML)))
        self.assertTrue(engine.rootObjects(), errores)
        self.assertEqual(errores, [])


if __name__ == "__main__":
    unittest.main()
