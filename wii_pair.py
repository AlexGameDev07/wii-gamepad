#!/usr/bin/env python3
"""Empareja (o vuelve a emparejar) un Wiimote con bluetoothctl.

Hace falta cuando el Wiimote se sincronizó con una Wii: la clave que guarda BlueZ ya no
sirve, 1+2 deja de conectar y había que ir a Bluetooth, olvidarlo y emparejarlo otra vez.
Esto hace lo mismo solo: lo olvida, busca el Wiimote mientras se aprieta el botón rojo
SYNC, lo empareja (el PIN lo pone el plugin wiimote de BlueZ), lo marca de confianza para
que luego baste 1+2 y lo conecta.

    python3 wii_pair.py               # empareja un Wiimote nuevo
    python3 wii_pair.py D8:6B:...     # vuelve a emparejar ese
"""

import queue
import re
import subprocess
import sys
import threading
import time

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x01|\x02")
PROMPT = re.compile(r"^\[[^\]]*\]>\s*")
MAC = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", re.I)
DEVICE = re.compile(r"\[(?:NEW|CHG)\] Device ((?:[0-9A-F]{2}:){5}[0-9A-F]{2})\s*(.*)", re.I)
# Clase de dispositivo de los Wiimotes: periférico, joystick (0x2504; algunos dan 0x0504)
WIIMOTE_CLASSES = ("0x00002504", "0x00000504", "0x2504", "0x0504")

SYNC_HINT = "Abre la tapa de las pilas y presiona el botón rojo SYNC (los LEDs parpadean)"


def clean(line):
    """Quita colores, el prompt y espacios de una línea de bluetoothctl."""
    line = ANSI.sub("", line).strip()
    while PROMPT.match(line):
        line = PROMPT.sub("", line, count=1).strip()
    return line


def wiimote_in(line, mac=None):
    """La dirección del Wiimote que anuncia esta línea, o None. Con mac, solo esa."""
    m = DEVICE.search(line)
    if not m:
        return None
    found, rest = m.group(1).upper(), m.group(2)
    if mac:
        return found if found == mac.upper() else None
    if "RVL-CNT" in rest or "Nintendo" in rest or any(c in rest for c in WIIMOTE_CLASSES):
        return found
    return None


class Cancelled(Exception):
    pass


class Ctl:
    """Una sesión de bluetoothctl a la que se le escriben órdenes y se leen las respuestas."""

    def __init__(self, cancel=None, spawn=None):
        self.cancel = cancel or threading.Event()
        self.proc = (spawn or self._spawn)()
        self.lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    @staticmethod
    def _spawn():
        return subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, bufsize=1)

    def _read(self):
        for raw in self.proc.stdout:
            line = clean(raw)
            if line:
                self.lines.put(line)
        self.lines.put(None)

    def send(self, cmd):
        try:
            self.proc.stdin.write(cmd + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):
            pass

    def wait(self, test, timeout):
        """Lee líneas hasta que test(línea) dé algo distinto de None; lo devuelve, o None al
        acabarse el tiempo."""
        end = time.monotonic() + timeout
        while (left := end - time.monotonic()) > 0:
            if self.cancel.is_set():
                raise Cancelled
            try:
                line = self.lines.get(timeout=min(left, 0.2))
            except queue.Empty:
                continue
            if line is None:  # bluetoothctl se cerró
                return None
            result = test(line)
            if result is not None:
                return result
        return None

    def close(self):
        self.send("scan off")
        self.send("quit")
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def _outcome(ok_words, fail_words, mac):
    """Prueba para Ctl.wait: True si sale bien, la línea si falla. Los avisos de cambio
    ([CHG]/[DEL] Device …) solo cuentan si son de ese Wiimote, no de otro aparato."""
    def test(line):
        if line.startswith(("[CHG]", "[DEL]", "[NEW]")) and mac not in line.upper():
            return None
        if any(w in line for w in ok_words):
            return True
        if any(w in line for w in fail_words):
            return line
        return None
    return test


def pair(mac=None, status=print, cancel=None, search_time=60, spawn=None):
    """Olvida el Wiimote mac (si se da), lo busca, lo empareja, lo marca de confianza y lo
    conecta. status(texto) recibe el progreso. Devuelve (True, mac) o (False, motivo)."""
    mac = mac.upper() if mac and MAC.fullmatch(mac) else None
    try:
        ctl = Ctl(cancel, spawn)
    except OSError:
        return False, "No se encontró bluetoothctl (instala BlueZ)"
    try:
        ctl.send("power on")
        if mac:
            status("Olvidando el emparejado anterior…")
            ctl.send(f"remove {mac}")
            ctl.wait(_outcome(("has been removed", "Device removed", "[DEL] Device"),
                              ("not available", "Failed to remove"), mac), 6)
        status(SYNC_HINT)
        ctl.send("scan on")
        found = ctl.wait(lambda line: wiimote_in(line, mac), search_time)
        if not found:
            return False, ("No apareció el Wiimote. Presiona el botón rojo SYNC y vuelve a intentarlo"
                           if not mac else
                           f"No apareció {mac}. Presiona el botón rojo SYNC y vuelve a intentarlo")
        ctl.send("scan off")
        status(f"Emparejando {found}…")
        result = None
        for _ in range(2):  # a veces el primer intento llega justo cuando el Wiimote se aburre
            ctl.send(f"pair {found}")
            result = ctl.wait(_outcome(("Pairing successful", "AlreadyExists", "Paired: yes"),
                                       ("Failed to pair", "not available"), found), 20)
            if result is True:
                break
            status("Reintentando… mantén el Wiimote cerca y presiona SYNC otra vez si dejó de parpadear")
        if result is not True:
            return False, f"No se pudo emparejar ({result or 'sin respuesta'})"
        ctl.send(f"trust {found}")
        ctl.wait(_outcome(("trust succeeded", "Trusted: yes"), ("Failed to set trusted", "not available"), found), 5)
        status("Conectando…")
        ctl.send(f"connect {found}")
        connected = ctl.wait(_outcome(("Connection successful", "AlreadyConnected", "Connected: yes"),
                                      ("Failed to connect",), found), 15)
        if connected is not True:
            return False, "Quedó emparejado pero no conectó: presiona 1+2 para conectarlo"
        return True, found
    except Cancelled:
        return False, "Cancelado"
    finally:
        ctl.close()


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    mac = args[0] if args else None
    if mac and not MAC.fullmatch(mac):
        print(f"«{mac}» no es una dirección Bluetooth (XX:XX:XX:XX:XX:XX)")
        return 2
    try:
        ok, info = pair(mac, status=lambda s: print(s, flush=True))
    except KeyboardInterrupt:
        return 130
    print(f"Listo: {info} emparejado. Desde ahora basta con 1+2." if ok else info)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
