#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
r"""Wii Gamepad en Windows (en pruebas): Wiimote -> mando virtual de Xbox 360.

Usa la misma lógica que en Linux (wii_gamepad.py: perfiles, combinaciones y modo mouse)
y solo cambia lo que depende del sistema: lee el Wiimote por HID, crea el mando con
ViGEmBus (vgamepad) y mueve el mouse con SendInput. El Wiimote, el Nunchuk (stick, C y Z)
y el Classic Controller (o Classic Pro); todavía sin acelerómetro ni Motion Plus.

    python wii_windows.py                  # usa el perfil activo de config.json
    python wii_windows.py --perfiles       # lista los perfiles
    python wii_windows.py --perfil NOMBRE  # cambia el perfil activo

Mientras corre, la tecla E busca y empareja Wiimotes (botón rojo SYNC), D anota en el
registro dónde está cada hilo (por si algo se queda colgado) y Q sale. Si Windows no conoce
ningún Wiimote, empieza a buscar solo. Todo lo que sale en la consola se guarda también en
%LOCALAPPDATA%\Wii Gamepad\registro.txt (y la sesión anterior en registro-anterior.txt).
"""
import argparse
import ctypes
import math
import os
import sys
import threading
import time

import wii_gamepad as wg
import wii_keyboard
import wii_windows_pair as wp
from wii_news import VERSION
from wii_gamepad import e

# Botón del Wiimote (nombre de wii_windows_pair.BOTONES) -> id de origen de wii_gamepad.SOURCES
ORIGEN = {"Arriba": "Up", "Abajo": "Down", "Izquierda": "Left", "Derecha": "Right",
          "A": "A", "B": "B", "1": "1", "2": "2", "+": "+", "-": "-", "Home": "Home"}
# Código evdev de wii_gamepad.KEY_TARGETS -> nombre en vgamepad.XUSB_BUTTON, sin XUSB_GAMEPAD_
XUSB = {e.BTN_A: "A", e.BTN_B: "B", e.BTN_X: "X", e.BTN_Y: "Y",
        e.BTN_TL: "LEFT_SHOULDER", e.BTN_TR: "RIGHT_SHOULDER",
        e.BTN_SELECT: "BACK", e.BTN_START: "START", e.BTN_MODE: "GUIDE",
        e.BTN_THUMBL: "LEFT_THUMB", e.BTN_THUMBR: "RIGHT_THUMB"}
CRUCETA = ("DPAD_LEFT", "DPAD_RIGHT", "DPAD_UP", "DPAD_DOWN")
REINTENTO = 3  # s antes de volver a probar un Wiimote emparejado que no respondió (apagado)

# Accesorios (wiibrew.org/wiki/Wiimote/Extension_Controllers). Se activan sin cifrado
# escribiendo 0x55 en 0xA400F0 y 0x00 en 0xA400FB; luego su id está en 0xA400FA.
MODO_EXTENSION = bytes((0x12, 0x00, 0x32))  # botones + 8 bytes del accesorio
LEER_ID = bytes((0x17, 0x04, 0xA4, 0x00, 0xFA, 0x00, 0x06))
ID_CLASSIC = bytes((0xA4, 0x20, 0x01, 0x01))  # el Classic y el Classic Pro (este empieza por 01)
ID_NUNCHUK = bytes((0xA4, 0x20, 0x00, 0x00))
# Botones del Classic: id de wii_gamepad.CLASSIC_BUTTONS -> (byte, bit). Apretado vale 0.
BOTONES_CLASSIC = {
    "cRight": (4, 0x80), "cDown": (4, 0x40), "cL": (4, 0x20), "c-": (4, 0x10), "cHome": (4, 0x08),
    "c+": (4, 0x04), "cR": (4, 0x02),
    "cZL": (5, 0x80), "cB": (5, 0x40), "cY": (5, 0x20), "cA": (5, 0x10), "cX": (5, 0x08), "cZR": (5, 0x04),
    "cLeft": (5, 0x02), "cUp": (5, 0x01),
}


def escribir_registro(direccion, valor):
    return bytes((0x16, 0x04, *direccion.to_bytes(3, "big"), 1, valor)) + bytes(15)


ACTIVAR_EXTENSION = (escribir_registro(0xA400F0, 0x55), escribir_registro(0xA400FB, 0x00), LEER_ID)


def nunchuk(ext):
    """Los 6 bytes del Nunchuk: (botones apretados de C y Z, (x, y) del stick) con los valores
    que da hid-wiimote: -128..127 y hacia arriba positivo. El acelerómetro aún no se usa."""
    pulsados = {src for src, bit in (("Z", 0x01), ("C", 0x02)) if not ext[5] & bit}
    return pulsados, (ext[0] - 0x80, ext[1] - 0x80)


def classic(ext):
    """Los 6 bytes del Classic: (ids apretados, {eje: valor}), con los valores que da hid-wiimote
    (sticks en -32..31, y hacia arriba positivo), así el resto del puente los trata igual."""
    pulsados = {src for src, (byte, bit) in BOTONES_CLASSIC.items() if not ext[byte] & bit}
    lx, ly = ext[0] & 0x3F, ext[1] & 0x3F
    rx = ((ext[0] >> 3) & 0x18 | (ext[1] >> 5) & 0x06 | (ext[2] >> 7) & 0x01) << 1
    ry = (ext[2] & 0x1F) << 1
    return pulsados, {e.ABS_HAT1X: lx - 0x20, e.ABS_HAT1Y: ly - 0x20, e.ABS_HAT2X: rx - 0x20, e.ABS_HAT2Y: ry - 0x20}


