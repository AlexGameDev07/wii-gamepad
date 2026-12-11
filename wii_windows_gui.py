#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Ventana de Wii Gamepad en Windows (PySide6 + QML).

Es el programa entero: corre el puente de wii_windows.py en otro hilo y muestra los mandos,
los perfiles, el modo mouse y el registro. Al cerrar la ventana sigue en la bandeja del
sistema; para salir, «Salir» en el menú del ícono. Los cambios se guardan en config.json,
que el puente vuelve a leer solo.

    python wii_windows_gui.py               # abre la ventana
    python wii_windows_gui.py --minimizado  # arranca en la bandeja (al iniciar Windows)

Fuera de Windows abre una vista de prueba con mandos de mentira, para ver el diseño.
"""
import argparse
import copy
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, QTimer, QUrl, Property, Signal, Slot
from PySide6.QtGui import QAction, QFontDatabase, QGuiApplication, QIcon, QPalette
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

import wii_gamepad as wg
import wii_layouts as wl
import wii_update as wu
import wii_windows as ww
import wii_windows_pair as wp
from wii_news import VERSION

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
QML = BASE / "qml" / "Main.qml"
ICONO = BASE / "wii-gamepad.svg"
EN_WINDOWS = sys.platform == "win32"
CLAVE_INICIO = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOMBRE_INICIO = "Wii Gamepad"
MAX_REGISTRO = 200_000  # caracteres del registro que se muestran en la ventana


# --- el puente, en otro hilo ------------------------------------------------------------

class Motor:
    """El puente de wii_windows.py corriendo en otro hilo, con su emparejador."""

    def __init__(self, config):
        self.config = config
        self.bridge = self.emparejador = self.hilo = None
        self.error = self.aviso = ""
        self.al_notificar = None  # lo pone main(): los avisos del puente como notificación de Windows

    def arrancar(self):
        try:
            import vgamepad  # noqa: F401
            pad = ww.PadWindows(1)
        except Exception as err:
            self.error = (f"No se pudo crear el mando de Xbox virtual ({err}). Falta el driver ViGEmBus: "
                          "vuelve a instalar Wii Gamepad.")
            print(self.error)
            return
        hid, setupapi, kernel32 = wp.cargar_hid()
        self.bridge = ww.BridgeWindows(pad, ww.MouseWindows(), self.config,
                                       rutas=lambda: wp.rutas_hid(hid, setupapi),
                                       abrir=lambda ruta: wp.abrir_wiimote(hid, kernel32, ruta),
                                       esperar=ww.esperar_windows(kernel32), desconectar=ww.desconectar_ruta,
                                       identificar=wp.mac_de_ruta)
        self.bridge.al_notificar = lambda *aviso: self.al_notificar and self.al_notificar(*aviso)
        try:
            api = wp.cargar_api()
            if next(wp.radios(api), None):
                self.emparejador = ww.Emparejador(api)
            else:
                self.aviso = "El Bluetooth está apagado: enciéndelo para usar los Wiimotes."
        except OSError as err:
            self.aviso = f"No se pudo usar el Bluetooth de Windows ({err})."
        self.hilo = threading.Thread(target=self._correr, name="puente", daemon=True)
        self.hilo.start()
        print("Esperando los Wiimotes (pulsa cualquier botón del mando)...")

    def _correr(self):
        try:
            self.bridge.run()
        except Exception:
            traceback.print_exc()
            self.error = "El puente se detuvo por un error. Mira el registro y reinicia Wii Gamepad."
        finally:
            try:
                self.bridge.close()
            except Exception:
                traceback.print_exc()

    def conoce_wiimotes(self):
        return bool(self.emparejador and list(wp.wiimotes(self.emparejador.api, 0)))

    def emparejar(self):
        if self.emparejador:
            self.emparejador.empezar()
        else:
            print(self.aviso or "No se puede emparejar sin Bluetooth.")

    def emparejando(self):
        return bool(self.emparejador and self.emparejador.ocupado())

    def olvidar(self):
        if not self.emparejador:
            return
        api = self.emparejador.api
        threading.Thread(target=lambda: print(f"Wiimotes olvidados: {wp.quitar(api, lambda d: d.fRemembered)}"),
                         daemon=True).start()

    def jugadores(self):
        if not self.bridge:
            return []
        try:
            players = sorted(list(self.bridge.players.values()), key=lambda p: p.number)
        except RuntimeError:  # el diccionario cambió mientras se copiaba: la próxima vez
            return None
        return [{"id": p.id, "number": p.number, "name": p.label, "profile": p.profile_name,
                 "customProfile": bool(self.bridge.devices.get(p.id, {}).get("profile")),
                 "battery": -1 if p.battery_level is None else int(p.battery_level),
                 "nunchuk": wg.NUNCHUK in p.extras, "classic": wg.CLASSIC in p.extras,
                 "mouse": bool(p.mouse_mode)} for p in players]

    def detener(self):
        if self.bridge:
            self.bridge.salir = True
        if self.hilo:
            self.hilo.join(3)


class MotorDemo(Motor):
    """Fuera de Windows: mandos de mentira para ver la ventana."""

    def arrancar(self):
        self.aviso = "Vista de prueba: fuera de Windows no se usan Wiimotes de verdad."
        self._busca_hasta = 0.0

    def emparejar(self):
        print("Buscando Wiimotes: pulsa el botón rojo SYNC...")
        self._busca_hasta = time.monotonic() + 4

    def emparejando(self):
        return time.monotonic() < self._busca_hasta

    def conoce_wiimotes(self):
        return True

    def olvidar(self):
        print("Wiimotes olvidados: 0")

    def jugadores(self):
        cfg = wg.load_config(self.config)

        def jugador(ident, number, **extra):
            d = cfg["devices"].get(ident, {})
            perfil = d.get("profile") if d.get("profile") in cfg["profiles"] else cfg["active"]
            return {"id": ident, "number": number, "name": d.get("name") or f"Jugador {number}",
                    "profile": perfil, "customProfile": "profile" in d, **extra}
        return [jugador("D8:6B:F7:EC:72:19", 1, battery=78, nunchuk=True, classic=False, mouse=False),
                jugador("2C:10:C1:DD:3E:94", 2, battery=15, nunchuk=False, classic=True, mouse=True)]

    def detener(self):
        pass


# --- tutoriales ------------------------------------------------------------------------
# Cada paso: emoji, título, texto y la página de la barra lateral que resalta (-1: ninguna).
TOUR_INTRO = [
    ("👋", "¡Hola! Esto es Wii Gamepad",
     "Convierte tus Wiimotes en mandos de Xbox para cualquier juego de PC. Te muestro lo principal en "
     "un minuto: puedes saltarlo cuando quieras.", -1),
    ("🎮", "Mandos",
     "Aquí aparece cada Wiimote conectado, con su batería y lo que tiene enchufado. Para conectar uno "
     "nuevo, «Emparejar Wiimote» y el botón rojo SYNC. Con el lápiz le pones nombre y su propio perfil.", 0),
    ("🎨", "Perfiles",
     "Qué hace cada botón en los juegos. Toca un botón del dibujo para cambiarlo, o usa «Configurar "
     "con tu mando» y aprieta los botones en tu Wiimote, como en Steam.", 1),
    ("🖱️", "Modo mouse",
     "Con + y − a la vez tu Wiimote se vuelve un mouse para moverte por Windows desde el sillón. Aquí "
     "eliges qué hace cada botón y tus combinaciones.", 2),
    ("📜", "Registro",
     "Lo que va pasando: quién se conectó, avisos y errores. Si algo falla, cópialo y nos lo mandas.", 3),
    ("⚙️", "Ajustes",
     "Abrir con Windows, apagar los Wiimotes que no usas, los sonidos y las actualizaciones.", 4),
    ("✨", "¡Listo para jugar!",
     "Presiona 1+2 en tu Wiimote para conectarlo. Este tutorial vuelve cuando quieras desde Ajustes.", -1),
]


def tour_mouse(cfg, pad="nunchuk"):
    """El tutorial del modo mouse con la configuración de ahora (botones con su nombre en el mando)."""
    m = cfg["mouse"]
    nombre = lambda src: wg.mouse_button_label(src, pad)  # noqa: E731
    accion = lambda src: wg.MOUSE_ACTIONS.get(m["buttons"].get(src, "none"), ((), "nada"))[1].lower()  # noqa: E731
    salir = wg.mouse_toggle_label(cfg["mouse_combo"], pad)
    mueve = {"stick": "el stick del Nunchuk (o la cruceta si no lo tienes)", "dpad": "la cruceta",
             "gyro": "la cruceta"}.get(m["move"], "el stick")
    teclado = next((nombre(s) for s, a in m["buttons"].items() if a == "keyboard" and wg.mouse_pad_has(s, pad)),
                   None)
    pasos = [
        ("🖱️", "¡Tu Wiimote ahora es un mouse!",
         f"Entraste al modo mouse. Para volver a jugar: {salir.lower()}. El Wiimote vibra al cambiar.", -1),
        ("👉", "Mover y hacer clic",
         f"El puntero se mueve con {mueve}. {nombre('A')}: {accion('A')}. "
         f"{nombre('B')}: {accion('B')}.", -1),
    ]
    if teclado:
        pasos.append(("⌨️", "Escribir sin teclado",
                      f"Con {teclado} aparece el teclado en pantalla: la cruceta o el stick eligen la tecla, "
                      "A la escribe y B borra. Home te recuerda todos los atajos.", -1))
    pasos.append(("🛠️", "A tu gusto",
                  "En la página Modo mouse cambias lo que hace cada botón, la velocidad y tus combinaciones.", 2))
    return pasos


def pasos_qml(pasos):
    return [{"emoji": e, "title": t, "text": x, "page": pg} for e, t, x, pg in pasos]


# --- registro --------------------------------------------------------------------------

class FlujoVentana:
    """Copia lo que se escribe en la consola a la ventana (desde cualquier hilo)."""

    def __init__(self, destino, cola, cerrojo):
        self.destino, self.cola, self.cerrojo = destino, cola, cerrojo

    def write(self, texto):
        if self.destino:
            try:
                self.destino.write(texto)
            except (OSError, ValueError):
                pass
        with self.cerrojo:
            self.cola.append(texto)
        return len(texto)

    def flush(self):
        if self.destino:
            try:
                self.destino.flush()
            except (OSError, ValueError):
                pass

    def isatty(self):
        return False


# --- lo que ve QML ---------------------------------------------------------------------

def opciones(d):
    return [{"id": k, "label": v} for k, v in d.items()]


class App(QObject):
    """El objeto «app» de Main.qml."""

    playersChanged = Signal()
    configChanged = Signal()
    pairingChanged = Signal()
    statusChanged = Signal()
    logChanged = Signal()
    themeChanged = Signal()
    startupChanged = Signal()
    toast = Signal(str)
    notificar = Signal(str, str, str)  # título, texto, urgencia: lo emite el puente desde su hilo
    updateChanged = Signal()
    _desde_hilo = Signal(object)  # una función que debe correr en el hilo de la ventana

    def __init__(self, motor, config, ruta_registro=None):
        super().__init__()
        self.motor, self.config, self.ruta_registro = motor, config, ruta_registro
        self.cfg = wg.load_config(config)
        self._edit = self.cfg["active"]
        self._pad = "wiimote"  # el mando que muestra el editor visual
        self._mouse_pad = "nunchuk"  # y el del modo mouse
        self._antes_asistente = None  # copia del perfil al abrir el asistente, para «Deshacer todo»
        self._players, self._pairing, self._log = [], False, ""
        self._cola, self._cerrojo = [], threading.Lock()
        self._timer = QTimer(self, interval=300)
        self._timer.timeout.connect(self._sondear)
        self._timer.start()
        hints = QGuiApplication.styleHints()
        hints.colorSchemeChanged.connect(lambda *_: self.themeChanged.emit())
        self._update, self._update_state, self._update_busy, self._update_progress = None, "", False, -1.0
        self._avisada = ""  # la versión nueva ya avisada en la bandeja
        self._desde_hilo.connect(lambda f: f())
        families = set(QFontDatabase.families())
        self._icon_font = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in families), "")

    def capturar_consola(self):
        sys.stdout = FlujoVentana(sys.stdout, self._cola, self._cerrojo)
        sys.stderr = FlujoVentana(sys.stderr, self._cola, self._cerrojo)

    def _sondear(self):
        players = self.motor.jugadores()
        if players is not None and players != self._players:
            self._players = players
            self.playersChanged.emit()
        pairing = self.motor.emparejando()
        if pairing != self._pairing:
            self._pairing = pairing
            self.pairingChanged.emit()
        with self._cerrojo:
            nuevo, self._cola[:] = "".join(self._cola), []
        if nuevo:
            self._log = (self._log + nuevo)[-MAX_REGISTRO:]
            self.logChanged.emit()
        self.statusChanged.emit()

    def _guardar(self):
        wg.save_config(self.cfg, self.config)
        self.configChanged.emit()

    # --- tema
    forzar_oscuro = False  # --oscuro: para las capturas, donde no hay tema del sistema
    tours_automaticos = True  # el tutorial al abrir por primera vez (no en las capturas)

    @Property(bool, notify=themeChanged)
    def dark(self):
        from PySide6.QtCore import Qt
        return self.forzar_oscuro or QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark

    @Property(str, notify=themeChanged)
    def accent(self):
        color = QGuiApplication.palette().color(QPalette.ColorRole.Accent)
        return color.name() if color.isValid() and EN_WINDOWS else "#3b82f6"

    @Property(str, constant=True)
    def iconFont(self):
        return self._icon_font

    @Property(str, constant=True)
    def version(self):
        return VERSION

    @Property(str, constant=True)
    def iconUrl(self):
        return QUrl.fromLocalFile(str(ICONO)).toString()

    # --- mandos
    @Property("QVariantList", notify=playersChanged)
    def players(self):
        return self._players

    @Property(bool, notify=pairingChanged)
    def pairing(self):
        return self._pairing

    @Property(str, notify=statusChanged)
    def error(self):
        return self.motor.error

    @Property(str, notify=statusChanged)
    def notice(self):
        return self.motor.aviso

    @Slot()
    def pair(self):
        self.motor.emparejar()
        self._sondear()

    @Slot()
    def forget(self):
        self.motor.olvidar()
        self.toast.emit("Wiimotes olvidados: vuelve a emparejarlos con el botón rojo SYNC")

    # --- perfiles
    @Property("QVariantList", notify=configChanged)
    def profiles(self):
        return list(self.cfg["profiles"])

    def _get_active(self):
        return self.cfg["active"]

    def _set_active(self, name):
        if name in self.cfg["profiles"] and name != self.cfg["active"]:
            self.cfg["active"] = name
            self._guardar()
            self.toast.emit(f"Perfil en uso: {name}")

    activeProfile = Property(str, _get_active, _set_active, notify=configChanged)

    def _get_edit(self):
        return self._edit if self._edit in self.cfg["profiles"] else self.cfg["active"]

    def _set_edit(self, name):
        if name in self.cfg["profiles"]:
            self._edit = name
            self.configChanged.emit()

    editProfile = Property(str, _get_edit, _set_edit, notify=configChanged)

    def _perfil(self):
        return self.cfg["profiles"][self._get_edit()]

    # --- tutoriales: cfg["ui"]["tours"] guarda los ya vistos
    @Slot(str, result="QVariantList")
    def tourSteps(self, nombre):
        if nombre == "mouse":
            return pasos_qml(tour_mouse(self.cfg, self._mouse_pad))
        return pasos_qml(TOUR_INTRO)

    @Slot(str, result=bool)
    def tourPending(self, nombre):
        return self.tours_automaticos and nombre not in self.cfg["ui"].get("tours", [])

    @Slot(str)
    def tourDone(self, nombre):
        vistos = self.cfg["ui"].setdefault("tours", [])
        if nombre not in vistos:
            vistos.append(nombre)
            self._guardar()

    # --- cada Wiimote: su nombre y su perfil (cfg["devices"][MAC], como en Linux)
    @Slot(str, str, str)
    def setDevice(self, ident, name, profile):
        """profile "" = el perfil por defecto."""
        d = self.cfg["devices"].setdefault(ident, {})
        name = name.strip()
        if name:
            d["name"] = name
        else:
            d.pop("name", None)
        if profile in self.cfg["profiles"]:
            d["profile"] = profile
        else:
            d.pop("profile", None)
        if not d:
            del self.cfg["devices"][ident]
        self._guardar()

    # --- editor visual (los mismos mandos que en Linux: wii_layouts.py)
    def _get_pad(self):
        return self._pad

    def _set_pad(self, key):
        if key in wl.LAYOUTS and key != self._pad:
            self._pad = key
            self.configChanged.emit()

    padKey = Property(str, _get_pad, _set_pad, notify=configChanged)

    @Property("QVariantList", constant=True)
    def padKeys(self):
        return [{"id": k, "label": l.title} for k, l in wl.LAYOUTS.items()]

    @Property("QVariantMap", notify=configChanged)
    def padMap(self):
        """El mando del editor: su tamaño y cada botón con dónde está y qué hace ahora."""
        layout, perfil = wl.LAYOUTS[self._pad], self._perfil()
        return {"key": layout.key, "w": layout.size[0], "h": layout.size[1],
                "spots": [spot_qml(s, s.get(perfil)) for s in layout.spots]}

    @Property("QVariantList", constant=True)
    def targetSections(self):
        return [{"title": titulo, "items": [{"id": t, "label": wl.SHORT.get(t, t), "tip": wg.TARGETS.get(t, t),
                                             "face": t in wl.FACE} for t in destinos]}
                for titulo, destinos in wl.TARGET_SECTIONS]

    @Property("QVariantList", constant=True)
    def stickTargets(self):
        return [{"id": k, "label": v.strip("— ")} for k, v in wg.STICK_TARGETS.items()]

    @Slot(str, str)
    def setSpot(self, src, value):
        spot = next((s for l in wl.LAYOUTS.values() for s in l.spots if s.src == src), None)
        if spot is None or value not in spot.options() or spot.get(self._perfil()) == value:
            return
        spot.set(self._perfil(), value)
        self._guardar()

    # --- sticks del perfil
    def _get_deadzone(self):
        return float(self._perfil()["deadzone"])

    def _set_deadzone(self, value):
        value = round(max(0.0, min(0.4, float(value))), 2)
        if value != self._perfil()["deadzone"]:
            self._perfil()["deadzone"] = value
            self._guardar()

    deadzone = Property(float, _get_deadzone, _set_deadzone, notify=configChanged)

    @Property(str, notify=configChanged)
    def profileUsers(self):
        nombre = self._get_edit()
        usan = [p["name"] for p in self._players if p.get("profile") == nombre]
        return "Lo está usando: " + ", ".join(usan) if usan else ""

    # --- asistente «Configurar con tu mando» (como LearnDialog de Linux)
    @Property("QVariantList", constant=True)
    def learnSteps(self):
        return [{"target": t, "label": label, "stick": t in wl.STICK_STEPS,
                 "face": t if t in wl.FACE else ""} for t, label, _ in wl.LEARN_STEPS]

    @Slot(result=bool)
    def learnStart(self):
        """Empieza a detectar botones. False si no hay puente o ningún Wiimote conectado."""
        bridge = self.motor.bridge
        if not bridge or not self._players:
            return False
        if self._antes_asistente is None:
            self._antes_asistente = copy.deepcopy(self._perfil())
        bridge.aprendidos.clear()
        bridge.aprender = True
        return True

    @Slot()
    def learnStop(self):
        if self.motor.bridge:
            self.motor.bridge.aprender = False

    @Slot(result="QVariantList")
    def learnTake(self):
        """Lo que se apretó desde la última vez (botones o "stick:<clave>")."""
        bridge = self.motor.bridge
        if not bridge or not bridge.aprendidos:
            return []
        tomados, bridge.aprendidos[:] = list(bridge.aprendidos), []
        return tomados

    @Slot(str, result=str)
    def learnCurrent(self, target):
        return "Ahora: " + wl.current_sources(self._perfil(), target)

    @Slot(str, str, result="QVariantMap")
    def learnAssign(self, target, src):
        if error := wl.assign_learned(self._perfil(), target, src):
            return {"ok": False, "text": error}
        self._guardar()
        return {"ok": True, "text": wl.physical_name(src)}

    @Slot()
    def learnFinish(self):
        self.learnStop()
        self._antes_asistente = None

    @Slot()
    def learnUndo(self):
        self.learnStop()
        if self._antes_asistente is not None:
            self.cfg["profiles"][self._get_edit()] = self._antes_asistente
            self._antes_asistente = None
            self._guardar()
            self.toast.emit("Cambios del asistente deshechos")

    def _nombre_libre(self, name, actual=None):
        name = name.strip()
        if not name:
            return name, "Escribe un nombre"
        if name in self.cfg["profiles"] and name != actual:
            return name, "Ya hay un perfil con ese nombre"
        return name, ""

    @Slot(str, result=str)
    def newProfile(self, name):
        """Un perfil nuevo con el layout recomendado, como en Linux. Devuelve el error o ""."""
        name, error = self._nombre_libre(name)
        if error:
            return error
        self.cfg["profiles"][name] = wg.new_profile()
        self._edit = name
        self._guardar()
        self.toast.emit(f"Creado «{name}» con el layout recomendado")
        return ""

    @Slot(str, result=str)
    def duplicateProfile(self, name):
        name, error = self._nombre_libre(name)
        if error:
            return error
        self.cfg["profiles"][name] = copy.deepcopy(self._perfil())
        self._edit = name
        self._guardar()
        self.toast.emit(f"Perfil «{name}» creado")
        return ""

    @Slot(str, result=str)
    def renameProfile(self, name):
        viejo = self._get_edit()
        name, error = self._nombre_libre(name, viejo)
        if error or name == viejo:
            return error
        wg.rename_profile(self.cfg, viejo, name)
        self._edit = name
        self._guardar()
        return ""

    @Slot()
    def resetProfile(self):
        name = self._get_edit()
        self.cfg["profiles"][name] = wg.default_config()["profiles"].get(name) or wg.new_profile()
        self._guardar()
        self.toast.emit(f"«{name}» restaurado")

    @Slot(str)
    def deleteProfile(self, name):
        if name not in self.cfg["profiles"] or len(self.cfg["profiles"]) <= 1:
            return
        wg.delete_profile(self.cfg, name)
        self._guardar()
        self.toast.emit(f"Perfil «{name}» borrado")

    # --- modo mouse
    @Property("QVariantList", constant=True)
    def mouseComboOptions(self):
        return [{"id": k, "label": v[1]} for k, v in wg.MOUSE_COMBOS.items()]

    @Property("QVariantList", constant=True)
    def mouseMoveOptions(self):
        # En Windows aún no se lee el Motion Plus: sin giroscopio.
        return [{"id": k, "label": v} for k, v in wg.MOUSE_MOVES.items() if k != "gyro"]

    @Property("QVariantList", constant=True)
    def mouseActionOptions(self):
        return [{"id": k, "label": v[1]} for k, v in wg.MOUSE_ACTIONS.items()]

    def _get_combo(self):
        return self.cfg["mouse_combo"]

    def _set_combo(self, value):
        if value in wg.MOUSE_COMBOS and value != self.cfg["mouse_combo"]:
            self.cfg["mouse_combo"] = value
            self._guardar()

    mouseCombo = Property(str, _get_combo, _set_combo, notify=configChanged)

    def _get_move(self):
        return self.cfg["mouse"]["move"]

    def _set_move(self, value):
        if value in wg.MOUSE_MOVES and value != self.cfg["mouse"]["move"]:
            self.cfg["mouse"]["move"] = value
            self._guardar()

    mouseMove = Property(str, _get_move, _set_move, notify=configChanged)

    def _get_speed(self):
        return float(self.cfg["mouse"]["speed"])

    def _set_speed(self, value):
        value = round(float(value), 2)
        if value != self.cfg["mouse"]["speed"]:
            self.cfg["mouse"]["speed"] = value
            self._guardar()

    mouseSpeed = Property(float, _get_speed, _set_speed, notify=configChanged)

    # El editor del modo mouse: el mando dibujado como en Linux (wii_layouts.mouse_layout)
    def _get_mouse_pad(self):
        return self._mouse_pad

    def _set_mouse_pad(self, pad):
        if pad in wl.MOUSE_PAD_TITLES and pad != self._mouse_pad:
            self._mouse_pad = pad
            self.configChanged.emit()

    mousePad = Property(str, _get_mouse_pad, _set_mouse_pad, notify=configChanged)

    @Property("QVariantList", constant=True)
    def mousePads(self):
        return [{"id": k, "label": v} for k, v in wl.MOUSE_PAD_TITLES.items()]

    @Property("QVariantMap", notify=configChanged)
    def mouseMap(self):
        layout = wl.mouse_layout(self._mouse_pad, self.cfg["mouse"])
        return {"key": layout.key, "w": layout.size[0], "h": layout.size[1],
                "spots": [spot_qml(s, s.get(self.cfg["mouse"])) for s in layout.spots]}

    @Property("QVariantList", constant=True)
    def mouseActionSections(self):
        secciones, listadas = [], set()
        for titulo, acciones in wl.ACTION_SECTIONS:
            listadas.update(acciones)
            secciones.append((titulo, acciones))
        resto = [a for a in wg.MOUSE_ACTIONS if a not in listadas and a != "none"]
        if resto:
            secciones.append(("Otras", resto))
        return [{"title": t, "items": [{"id": a, "label": wl.action_short(a), "tip": wg.MOUSE_ACTIONS[a][1]}
                                       for a in acciones if a in wg.MOUSE_ACTIONS]} for t, acciones in secciones]

    @Slot(str, str)
    def setMouseSpot(self, src, value):
        m = self.cfg["mouse"]
        spot = next((s for s in wl.mouse_layout(self._mouse_pad, m).spots if s.src == src), None)
        if spot is None or value not in spot.options() or spot.value(m) == value:
            return
        if spot.kind == "stick" and value == "gyro":
            return  # sin Motion Plus en Windows
        spot.set(m, value)
        self._guardar()

    @Property("QVariantList", notify=configChanged)
    def mouseToggleOptions(self):
        return [{"id": k, "label": wg.mouse_toggle_label(k, self._mouse_pad)} for k in wg.MOUSE_COMBOS]

    # Combinaciones del modo mouse (de 2 a 4 botones)
    @Property("QVariantList", notify=configChanged)
    def mouseCombos(self):
        pad = self._mouse_pad
        filas = []
        for i, item in enumerate(self.cfg["mouse"]["combos"]):
            accion = wg.MOUSE_ACTIONS.get(item.get("action"), ((), item.get("action", "")))[1]
            usable = all(wg.mouse_pad_has(b, pad) for b in item.get("buttons", []))
            filas.append({"index": i, "buttons": wg.combo_label(item.get("buttons", []), pad),
                          "action": accion if usable else f"{accion} · necesita el Nunchuk", "usable": usable})
        return filas

    @Property("QVariantList", notify=configChanged)
    def comboSources(self):
        pad = self._mouse_pad
        return [{"id": s, "label": wg.mouse_button_label(s, pad)}
                for s in wg.NUNCHUK_SOURCES + wg.WIIMOTE_SOURCES if wg.mouse_pad_has(s, pad)]

    @Property("QVariantList", constant=True)
    def comboActions(self):
        return [{"id": k, "label": label} for k, (_, label) in wg.MOUSE_ACTIONS.items() if k != "none"]

    @Slot("QVariantList", str, result=str)
    def addCombo(self, buttons, action):
        """Devuelve el problema o "" si se añadió."""
        buttons = [b for b in buttons if b in wg.SOURCES]
        if action not in wg.MOUSE_ACTIONS or action == "none":
            return "Elige qué hace"
        if problema := wg.combo_problem(self.cfg, buttons):
            return problema
        self.cfg["mouse"]["combos"].append({"buttons": buttons, "action": action})
        self._guardar()
        return ""

    @Slot(int)
    def removeCombo(self, index):
        combos = self.cfg["mouse"]["combos"]
        if 0 <= index < len(combos):
            del combos[index]
            self._guardar()

    @Slot()
    def restoreMouse(self):
        self.cfg["mouse_combo"] = wg.GLOBAL_OPTIONS["mouse_combo"]
        self.cfg["mouse"].clear()
        self.cfg["mouse"].update(copy.deepcopy(wg.MOUSE_DEFAULTS))
        self._guardar()
        self.toast.emit("Modo mouse restaurado")

    # --- ajustes
    def _get_rumble(self):
        return bool(self.cfg["rumble"])

    def _set_rumble(self, value):
        if bool(value) != self.cfg["rumble"]:
            self.cfg["rumble"] = bool(value)
            self._guardar()

    rumble = Property(bool, _get_rumble, _set_rumble, notify=configChanged)

    @Property("QVariantList", notify=configChanged)
    def idleOptions(self):
        opciones = dict(wg.IDLE_OPTIONS)
        actual = self.cfg["idle_timeout_min"]
        opciones.setdefault(actual, f"Tras {actual} min")  # puesto a mano en config.json
        return [{"id": str(k), "label": v} for k, v in opciones.items()]

    def _get_idle(self):
        return str(self.cfg["idle_timeout_min"])

    def _set_idle(self, value):
        minutos = int(value)
        if minutos != self.cfg["idle_timeout_min"]:
            self.cfg["idle_timeout_min"] = minutos
            self._guardar()

    idleTimeout = Property(str, _get_idle, _set_idle, notify=configChanged)

    # --- avisos (como la página «Avisos» de Linux)
    @Property("QVariantList", notify=configChanged)
    def soundOptions(self):
        # En Windows suenan los .wav: los incluidos (con su copia en sonidos/wav) y los del usuario.
        nombres = [n for n in wg.sound_files() if ww.ruta_sonido(n)]
        return [{"id": "", "label": "— Ninguno —"}] + [{"id": n, "label": n.rsplit(".", 1)[0]} for n in nombres]

    @Property("QVariantList", notify=configChanged)
    def alertRows(self):
        return [{"id": k, "label": v, "sound": self.cfg["sounds"].get(k, ""),
                 "notify": bool(self.cfg["notifications"].get(k))} for k, v in wg.SOUND_EVENTS.items()]

    @Slot(str, str)
    def setSound(self, event, name):
        if self.cfg["sounds"].get(event) != name:
            self.cfg["sounds"][event] = name
            self._guardar()
        ww.sonar(name)

    @Slot(str, bool)
    def setNotify(self, event, on):
        if bool(self.cfg["notifications"].get(event)) != on:
            self.cfg["notifications"][event] = on
            self._guardar()
            if on:  # muestra cómo se verá
                self.notificar.emit(wg.SOUND_EVENTS[event], "Así se verá este aviso.", "normal")

    @Slot(str)
    def playSound(self, name):
        ww.sonar(name)

    @Slot()
    def openSoundFolder(self):
        carpeta = wg.SOUND_DIRS[0]
        carpeta.mkdir(parents=True, exist_ok=True)
        self.openUrl(QUrl.fromLocalFile(str(carpeta)).toString())

    @Property(str, constant=True)
    def soundFolder(self):
        return str(wg.SOUND_DIRS[0])

    def _get_startup(self):
        return inicio_con_windows()

    def _set_startup(self, value):
        if not poner_inicio_con_windows(bool(value)):
            self.toast.emit("No se pudo cambiar el inicio con Windows")
        self.startupChanged.emit()

    startWithWindows = Property(bool, _get_startup, _set_startup, notify=startupChanged)

    # --- registro
    @Property(str, notify=logChanged)
    def log(self):
        return self._log

    @Slot()
    def copyLog(self):
        QGuiApplication.clipboard().setText(self._log)
        self.toast.emit("Registro copiado")

    @Slot()
    def openLogFolder(self):
        if self.ruta_registro and EN_WINDOWS:
            os.startfile(str(Path(self.ruta_registro).parent))

    @Slot()
    def dumpThreads(self):
        ww.volcar_hilos(getattr(self, "archivo_registro", None))
        self.toast.emit("Diagnóstico anotado en el registro")

    @Slot(str)
    def openUrl(self, url):
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(url))

    @Slot()
    def quit(self):
        QApplication.instance().quit()

    # --- actualizaciones: la release de main en GitHub y su instalador de Windows
    @staticmethod
    def instalada():
        """Si esta copia vino del instalador (la portátil y el código fuente solo avisan)."""
        return getattr(sys, "frozen", False) and (Path(sys.executable).parent / "unins000.exe").exists()

    def _get_check_updates(self):
        return bool(self.cfg.get("check_updates", True))

    def _set_check_updates(self, value):
        if bool(value) != self._get_check_updates():
            self.cfg["check_updates"] = bool(value)
            self._guardar()
            if value:
                self.checkUpdates(False)

    checkUpdatesOn = Property(bool, _get_check_updates, _set_check_updates, notify=configChanged)

    @Property(str, notify=updateChanged)
    def updateVersion(self):
        return self._update["version"] if self._update else ""

    @Property(str, notify=updateChanged)
    def updateNotes(self):
        return self._update["notes"] if self._update else ""

    @Property(str, notify=updateChanged)
    def updateState(self):
        return self._update_state

    @Property(bool, notify=updateChanged)
    def updateBusy(self):
        return self._update_busy

    @Property(float, notify=updateChanged)
    def updateProgress(self):
        return self._update_progress

    @Property(bool, notify=updateChanged)
    def updateInstallable(self):
        return bool(self._update) and self.instalada() and wu.windows_installer(self._update) is not None

    def _en_ventana(self, f):
        self._desde_hilo.emit(f)

    def _estado(self, texto, busy=None, progress=None):
        self._update_state = texto
        if busy is not None:
            self._update_busy = busy
        if progress is not None:
            self._update_progress = progress
        self.updateChanged.emit()

    @Slot(bool)
    def checkUpdates(self, manual=True):
        """Busca en segundo plano; manual: lo pidió con el botón (dice también si no hay nada)."""
        if self._update_busy:
            return
        self._estado("Buscando actualizaciones…" if manual else self._update_state, busy=True)

        def buscar():
            info = wu.latest()

            def listo():
                self._update = info if info and wu.newer(info["version"]) else None
                if self._update:
                    texto = f"Wii Gamepad {self._update['version']} está disponible."
                    if not wu.windows_installer(self._update):
                        texto += " El instalador para Windows se está preparando: vuelve a mirar en unos minutos."
                    print(f"Versión nueva en GitHub: {self._update['version']}")
                    if not manual and self._update["version"] != self._avisada:
                        self._avisada = self._update["version"]
                        self.notificar.emit("Hay una versión nueva de Wii Gamepad",
                                            f"La {self._update['version']} se instala desde Ajustes.", "normal")
                elif manual:
                    texto = ("No se pudo consultar GitHub (¿sin internet?)." if info is None
                             else f"Tienes la última versión ({VERSION}).")
                else:
                    texto = ""
                self._estado(texto, busy=False)
            self._en_ventana(listo)
        threading.Thread(target=buscar, daemon=True, name="actualizaciones").start()

    @Slot()
    def installUpdate(self):
        """Baja el instalador de la versión nueva, lo abre (Windows pide permiso) y cierra la app;
        el instalador la vuelve a abrir al terminar. Sin instalador, abre la página de la release."""
        if not self._update or self._update_busy:
            return
        asset = wu.windows_installer(self._update)
        if not asset or not self.instalada():
            self.openUrl(self._update["url"])
            return
        destino = Path(os.environ.get("TEMP") or Path.home()) / asset["name"]
        self._estado("Descargando…", busy=True, progress=0.0)

        def bajar():
            try:
                wu.download(asset["url"], destino, size=asset["size"],
                            progress=lambda f: self._en_ventana(lambda: self._estado("Descargando…", progress=f)))
            except OSError as err:
                texto = f"No se pudo descargar: {err}"
                self._en_ventana(lambda: self._estado(texto, busy=False, progress=-1.0))
                return
            self._en_ventana(lambda: self._abrir_instalador(destino))
        threading.Thread(target=bajar, daemon=True, name="descarga").start()

    def _abrir_instalador(self, ruta):
        self._estado("Instalando…", progress=-1.0)
        try:
            # ShellExecute: Windows pide permiso de administrador (el driver lo necesita)
            os.startfile(str(ruta), "open", "/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS")
        except OSError as err:
            cancelado = getattr(err, "winerror", None) == 1223
            self._estado("Se canceló la actualización." if cancelado else f"No se pudo abrir el instalador: {err}",
                         busy=False)
            return
        print(f"Instalando la versión {self._update['version']}: Wii Gamepad se cierra y vuelve a abrirse solo.")
        QTimer.singleShot(800, self.quit)


# --- inicio con Windows ------------------------------------------------------------------

def spot_qml(spot, value):
    """Un botón del editor visual para QML: dónde está, su forma y qué hace (value). En el modo
    mouse (MouseSpot), current es la acción guardada aunque ahora la cruceta mueva el puntero."""
    circulo = spot.shape[0] == "circle"
    mouse = isinstance(spot, wl.MouseSpot)
    return {"src": spot.src, "x": spot.x, "y": spot.y, "circle": circulo,
            "r": spot.shape[1] if circulo else 0, "w": 0 if circulo else spot.shape[1],
            "h": 0 if circulo else spot.shape[2], "rad": 0 if circulo else spot.shape[3],
            "side": spot.side, "label": spot.label, "title": spot.title(), "kind": spot.kind,
            "back": spot.back, "value": value, "text": spot.text(value), "face": spot.face(value) or "",
            "tip": f"{spot.title()}: {spot.describe(value)}", "chip": spot.chip, "mouse": mouse,
            "current": spot.value(spot.m) if mouse else value, "pointer": mouse and spot.moves_pointer()}


def orden_de_inicio():
    exe = sys.executable
    if getattr(sys, "frozen", False):
        return f'"{exe}" --minimizado'
    pythonw = Path(exe).with_name("pythonw.exe")
    return f'"{pythonw if pythonw.exists() else exe}" "{Path(__file__).resolve()}" --minimizado'


def inicio_con_windows():
    if not EN_WINDOWS:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_INICIO) as clave:
            winreg.QueryValueEx(clave, NOMBRE_INICIO)
            return True
    except OSError:
        return False


def poner_inicio_con_windows(activar):
    if not EN_WINDOWS:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_INICIO, 0, winreg.KEY_SET_VALUE) as clave:
            if activar:
                winreg.SetValueEx(clave, NOMBRE_INICIO, 0, winreg.REG_SZ, orden_de_inicio())
            else:
                try:
                    winreg.DeleteValue(clave, NOMBRE_INICIO)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


# --- arranque ------------------------------------------------------------------------------

def bandeja(app, ventana, motor):
    """El ícono de la bandeja: abrir la ventana, emparejar y salir."""
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return None
    icono = QSystemTrayIcon(app.windowIcon(), app)
    icono.setToolTip("Wii Gamepad")
    menu = QMenu()
    for texto, accion in (("Abrir Wii Gamepad", lambda: mostrar(ventana)),
                          ("Emparejar un Wiimote", motor.emparejar), (None, None), ("Salir", app.quit)):
        if texto is None:
            menu.addSeparator()
            continue
        a = QAction(texto, menu)
        a.triggered.connect(accion)
        menu.addAction(a)
    icono.setContextMenu(menu)
    icono.activated.connect(lambda razon: razon == QSystemTrayIcon.ActivationReason.Trigger and mostrar(ventana))
    icono._menu = menu  # que no lo libere el recolector
    icono.show()
    return icono


def mostrar(ventana):
    ventana.show()
    ventana.raise_()
    ventana.requestActivate()


def main(argv=None):
    if "--teclado" in (sys.argv[1:] if argv is None else argv):  # la ventana del teclado (WiiGamepad.exe)
        import wii_windows_teclado
        return wii_windows_teclado.main([])
    parser = argparse.ArgumentParser(description="Wii Gamepad para Windows (ventana)")
    parser.add_argument("--config", type=Path, default=wg.CONFIG, help=argparse.SUPPRESS)
    parser.add_argument("--minimizado", action="store_true", help="arrancar en la bandeja del sistema")
    parser.add_argument("--captura", metavar="PNG", help=argparse.SUPPRESS)  # pruebas: guarda la ventana
    parser.add_argument("--pagina", type=int, default=0, help=argparse.SUPPRESS)
    parser.add_argument("--oscuro", action="store_true", help=argparse.SUPPRESS)  # pruebas: tema oscuro
    args = parser.parse_args(argv)
    # Empaquetado sin consola no hay stdout: que los print no fallen antes de abrir el registro.
    sys.stdout = sys.stdout or open(os.devnull, "w", encoding="utf-8")
    sys.stderr = sys.stderr or open(os.devnull, "w", encoding="utf-8")

    QQuickStyle.setStyle("Basic")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Wii Gamepad")
    app.setOrganizationName("AlexDev07")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(QIcon(str(ICONO)))
    if args.oscuro:
        from PySide6.QtCore import Qt
        QGuiApplication.styleHints().setColorScheme(Qt.ColorScheme.Dark)

    candado = QLockFile(str(Path(os.environ.get("TEMP") or "/tmp") / "wii-gamepad-ventana.lock"))
    if not args.captura and not candado.tryLock(100):
        print("Wii Gamepad ya está abierto (mira en la bandeja del sistema).")
        return 0

    ruta_registro, archivo = (ww.abrir_registro() if EN_WINDOWS else (None, None))
    motor = (Motor if EN_WINDOWS else MotorDemo)(args.config)
    backend = App(motor, args.config, ruta_registro)
    backend.archivo_registro = archivo
    backend.forzar_oscuro = args.oscuro
    backend.tours_automaticos = not args.captura
    backend.capturar_consola()
    if ruta_registro:
        print(f"Registro: {ruta_registro}")
    print(f"Configuración: {args.config}")

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("app", backend)
    engine.load(QUrl.fromLocalFile(str(QML)))
    if not engine.rootObjects():
        print("No se pudo cargar la ventana (Main.qml)")
        return 1
    ventana = engine.rootObjects()[0]
    ventana.setProperty("page", args.pagina)

    motor.arrancar()
    if args.captura:
        backend._sondear()
        ventana.show()

        def capturar():
            ventana.grabWindow().save(args.captura)
            app.quit()
        QTimer.singleShot(1200, capturar)
        return app.exec()

    icono = bandeja(app, ventana, motor)
    if icono:
        iconos = {"critical": QSystemTrayIcon.MessageIcon.Warning}
        backend.notificar.connect(lambda titulo, texto, urgencia: icono.showMessage(
            titulo, texto, iconos.get(urgencia, QSystemTrayIcon.MessageIcon.Information), 4000))
        motor.al_notificar = backend.notificar.emit
        avisado = []

        def al_cerrar():
            if not avisado:
                avisado.append(True)
                icono.showMessage("Wii Gamepad sigue funcionando",
                                  "Los Wiimotes siguen conectados. Para salir, usa el ícono de la bandeja.",
                                  QSystemTrayIcon.MessageIcon.Information, 4000)
        # closing(QQuickCloseEvent*) no se puede conectar desde Python: se mira cuándo se oculta.
        ventana.visibleChanged.connect(lambda visible: visible or al_cerrar())
    else:
        app.setQuitOnLastWindowClosed(True)
    if not args.minimizado or not icono:
        mostrar(ventana)
    # Actualizaciones: al rato de abrir y luego dos veces al día
    buscar = QTimer(app, interval=12 * 3600 * 1000)
    buscar.timeout.connect(lambda: backend.checkUpdatesOn and backend.checkUpdates(False))
    buscar.start()
    QTimer.singleShot(5000, buscar.timeout.emit)
    if motor.emparejador and not motor.conoce_wiimotes():
        motor.emparejar()  # la primera vez: que empiece a buscar solo
    codigo = app.exec()
    motor.detener()
    return codigo


def main_empaquetado():
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        raise


if __name__ == "__main__":
    main_empaquetado() if getattr(sys, "frozen", False) else sys.exit(main())
