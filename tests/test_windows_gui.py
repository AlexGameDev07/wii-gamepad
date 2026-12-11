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
import time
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

    def spot(self, src):
        return next(sp for sp in self.app.padMap["spots"] if sp["src"] == src)

    def test_cambiar_un_boton_lo_guarda(self):
        self.app.editProfile = wg.RECOMMENDED
        self.app.setSpot("A", "B")
        self.assertEqual(self.guardado()["profiles"][wg.RECOMMENDED]["buttons"]["A"], "B")
        self.assertEqual((self.spot("A")["value"], self.spot("A")["face"]), ("B", "B"))

    def test_destino_desconocido_no_se_guarda(self):
        antes = self.guardado()["profiles"][self.app.editProfile]["buttons"]["A"]
        self.app.setSpot("A", "inventado")
        self.app.setSpot("nunchuk_stick", "B")  # un botón no es destino de stick
        p = self.guardado()["profiles"][self.app.editProfile]
        self.assertEqual(p["buttons"]["A"], antes)
        self.assertNotEqual(p["nunchuk_stick"], "B")

    def test_mapa_como_en_linux(self):
        import wii_layouts as wl
        self.assertEqual([sp["src"] for sp in self.app.padMap["spots"]], [s.src for s in wl.WIIMOTE_LAYOUT.spots])
        self.app.padKey = "classic"
        self.assertEqual(self.app.padMap["key"], "classic")
        self.assertIn("cZL", [sp["src"] for sp in self.app.padMap["spots"]])
        self.app.padKey = "inventado"
        self.assertEqual(self.app.padKey, "classic")

    def test_sticks(self):
        self.app.setSpot("nunchuk_stick", "right")
        self.assertEqual(self.guardado()["profiles"][self.app.editProfile]["nunchuk_stick"], "right")
        self.assertEqual(self.spot("nunchuk_stick")["text"], wg.STICK_TARGETS["right"])
        self.app.deadzone = 0.9  # se limita a 0,4
        self.assertEqual(self.guardado()["profiles"][self.app.editProfile]["deadzone"], 0.4)

    def test_duplicar_renombrar_restaurar(self):
        self.app.editProfile = "Geometry Dash"
        self.app.setSpot("A", "Y")
        self.assertEqual(self.app.duplicateProfile("Copia"), "")
        self.assertEqual(self.guardado()["profiles"]["Copia"]["buttons"]["A"], "Y")
        self.app.activeProfile = "Copia"
        self.assertEqual(self.app.renameProfile("Roblox"), "Ya hay un perfil con ese nombre")
        self.assertEqual(self.app.renameProfile("Mío"), "")
        cfg = self.guardado()
        self.assertNotIn("Copia", cfg["profiles"])
        self.assertEqual((cfg["active"], self.app.editProfile), ("Mío", "Mío"))
        self.app.editProfile = "Geometry Dash"
        self.app.resetProfile()
        self.assertEqual(self.guardado()["profiles"]["Geometry Dash"],
                         wg.default_config()["profiles"]["Geometry Dash"])

    def test_asistente(self):
        import types
        puente = types.SimpleNamespace(aprendidos=[], aprender=False)
        self.motor.bridge = puente
        self.assertFalse(self.app.learnStart())  # sin Wiimotes no hay a quién escuchar
        self.app._players = [{"number": 1, "name": "Jugador 1", "profile": self.app.editProfile}]
        self.assertTrue(self.app.learnStart())
        self.assertTrue(puente.aprender)
        puente.aprendidos.append("2")
        self.assertEqual(self.app.learnTake(), ["2"])
        self.assertEqual(self.app.learnTake(), [])
        self.assertFalse(self.app.learnAssign("left", "2")["ok"])  # un botón para un stick
        self.assertEqual(self.app.learnAssign("A", "2"), {"ok": True, "text": "«2» del Wiimote"})
        botones = self.guardado()["profiles"][self.app.editProfile]["buttons"]
        self.assertEqual((botones["2"], botones["A"]), ("A", "none"))
        self.app.learnUndo()
        self.assertFalse(puente.aprender)
        self.assertEqual(self.guardado()["profiles"][self.app.editProfile]["buttons"]["A"], "A")

    def test_perfil_en_uso(self):
        self.app.activeProfile = "Rocket League"
        self.assertEqual(self.guardado()["active"], "Rocket League")
        self.app.activeProfile = "No existe"
        self.assertEqual(self.guardado()["active"], "Rocket League")

    def test_nuevo_perfil_con_el_layout_recomendado(self):
        self.app.editProfile = "Geometry Dash"
        self.assertEqual(self.app.newProfile("  "), "Escribe un nombre")
        self.assertEqual(self.app.newProfile("Geometry Dash"), "Ya hay un perfil con ese nombre")
        self.assertEqual(self.app.newProfile("Mi juego"), "")
        self.assertEqual(self.guardado()["profiles"]["Mi juego"], wg.new_profile())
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

    def test_modo_mouse(self):
        self.app.mouseCombo = "1+2"
        self.app.mouseMove = "dpad"
        self.app.mouseSpeed = 1.75
        self.app.setMouseSpot("A", "right")
        cfg = self.guardado()
        self.assertEqual(cfg["mouse_combo"], "1+2")
        self.assertEqual(cfg["mouse"]["move"], "dpad")
        self.assertEqual(cfg["mouse"]["speed"], 1.75)
        self.assertEqual(cfg["mouse"]["buttons"]["A"], "right")
        self.assertNotIn("gyro", [o["id"] for o in self.app.mouseMoveOptions])  # sin Motion Plus en Windows

    def test_modo_mouse_dibujado_y_combinaciones(self):
        self.app.mousePad = "classic"
        self.app.setMouseSpot("cB", "left")  # b del Classic es la A del Wiimote
        self.assertEqual(self.guardado()["mouse"]["buttons"]["A"], "left")
        spots = {sp["src"]: sp for sp in self.app.mouseMap["spots"]}
        self.assertFalse(spots["cX"]["chip"])  # x no se usa en el modo mouse
        self.app.mousePad = "wiimote"
        self.assertEqual(self.app.mouseMap["key"], "mouse-wiimote")
        self.app.setMouseSpot("nunchuk_stick", "gyro")  # no existe en este mando ni en Windows
        n = len(self.guardado()["mouse"]["combos"])
        self.assertIn("botones", self.app.addCombo(["A"], "copy"))
        self.assertEqual(self.app.addCombo(["A", "Down"], "copy"), "")
        self.assertEqual(len(self.guardado()["mouse"]["combos"]), n + 1)
        self.app.removeCombo(n)
        self.assertEqual(len(self.guardado()["mouse"]["combos"]), n)
        self.app.restoreMouse()
        self.assertEqual(self.guardado()["mouse"]["buttons"], wg.MOUSE_DEFAULTS["buttons"])

    def test_nombre_y_perfil_de_un_wiimote(self):
        self.app.setDevice("D8:6B:F7:EC:72:19", "  Wiimote rojo ", "Roblox")
        self.assertEqual(self.guardado()["devices"]["D8:6B:F7:EC:72:19"], {"name": "Wiimote rojo", "profile": "Roblox"})
        self.app.setDevice("D8:6B:F7:EC:72:19", "", "")
        self.assertNotIn("D8:6B:F7:EC:72:19", self.guardado()["devices"])

    def test_tutoriales(self):
        intro = self.app.tourSteps("intro")
        self.assertEqual([p["page"] for p in intro if p["page"] >= 0], [0, 1, 2, 3, 4])
        self.assertTrue(self.app.tourPending("intro"))
        self.app.tourDone("intro")
        self.assertFalse(self.app.tourPending("intro"))
        self.assertEqual(self.guardado()["ui"]["tours"], ["intro"])
        texto = " ".join(p["text"] for p in self.app.tourSteps("mouse"))
        self.assertIn("+ y −", texto)  # cómo salir, con la combinación que tenga
        self.assertIn("teclado", texto)  # el 2 abre el teclado de entrada
        self.app.tours_automaticos = False
        self.assertFalse(self.app.tourPending("mouse"))

    def test_actualizaciones(self):
        from unittest import mock
        info = {"version": "99.0", "notes": "", "url": "https://github.com/x", "tarball": "t",
                "assets": {"WiiGamepad-99.0-instalador.exe": {"url": "u", "size": 1}}}
        with mock.patch.object(gui.wu, "latest", return_value=info):
            self.app.checkUpdates(True)
            self.esperar(lambda: not self.app.updateBusy)
        self.assertEqual(self.app.updateVersion, "99.0")
        self.assertFalse(self.app.updateInstallable)  # desde el código: no es la copia instalada
        abiertas = []
        self.app.openUrl = abiertas.append
        self.app.installUpdate()
        self.assertEqual(abiertas, ["https://github.com/x"])
        with mock.patch.object(gui.wu, "latest", return_value=None):
            self.app.checkUpdates(True)
            self.esperar(lambda: not self.app.updateBusy)
        self.assertEqual(self.app.updateVersion, "")
        self.assertIn("internet", self.app.updateState)

    def esperar(self, listo, segundos=3):
        fin = time.monotonic() + segundos
        while not listo() and time.monotonic() < fin:
            self.qt.processEvents()
            time.sleep(0.01)
        self.qt.processEvents()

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