# --- mando virtual -----------------------------------------------------------------

class UiXbox:
    """Hace de UInput para wii_gamepad.Pad: recibe eventos evdev y los pasa a vgamepad."""

    def __init__(self, gamepad, botones):
        self.g, self.botones = gamepad, botones  # botones: nombre -> constante de vgamepad
        self.ejes = {}

    def write(self, etype, code, value):
        if etype == e.EV_KEY and code in XUSB:
            boton = self.botones[XUSB[code]]
            self.g.press_button(button=boton) if value else self.g.release_button(button=boton)
        elif etype == e.EV_ABS:
            self.ejes[code] = value

    def syn(self):
        g, eje = self.g, lambda c: self.ejes.get(c, 0)
        g.left_trigger(value=eje(e.ABS_Z))
        g.right_trigger(value=eje(e.ABS_RZ))
        # En evdev el eje Y crece hacia abajo; en XInput, hacia arriba.
        g.left_joystick(x_value=eje(e.ABS_X), y_value=-eje(e.ABS_Y))
        g.right_joystick(x_value=eje(e.ABS_RX), y_value=-eje(e.ABS_RY))
        x, y = eje(e.ABS_HAT0X), eje(e.ABS_HAT0Y)
        for nombre, on in zip(CRUCETA, (x < 0, x > 0, y < 0, y > 0)):
            g.press_button(button=self.botones[nombre]) if on else g.release_button(button=self.botones[nombre])
        g.update()


class PadWindows(wg.Pad):
    """wii_gamepad.Pad sobre ViGEmBus. La vibración llega por la notificación de vgamepad."""

    def __init__(self, number=1, vgamepad=None):
        if vgamepad is None:
            import vgamepad
        self.phys, self.name = f"wii-gamepad/pad{number}", wg.PAD_NAME
        self.gamepad = vgamepad.VX360Gamepad()
        nombres = [*XUSB.values(), *CRUCETA]
        self.ui = UiXbox(self.gamepad, {n: getattr(vgamepad.XUSB_BUTTON, "XUSB_GAMEPAD_" + n) for n in nombres})
        self.held, self.analog, self.dirty = {}, {}, False
        self.effects, self.playing = {}, {}
        self.vibracion = 0.0
        try:
            self.gamepad.register_notification(callback_function=self._vibrar)
        except Exception as err:  # sin vibración se puede jugar igual
            print(f"El mando virtual {number} no recibirá vibración ({err})")

    def _vibrar(self, client, target, large_motor, small_motor, led_number, user_data):
        self.vibracion = max(large_motor, small_motor) / 255  # llega desde otro hilo

    def handle_ff(self):
        pass

    def rumble_level(self, now):
        return self.vibracion, math.inf

    def close(self):
        self.gamepad = None  # al liberarlo, vgamepad quita la vibración y el mando


# --- mouse y teclado -----------------------------------------------------------------

# Código evdev -> (tecla virtual de Windows, extendida)
VK = {e.KEY_BACKSPACE: (0x08, False), e.KEY_TAB: (0x09, False), e.KEY_ENTER: (0x0D, False),
      e.KEY_ESC: (0x1B, False), e.KEY_SPACE: (0x20, False),
      e.KEY_LEFT: (0x25, True), e.KEY_UP: (0x26, True), e.KEY_RIGHT: (0x27, True), e.KEY_DOWN: (0x28, True),
      e.KEY_SYSRQ: (0x2C, True), e.KEY_LEFTMETA: (0x5B, True),
      e.KEY_LEFTSHIFT: (0xA0, False), e.KEY_LEFTCTRL: (0xA2, False), e.KEY_LEFTALT: (0xA4, False),
      e.KEY_F4: (0x73, False), e.KEY_F5: (0x74, False), e.KEY_F11: (0x7A, False),
      e.KEY_MUTE: (0xAD, True), e.KEY_VOLUMEDOWN: (0xAE, True), e.KEY_VOLUMEUP: (0xAF, True),
      e.KEY_PLAYPAUSE: (0xB3, True),
      e.KEY_A: (0x41, False), e.KEY_C: (0x43, False), e.KEY_T: (0x54, False), e.KEY_V: (0x56, False),
      e.KEY_W: (0x57, False), e.KEY_X: (0x58, False), e.KEY_Z: (0x5A, False)}
# Botón del mouse -> (flag al apretar, flag al soltar) de MOUSEINPUT
CLICS = {e.BTN_LEFT: (0x0002, 0x0004), e.BTN_RIGHT: (0x0008, 0x0010), e.BTN_MIDDLE: (0x0020, 0x0040)}
MOUSEEVENTF_MOVE, MOUSEEVENTF_WHEEL, WHEEL_DELTA = 0x0001, 0x0800, 120
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0001, 0x0002, 0x0004


class UiSendInput:
    """Hace de UInput para wii_gamepad.Mouse. Junta los eventos hasta syn() y los manda de una
    vez a enviar(), como tuplas: ("mover", dx, dy), ("mouse", flags, data), ("tecla", vk, flags)
    y ("unicode", carácter, flags) para lo que escribe el teclado en pantalla."""

    def __init__(self, enviar):
        self.enviar = enviar
        self.cola, self.dx, self.dy = [], 0, 0

    def write(self, etype, code, value):
        if etype == e.EV_REL and code == e.REL_X:
            self.dx += value
        elif etype == e.EV_REL and code == e.REL_Y:
            self.dy += value
        elif etype == e.EV_REL and code == e.REL_WHEEL:
            self.cola.append(("mouse", MOUSEEVENTF_WHEEL, value * WHEEL_DELTA))
        elif etype == e.EV_KEY and code in CLICS:
            self.cola.append(("mouse", CLICS[code][0 if value else 1], 0))
        elif etype == e.EV_KEY and isinstance(code, str):  # un carácter del teclado en pantalla
            self.cola.append(("unicode", ord(code), KEYEVENTF_UNICODE | (0 if value else KEYEVENTF_KEYUP)))
        elif etype == e.EV_KEY and code in VK:
            vk, extendida = VK[code]
            flags = (KEYEVENTF_EXTENDEDKEY if extendida else 0) | (0 if value else KEYEVENTF_KEYUP)
            self.cola.append(("tecla", vk, flags))

    def syn(self):
        eventos = ([("mover", self.dx, self.dy)] if self.dx or self.dy else []) + self.cola
        self.cola, self.dx, self.dy = [], 0, 0
        if eventos:
            self.enviar(eventos)

    def close(self):
        pass


class MouseInput(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("mouseData", ctypes.c_int32),
                ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]


class KeybdInput(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_uint16), ("wScan", ctypes.c_uint16), ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]


class _Entrada(ctypes.Union):
    _fields_ = [("mi", MouseInput), ("ki", KeybdInput), ("relleno", ctypes.c_uint8 * 32)]


class Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("u", _Entrada)]


def a_inputs(eventos):
    """Las tuplas de UiSendInput como arreglo de INPUT para SendInput."""
    arreglo = (Input * len(eventos))()
    for i, (tipo, a, b) in zip(range(len(eventos)), eventos):
        if tipo == "mover":
            arreglo[i].type, arreglo[i].u.mi = 0, MouseInput(dx=a, dy=b, dwFlags=MOUSEEVENTF_MOVE)
        elif tipo == "mouse":
            arreglo[i].type, arreglo[i].u.mi = 0, MouseInput(dwFlags=a, mouseData=b)
        elif tipo == "unicode":
            arreglo[i].type, arreglo[i].u.ki = 1, KeybdInput(wScan=a, dwFlags=b)
        else:
            arreglo[i].type, arreglo[i].u.ki = 1, KeybdInput(wVk=a, dwFlags=b)
    return arreglo


def send_input(eventos):
    arreglo = a_inputs(eventos)
    ctypes.windll.user32.SendInput(len(arreglo), arreglo, ctypes.sizeof(Input))


class MouseWindows(wg.Mouse):
    """wii_gamepad.Mouse sobre SendInput."""

    def __init__(self, enviar=send_input):
        self.ui = UiSendInput(enviar)
        self.held, self.switch_mods, self.wheel_next = {}, [], {}
        self.velocity, self.frac, self.last_t = (0.0, 0.0), [0.0, 0.0], None


class DistribucionWindows:
    """Hace de wii_keyboard.Layout en Windows. Las letras se mandan como Unicode (KEYEVENTF_UNICODE),
    así salen igual con cualquier distribución de teclado. Las teclas muertas (´ y ¨) no existen
    así: se guarda el acento y se junta con la letra siguiente (´ + a = á)."""

    name = "Windows"
    ACENTOS = {"dead_acute": "\u0301", "dead_diaeresis": "\u0308"}
    SUELTOS = {"dead_acute": "´", "dead_diaeresis": "¨"}

    def __init__(self):
        self.pendiente = None  # la tecla muerta apretada, esperando su letra

    def strokes(self, ch):
        if self.pendiente:
            muerta, self.pendiente = self.pendiente, None
            junto = unir_acento(ch, self.ACENTOS[muerta])
            if junto:
                return [(junto, ())]
            if ch == " ":
                return [(self.SUELTOS[muerta], ())]
            return [(self.SUELTOS[muerta], ()), (ch, ())]
        return [(ch, ())]

    def action_strokes(self, action, shift=False):
        if action.startswith("dead:"):
            muerta = action[5:]
            if muerta not in self.ACENTOS:
                return None
            if self.pendiente:  # dos veces la misma: el acento suelto
                anterior, self.pendiente = self.pendiente, None
                return [(self.SUELTOS[anterior], ())]
            self.pendiente = muerta
            return []
        if action in wii_keyboard.SPECIAL_KEYS:
            if action == "space":
                return self.strokes(" ")
            pendiente, self.pendiente = self.pendiente, None
            antes = [(self.SUELTOS[pendiente], ())] if pendiente else []
            return antes + [(wii_keyboard.SPECIAL_KEYS[action], ())]
        if len(action) == 1:
            return self.strokes(action.upper() if shift else action)
        return []  # acciones del propio teclado (página, mayúsculas, cerrar)


def unir_acento(letra, acento):
    """La letra con el acento combinado en un solo carácter (á, ü...), o None si no existe."""
    import unicodedata
    junto = unicodedata.normalize("NFC", letra + acento)
    return junto if len(junto) == 1 else None


class TecladoWindows(wii_keyboard.Keyboard):
    """El teclado en pantalla de Linux (wii_keyboard.Keyboard: la cruceta o el stick eligen la
    tecla, A escribe...) con su ventana dibujada por wii_windows_teclado.py en otro proceso, que
    no le quita el foco al campo de texto. Sin PySide6 abre el teclado de Windows (osk.exe)."""

    def __init__(self, tap, shortcuts=None):
        super().__init__(tap, shortcuts)
        self.layout = DistribucionWindows()
        self.sin_ventana = False

    @staticmethod
    def _orden():
        if getattr(sys, "frozen", False):  # WiiGamepad.exe --teclado
            return [sys.executable, "--teclado"]
        return [sys.executable, str(wg.Path(__file__).resolve().parent / "wii_windows_teclado.py")]

    def _spawn(self, flag):
        import subprocess
        return subprocess.Popen(self._orden(), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def show(self, auto=False, classic=False):
        if self.sin_ventana or not self._hay_qt():
            if not auto:
                self._abrir_osk()
            return
        self.layout.pendiente = None
        super().show(auto, classic)

    def _hay_qt(self):
        import importlib.util
        if getattr(sys, "frozen", False) or importlib.util.find_spec("PySide6"):
            return True
        print("Teclado en pantalla: falta PySide6 (pip install PySide6-Essentials); se abre el de Windows")
        self.sin_ventana = True
        return False

    @staticmethod
    def _abrir_osk():
        try:
            os.startfile("osk.exe")
        except (OSError, AttributeError) as err:
            print(f"No se pudo abrir el teclado en pantalla ({err})")

    def start_watch(self):
        pass  # aún sin detectar el campo de texto en Windows: se abre con su botón

    def stop_watch(self):
        pass

    def watch_fd(self):
        return None


# --- Wiimote --------------------------------------------------------------------------

class WiimoteWindows:
    """El Wiimote abierto por HID, con lo que wii_gamepad espera de su dispositivo: path, fd y
    write() para la vibración. Cada reporte de salida lleva el bit de vibración actual."""

    def __init__(self, ruta, mando):
        self.path, self.mando = ruta, mando
        self.fd = id(self)
        self.vibrando = 0
        self.anteriores = set()  # botones que estaban apretados
        self.con_extension = False  # hay algo enchufado abajo
        self.extension = None  # None, "activando", "classic", "nunchuk" u "otro"
        self.anteriores_classic, self.ejes = set(), {}
        self.anteriores_nunchuk, self.stick = set(), None

    def enviar(self, reporte):
        datos = bytearray(reporte)
        datos[1] = (datos[1] & 0xFE) | self.vibrando
        return self.mando.escribir(bytes(datos))

    def leds(self, numero):
        return self.enviar((0x11, 0x10 << (numero - 1) & 0xF0))

    def modo_botones(self):
        self.enviar(MODO_EXTENSION if self.con_extension else wp.MODO_BOTONES)

    def pedir_estado(self):
        self.enviar(wp.PEDIR_ESTADO)

    def write(self, etype, code, value):
        """La vibración de wii_gamepad.Rumble."""
        if etype == e.EV_FF:
            self.vibrando = int(bool(value))
            self.enviar((0x10, 0x00))

    def eventos(self):
        """Lee todo lo que llegó. Devuelve una lista de ("boton", código, 0/1), ("pila", %),
        ("extension", nombre o None), ("classic", código, 0/1), ("eje", código, valor) y
        ("nunchuk", x, y). C y Z del Nunchuk llegan como ("boton", ...), como en Linux.
        Si el Wiimote se desconectó, deja pasar el OSError."""
        salida = []
        while (reporte := self.mando.leer(0)) is not None:
            if (nivel := wp.pila(reporte)) is not None:
                salida.append(("pila", nivel))
                self.estado(reporte[3] & 0x02, salida)
            elif reporte[0] == 0x21 and len(reporte) >= 12 and reporte[4:6] == b"\x00\xFA":
                self.identificar(reporte, salida)
            elif reporte[0] == 0x32 and self.extension == "classic" and len(reporte) >= 9:
                self.leer_classic(reporte[3:9], salida)
            elif reporte[0] == 0x32 and self.extension == "nunchuk" and len(reporte) >= 9:
                self.leer_nunchuk(reporte[3:9], salida)
            pulsados = wp.botones(reporte)
            if pulsados is None:
                continue
            pulsados = {ORIGEN[n] for n in pulsados}
            for src in sorted(self.anteriores - pulsados):
                salida.append(("boton", wg.SOURCES[src][0], 0))
            for src in sorted(pulsados - self.anteriores):
                salida.append(("boton", wg.SOURCES[src][0], 1))
            self.anteriores = pulsados
        return salida

    def estado(self, enchufado, salida):
        """Llega un reporte de estado: al enchufar o quitar un accesorio, o porque se pidió."""
        self.con_extension = bool(enchufado)
        if enchufado and self.extension is None:
            self.extension = "activando"
            for reporte in ACTIVAR_EXTENSION:
                self.enviar(reporte)
        elif not enchufado and self.extension is not None:
            if self.extension != "activando":
                salida.append(("extension", None))
            self.extension = None
            self.anteriores_classic, self.ejes = set(), {}
            self.anteriores_nunchuk, self.stick = set(), None
        self.modo_botones()  # tras un reporte de estado hay que repetir el modo

    def identificar(self, reporte, salida):
        if self.extension != "activando":
            return
        if reporte[3] & 0x0F:  # error de lectura: se reintenta en el próximo estado
            self.extension = None
            return
        ident = reporte[8:12]
        self.extension = "classic" if ident == ID_CLASSIC else "nunchuk" if ident == ID_NUNCHUK else "otro"
        salida.append(("extension", self.extension))
        self.modo_botones()

    def leer_classic(self, ext, salida):
        pulsados, ejes = classic(ext)
        for src in sorted(self.anteriores_classic - pulsados):
            salida.append(("classic", wg.CLASSIC_BUTTONS[src][0], 0))
        for src in sorted(pulsados - self.anteriores_classic):
            salida.append(("classic", wg.CLASSIC_BUTTONS[src][0], 1))
        self.anteriores_classic = pulsados
        for code, valor in ejes.items():
            if self.ejes.get(code) != valor:
                salida.append(("eje", code, valor))
        self.ejes = ejes

    def leer_nunchuk(self, ext, salida):
        pulsados, stick = nunchuk(ext)
        for src in sorted(self.anteriores_nunchuk - pulsados):
            salida.append(("boton", wg.SOURCES[src][0], 0))
        for src in sorted(pulsados - self.anteriores_nunchuk):
            salida.append(("boton", wg.SOURCES[src][0], 1))
        self.anteriores_nunchuk = pulsados
        if stick != self.stick:
            salida.append(("nunchuk", *stick))
        self.stick = stick

    def cerrar(self):
        self.mando.cerrar()


class RumbleWindows(wg.Rumble):
    """wii_gamepad.Rumble sin el efecto de evdev: escribe en WiimoteWindows."""

    def __init__(self, dev):
        self.dev, self.on, self.id, self.pulse_until = dev, False, 0, 0.0


class PlayerWindows(wg.Player):
    """Un jugador de wii_gamepad con el Wiimote leído por HID, con el Nunchuk o el Classic."""

    def __init__(self, bridge, wiimote, number, pad, ident=None):
        super().__init__(bridge, wiimote.path, wiimote, number, pad)
        # Su MAC, como en Linux (así el nombre y el perfil de cada Wiimote se guardan igual);
        # si no se pudo saber, la ruta HID.
        self.id = ident or wiimote.path
        self.reposo_nunchuk = False  # el próximo dato del stick dice dónde está su reposo

    def start(self):
        self.rumble = RumbleWindows(self.wiimote)
        self.load_profile()  # los LEDs ya los encendió BridgeWindows.scan al probar si responde
        self.wiimote.modo_botones()
        self.wiimote.pedir_estado()
        print(f"[{self.label}] Wiimote conectado -> mando virtual {self.number}")
        if self.bridge.rumble_on:
            self.rumble.pulse(0.3)
        self.bridge.notify("connect", f"{self.label} conectado", f"Mando virtual {self.number}", player=self)

    def speak(self, event):
        return False

    POWER_OFF_HINT = ""

    def power_off(self):
        """Para el apagado por inactividad: corta el Bluetooth del Wiimote, que así se apaga."""
        if not self.bridge.desconectar:
            return False
        try:
            return self.bridge.desconectar(self.group)
        except OSError as err:
            print(f"[{self.label}] No se pudo apagar el Wiimote ({err})")
            return False

    def attach_extras(self, first=False):
        pass

    def scan(self):
        pass

    def leer(self):
        """Atiende lo que mandó el Wiimote. Si se desconectó, deja pasar el OSError."""
        for tipo, *datos in self.wiimote.eventos():
            if tipo == "pila":
                self.battery_reads.append(datos[0])
            elif tipo == "extension":
                self.cambiar_extension(datos[0])
            elif tipo == "nunchuk":
                if self.reposo_nunchuk:
                    # El primer dato es el reposo, salvo que el stick se estuviera moviendo.
                    self.reposo_nunchuk = False
                    self.nunchuk_center = tuple(c if abs(c) <= wg.NUNCHUK_REST else 0 for c in datos)
                    self.make_axes()
                for i, raw in enumerate(datos):
                    self.handle_nunchuk_axis(i, raw)
            elif tipo == "eje":
                code, raw = datos
                if code not in self.classic_center:
                    # El primer dato es el reposo, salvo que el stick se estuviera moviendo.
                    self.classic_center[code] = raw if abs(raw) <= wg.CLASSIC_REST else 0
                    self.make_axes()
                self.handle_classic_axis(code, raw)
            else:
                self.last_input = time.monotonic()
                self.handle_button(*datos, classic=tipo == "classic")
        self.pad.syn()

    def cambiar_extension(self, nombre):
        ahora = time.monotonic()
        for viejo in list(self.extras):
            del self.extras[viejo]
            self.forget_extra(viejo)
            self.unplugged[viejo] = ahora  # el aviso espera un poco, como en Linux (UNPLUG_GRACE)
        nuevo = {"classic": wg.CLASSIC, "nunchuk": wg.NUNCHUK}.get(nombre)
        if nuevo == wg.CLASSIC:
            self.extras[wg.CLASSIC] = True
            self.classic_center = {}
            self.make_axes()
        elif nuevo == wg.NUNCHUK:
            self.extras[wg.NUNCHUK] = True
            self.reposo_nunchuk = True
        elif nombre:
            print(f"[{self.label}] Accesorio desconocido conectado: no se lee")
        if nuevo:
            que = "Nunchuk" if nuevo == wg.NUNCHUK else "Classic Controller"
            if self.unplugged.pop(nuevo, None) is not None:
                # Volvió enseguida: falso contacto del enchufe. Sin aviso de quitar ni de poner.
                print(f"[{self.label}] {que}: se soltó un instante (¿enchufe flojo?)")
            else:
                print(f"[{self.label}] {que} conectado")
                self.bridge.notify("nunchuk", f"{self.label}: {que} conectado", player=self)
        self.bridge.state_dirty = True

    def tick(self, now):
        if now - self.last_battery > wg.BATTERY_CHECK:
            self.last_battery = now
            self.wiimote.pedir_estado()
        return super().tick(now)

    def close(self, gone, wait=False):
        self.pad.reset()
        self.pad.syn()
        if not gone and self.wiimote.vibrando:
            self.wiimote.write(e.EV_FF, 0, 0)
        self.rumble = None
        self.wiimote.cerrar()
        if gone:
            print(f"[{self.label}] Wiimote desconectado")
            apagado = f"Se apagó tras {self.bridge.idle_timeout // 60} min sin uso. " if self.idle_off else ""
            self.bridge.notify("disconnect", f"{self.label} desconectado",
                               apagado + "Pulsa 1+2 para volver a conectarlo.", wait=wait)


# --- puente ---------------------------------------------------------------------------

class BridgeWindows(wg.Bridge):
    """wii_gamepad.Bridge que busca Wiimotes por HID y espera con WaitForMultipleObjects.

    abrir(ruta) da un MandoHid o None; rutas() da las rutas HID presentes; esperar(objetos, s)
    espera a que llegue algo. Se pasan aparte para poder probarlo sin Windows."""

    AIM = False  # aún no se lee el Motion Plus en Windows

    def __init__(self, pad, mouse, config_path, rutas, abrir, esperar, crear_pad=PadWindows, desconectar=None,
                 identificar=None):
        self.rutas, self.abrir, self.esperar, self.crear_pad = rutas, abrir, esperar, crear_pad
        self.identificar = identificar  # identificar(ruta) -> MAC del Wiimote o None
        self.desconectar = desconectar  # desconectar(ruta) -> True si cortó el Bluetooth del Wiimote
        self.dormidos = {}  # ruta -> cuándo volver a probarla
        self.al_esperar = None  # se llama en cada vuelta (las teclas de la consola)
        self.al_notificar = None  # al_notificar(título, texto, urgencia): la ventana muestra el aviso
        self.aprender = False  # el asistente de la ventana está detectando botones
        self.aprendidos = []  # lo que detectó: botones ("cB") o "stick:<clave del perfil>"
        self.salir = False
        super().__init__(pad, mouse, config_path)
        self.kb = TecladoWindows(mouse.tap, self.keyboard_shortcuts)

    def check_learning(self):
        # La ventana corre el puente en su mismo proceso: el asistente lo pide con aprender.
        self.set_learning(self.aprender)

    def learned(self, player, src):
        self.aprendidos.append(src)  # lo recoge la ventana (otro hilo): list.append es atómico

    def write_state(self):
        self.state_dirty = False  # lo lee la ventana, que aún no existe en Windows

    def notify(self, event, summary=None, body="", urgency="normal", wait=False, player=None):
        """Como en Linux: sonido en la PC y, si está activada para ese evento, una notificación
        (la muestra la ventana desde la bandeja; en la consola basta con lo que se imprime)."""
        if self.notifications.get(event) and self.al_notificar:
            try:
                self.al_notificar(summary or wg.SOUND_EVENTS[event], body, urgency)
            except Exception as err:
                print(f"No se pudo mostrar la notificación ({err})")
        sonar(self.sounds.get(event))

    def pad_for(self, number):
        if number not in self.pads:
            try:
                self.pads[number] = self.crear_pad(number)
            except Exception as err:
                print(f"No se pudo crear el mando virtual {number} ({err})")
                return None
        return self.pads[number]

    def scan(self):
        now = time.monotonic()
        presentes = list(self.rutas())
        for ruta, p in list(self.players.items()):
            if ruta not in presentes:
                self.remove(p, gone=True)
        for ruta in presentes:
            if ruta in self.players or self.dormidos.get(ruta, 0) > now:
                continue
            mando = self.abrir(ruta)
            if mando is None:  # no es un Wiimote
                self.dormidos[ruta] = math.inf
                continue
            wiimote = WiimoteWindows(ruta, mando)
            try:
                ident = (self.identificar(ruta) if self.identificar else None) or ruta
            except OSError:
                ident = ruta
            number = self.free_number(ident)
            if number is None:
                if not self.full_warned:
                    self.full_warned = True
                    print(f"Ya hay {wg.MAX_PLAYERS} Wiimotes conectados; los demás se ignoran")
                wiimote.cerrar()
                continue
            # Windows deja el Wiimote emparejado en la lista aunque esté apagado: si no
            # acepta los LEDs, no está conectado.
            if not wiimote.leds(number):
                wiimote.cerrar()
                self.dormidos[ruta] = now + REINTENTO
                continue
            pad = self.pad_for(number)
            if pad is None:
                wiimote.cerrar()
                continue
            p = PlayerWindows(self, wiimote, number, pad, ident)
            try:
                p.start()
            except OSError as err:
                print(f"No se pudo usar el Wiimote ({err})")
                wiimote.cerrar()
                continue
            self.players[ruta] = p
            self.last_number[p.id] = number
            self.state_dirty = True

    def remove(self, player, gone):
        super().remove(player, gone)
        self.dormidos[player.group] = time.monotonic() + REINTENTO

    def run(self, once=False, hasta=None):
        """Atiende a los Wiimotes hasta Ctrl+C (o hasta el instante hasta, para las pruebas)."""
        last_scan = -math.inf
        while (hasta is None or time.monotonic() < hasta) and not self.salir:
            if self.al_esperar:
                self.al_esperar()
            now = time.monotonic()
            self.check_learning()
            if now - last_scan >= 1:
                last_scan = now
                if self.config_changed():
                    self.reload()
                self.scan()
            for p in list(self.players.values()):
                try:
                    p.leer()
                except OSError:
                    self.remove(p, gone=True)
            now = time.monotonic()
            timeout = last_scan + 1 - now
            for p in list(self.players.values()):
                timeout = min(timeout, p.tick(now))
            if owner := self.mouse_owner:
                self.mouse.velocity = owner.mouse_velocity(now)
                timeout = min(timeout, self.mouse.tick(now))
                if self.kb.visible:
                    self.kb.stick(*owner.mouse_stick, now)
                    timeout = min(timeout, self.kb.tick(now))
            # Despierta al menos cada 0,2 s para atender las teclas.
            self.esperar([p.wiimote.mando for p in self.players.values()], max(0.0, min(timeout, 0.2)))


# --- sonidos de los avisos --------------------------------------------------------------

# Windows solo reproduce WAV sin instalar nada (winsound): los sonidos incluidos (.ogg) tienen
# su copia en sonidos/wav/. Los del usuario, en su carpeta de sonidos, tienen que ser .wav.
SONIDOS_WAV = wg.Path(getattr(sys, "_MEIPASS", wg.Path(__file__).resolve().parent)) / "sonidos" / "wav"


def ruta_sonido(nombre):
    """El .wav que suena para un sonido de la configuración, o None."""
    if not nombre:
        return None
    propio = wg.sound_path(nombre)
    if propio and propio.suffix.lower() == ".wav":
        return propio
    copia = SONIDOS_WAV / (wg.Path(nombre).stem + ".wav")
    return copia if copia.is_file() else None


def sonar(nombre, reproducir=None):
    ruta = ruta_sonido(nombre)
    if ruta is None:
        return False
    try:
        if reproducir is None:
            import winsound
            reproducir = lambda r: winsound.PlaySound(str(r), winsound.SND_FILENAME | winsound.SND_ASYNC)  # noqa: E731
        reproducir(ruta)
        return True
    except (ImportError, RuntimeError, OSError):
        return False


def desconectar_ruta(ruta):
    """Apaga el Wiimote de una ruta HID cortándole el Bluetooth (para el apagado por inactividad)."""
    direccion = wp.mac_de_ruta(ruta)
    if not direccion:
        print("No se pudo saber la dirección Bluetooth del Wiimote")
        return False
    return wp.desconectar(wp.cargar_api(), direccion)


def esperar_windows(kernel32):
    def esperar(mandos, segundos):
        eventos = [m.lectura.hEvent for m in mandos if m.pendiente]
        if not eventos:
            time.sleep(segundos)
            return
        arreglo = (ctypes.c_void_p * len(eventos))(*eventos)
        kernel32.WaitForMultipleObjects(len(eventos), arreglo, False, int(segundos * 1000))
    return esperar


class Emparejador:
    """Empareja Wiimotes en otro hilo mientras el puente sigue atendiendo a los demás; los
    nuevos aparecen solos en el siguiente scan del puente."""

    def __init__(self, api):
        self.api, self.hilo = api, None

    def ocupado(self):
        return self.hilo is not None and self.hilo.is_alive()

    def empezar(self):
        if self.ocupado():
            print("Ya estoy buscando Wiimotes...")
            return
        self.hilo = threading.Thread(target=self._buscar, daemon=True)
        self.hilo.start()

    def _buscar(self):
        print("Buscando Wiimotes: pulsa el botón rojo SYNC, bajo la tapa de las pilas (puedes "
              "pulsarlo en varios a la vez)...", flush=True)
        sin_pin = set()
        try:
            emparejados = wp.emparejar(self.api, sin_pin=sin_pin)
        except OSError as err:
            print(f"No se pudo buscar ({err})")
            return
        if not emparejados:
            print("No apareció ningún Wiimote nuevo. Pulsa E para volver a buscar.")
        for direccion in sorted(emparejados):
            print(f"{direccion}: emparejado" + (" sin PIN (la próxima vez habrá que repetir SYNC)"
                                                 if direccion in sin_pin else
                                                 "; la próxima vez basta con pulsar un botón"))


class Tee:
    """Escribe en la consola y en el registro a la vez; en el registro, con la hora."""

    def __init__(self, consola, archivo):
        self.consola, self.archivo, self.inicio_linea = consola, archivo, True

    def write(self, texto):
        if self.consola:
            try:
                self.consola.write(texto)
            except (OSError, ValueError):
                pass
        for linea in texto.splitlines(keepends=True):
            if self.inicio_linea:
                self.archivo.write(time.strftime("%H:%M:%S "))
            self.archivo.write(linea)
            self.inicio_linea = linea.endswith("\n")
        return len(texto)

    def flush(self):
        for f in (self.consola, self.archivo):
            try:
                f and f.flush()
            except (OSError, ValueError):
                pass

    def isatty(self):
        return False


def abrir_registro():
    """Copia lo que sale en la consola a registro.txt. Devuelve (ruta, archivo) o (None, None)."""
    base = wg.Path(os.environ.get("LOCALAPPDATA") or wg.Path.home()) / "Wii Gamepad"
    try:
        base.mkdir(parents=True, exist_ok=True)
        ruta = base / "registro.txt"
        if ruta.exists():
            ruta.replace(base / "registro-anterior.txt")
        archivo = open(ruta, "w", encoding="utf-8", buffering=1)
    except OSError as err:
        print(f"No se pudo crear el registro ({err})")
        return None, None
    sys.stdout, sys.stderr = Tee(sys.stdout, archivo), Tee(sys.stderr, archivo)
    import platform
    print(f"Wii Gamepad {VERSION} · Windows {platform.version()} · Python {platform.python_version()}")
    return ruta, archivo


def volcar_hilos(archivo):
    """Anota en el registro en qué línea está cada hilo: sirve para ver dónde se colgó algo."""
    import faulthandler
    if archivo is None:
        print("No hay registro donde anotarlo")
        return
    print("--- Dónde está cada hilo ---")
    sys.stdout.flush()
    faulthandler.dump_traceback(file=archivo, all_threads=True)
    archivo.flush()
    print("--- (anotado en el registro) ---")


def teclas_consola(emparejador, bridge, registro=None):
    """Lee las teclas de la consola sin bloquear: E empareja, D anota los hilos, Q sale."""
    import msvcrt

    def atender():
        while msvcrt.kbhit():
            tecla = msvcrt.getwch().lower()
            if tecla == "e" and emparejador:
                emparejador.empezar()
            elif tecla == "d":
                volcar_hilos(registro)
            elif tecla == "q":
                bridge.salir = True
    return atender


def main():
    parser = argparse.ArgumentParser(description="Wii Gamepad en Windows: Wiimote -> mando de Xbox 360")
    parser.add_argument("--config", type=wg.Path, default=wg.CONFIG, help=f"archivo de configuración (def. {wg.CONFIG})")
    parser.add_argument("--perfil", help="perfil que usan los Wiimotes")
    parser.add_argument("--perfiles", action="store_true", help="listar los perfiles y salir")
    parser.add_argument("--estado", action="store_true", help="mostrar los Wiimotes que conoce Windows y salir")
    parser.add_argument("--olvidar", action="store_true", help="quitar de Windows los Wiimotes guardados y salir")
    parser.add_argument("--pin-ex", action="store_true", help="probar la forma Ex del PIN al emparejar (en pruebas)")
    args = parser.parse_args()

    cfg = wg.load_config(args.config)
    if args.perfiles:
        for nombre in cfg["profiles"]:
            print(("* " if nombre == cfg["active"] else "  ") + nombre)
        return
    if args.perfil:
        if args.perfil not in cfg["profiles"]:
            parser.exit(1, f"Perfil desconocido. Disponibles: {', '.join(cfg['profiles'])}\n")
        cfg["active"] = args.perfil
        wg.save_config(cfg, args.config)
    if sys.platform != "win32":
        parser.exit(1, "Esto solo funciona en Windows.\n")
    if args.estado or args.olvidar:
        api = wp.cargar_api()
        if args.olvidar:
            print(f"Wiimotes olvidados: {wp.quitar(api, lambda d: d.fRemembered)}")
        print("\n".join(wp.estado(api)) or "Windows no conoce ningún Wiimote")
        return

    ruta_registro, registro = abrir_registro()
    wp.USAR_PIN_EX = args.pin_ex
    try:
        import vgamepad  # noqa: F401
    except ImportError:
        parser.exit(1, "Falta vgamepad. Instálalo con:  python -m pip install vgamepad\n")
    try:
        pad = PadWindows(1)
    except Exception as err:
        parser.exit(1, f"No se pudo crear el mando virtual ({err}).\n"
                       "Instala ViGEmBus: https://github.com/nefarius/ViGEmBus/releases y reinicia.\n")
    hid, setupapi, kernel32 = wp.cargar_hid()
    bridge = BridgeWindows(pad, MouseWindows(), args.config,
                           rutas=lambda: wp.rutas_hid(hid, setupapi),
                           abrir=lambda ruta: wp.abrir_wiimote(hid, kernel32, ruta),
                           esperar=esperar_windows(kernel32), desconectar=desconectar_ruta,
                           identificar=wp.mac_de_ruta)
    combo = wg.MOUSE_COMBOS.get(cfg["mouse_combo"], wg.MOUSE_COMBOS["none"])[1]
    print(f"Configuración: {args.config}")
    if ruta_registro:
        print(f"Registro: {ruta_registro}")
    print(f"Modo mouse: {combo}")
    emparejador = None
    try:
        api = wp.cargar_api()
        if next(wp.radios(api), None):
            emparejador = Emparejador(api)
        else:
            print("No hay ningún adaptador Bluetooth encendido: enciéndelo para usar los Wiimotes.")
    except OSError as err:
        print(f"No se pudo usar el Bluetooth de Windows ({err})")
    bridge.al_esperar = teclas_consola(emparejador, bridge, registro)
    if emparejador:
        print("Teclas: E = emparejar un Wiimote · D = anotar diagnóstico · Q = salir")
        if not list(wp.wiimotes(api, 0)):
            emparejador.empezar()
        else:
            print("Esperando los Wiimotes (pulsa cualquier botón del mando)...")
    try:
        bridge.run()
    except KeyboardInterrupt:
        pass
    finally:
        bridge.close()


def main_empaquetado():
    """Abierto con doble clic (el .exe), que la consola no se cierre antes de leer el error."""
    try:
        main()
    except SystemExit as salida:
        if salida.code:
            input("\nPulsa Enter para cerrar...")
        raise
    except Exception:
        import traceback
        traceback.print_exc()
        input("\nAlgo falló. Pulsa Enter para cerrar...")
        raise


if __name__ == "__main__":
    main_empaquetado() if getattr(sys, "frozen", False) else main()
