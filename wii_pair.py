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

import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x01|\x02")
PROMPT = re.compile(r"^\[[^\]]*\]>\s*")
MAC = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", re.I)
DEVICE = re.compile(r"\[(?:NEW|CHG)\] Device ((?:[0-9A-F]{2}:){5}[0-9A-F]{2})\s*(.*)", re.I)
# Clase de dispositivo de los Wiimotes: periférico, joystick (0x2504; algunos dan 0x0504)
WIIMOTE_CLASSES = ("0x00002504", "0x00000504", "0x2504", "0x0504")

SYNC_HINT = "Abre la tapa de las pilas y presiona el botón rojo SYNC (los LEDs parpadean)"
HID_UUID = "00001124"  # Human Interface Device: sin él, BlueZ rechaza la conexión de 1+2

# Todo lo que se habla con bluetoothctl, para ver después por qué falló. None = no guardar.
LOG = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "wii-gamepad" / "emparejar.log"
LOG_MAX = 512 * 1024


def _log_file():
    if LOG is None:
        return None
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        if LOG.exists() and LOG.stat().st_size > LOG_MAX:
            LOG.replace(LOG.with_suffix(".log.1"))
        f = open(LOG, "a", encoding="utf-8")
        f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
        return f
    except OSError:
        return None


# --- el adaptador ------------------------------------------------------------------
# Las apps de Bluetooth (GNOME, KDE, Blueman…) solo son ventanas sobre el mismo servicio,
# bluetoothd (BlueZ). Por eso se le habla directo a él y da igual cuál use cada quien.
OK, APAGADO, BLOQUEADO, BLOQUEO_FISICO, SIN_SERVICIO, SIN_ADAPTADOR, SIN_BLUEZ = (
    "ok", "apagado", "bloqueado", "bloqueo-fisico", "sin-servicio", "sin-adaptador", "sin-bluez")

ADAPTER_TEXT = {
    APAGADO: "El Bluetooth está apagado",
    BLOQUEADO: "El Bluetooth está desactivado (modo avión o el interruptor del sistema)",
    BLOQUEO_FISICO: "El Bluetooth está apagado con un interruptor o tecla de la laptop (Fn): actívalo ahí",
    SIN_SERVICIO: "El servicio de Bluetooth (bluetoothd) no está corriendo",
    SIN_ADAPTADOR: "No se encontró ningún adaptador Bluetooth",
    SIN_BLUEZ: "No se encontró bluetoothctl (instala BlueZ)",
}
FIXABLE = (APAGADO, BLOQUEADO, SIN_SERVICIO)


def _run(cmd, timeout=6):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout + r.stderr
    except FileNotFoundError:
        return None, ""
    except subprocess.TimeoutExpired:
        return -1, ""


def adapter_status(run=_run):
    """Una de las constantes de arriba: si se puede emparejar ya (OK) o qué lo impide."""
    if not shutil.which("bluetoothctl") and run is _run:
        return SIN_BLUEZ
    code, out = run(["rfkill", "list", "bluetooth"])
    if code == 0:
        if "Hard blocked: yes" in out:
            return BLOQUEO_FISICO
        if "Soft blocked: yes" in out:
            return BLOQUEADO
    code, out = run(["systemctl", "is-active", "bluetooth.service"])
    if code is not None and code != 0 and out.strip() in ("inactive", "failed", "activating", "deactivating"):
        return SIN_SERVICIO
    code, out = run(["bluetoothctl", "show"], 5)
    if code is None:
        return SIN_BLUEZ
    if code == -1 or "Waiting to connect" in out:
        return SIN_SERVICIO
    if "No default controller" in out or "Controller" not in out:
        return SIN_ADAPTADOR
    if "Powered: no" in out:
        return APAGADO
    return OK


def turn_on(status=None, run=_run, sleep=time.sleep):
    """Enciende el Bluetooth (o arranca su servicio, pidiendo la contraseña con pkexec).
    Devuelve (True, "") o (False, motivo)."""
    status = status or adapter_status(run)
    if status == SIN_SERVICIO:
        code, out = run(["pkexec", "systemctl", "enable", "--now", "bluetooth.service"], 120)
        if code != 0:
            return False, "No se pudo arrancar el servicio de Bluetooth" + (" (cancelado)" if code in (126, 127) else "")
        sleep(2)
        status = adapter_status(run)
    if status == BLOQUEADO:
        run(["rfkill", "unblock", "bluetooth"])
        sleep(1.5)  # el adaptador tarda un momento en volver a aparecer
        status = adapter_status(run)
    for _ in range(5):
        if status == OK:
            return True, ""
        if status != APAGADO:
            break
        run(["bluetoothctl", "power", "on"], 8)
        sleep(1)
        status = adapter_status(run)
    return (True, "") if status == OK else (False, ADAPTER_TEXT.get(status, "No se pudo encender el Bluetooth"))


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

    def __init__(self, cancel=None, spawn=None, log=None):
        self.cancel = cancel or threading.Event()
        self.log = log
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
                self._write("<", line)
                self.lines.put(line)
        self.lines.put(None)

    def _write(self, mark, text):
        if self.log:
            try:
                self.log.write(f"{time.strftime('%H:%M:%S')} {mark} {text}\n")
                self.log.flush()
            except (OSError, ValueError):
                pass

    def send(self, cmd):
        self._write(">", cmd)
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

    def note(self, text):
        self._write("#", text)

    def has_hid(self, mac, timeout=1.5):
        """True si BlueZ ya conoce el servicio HID del Wiimote (lo pregunta con info)."""
        self.send(f"info {mac}")
        def test(line):
            if line.startswith("[") and mac not in line.upper():  # aviso de otro aparato
                return None
            return True if HID_UUID in line or "Human Interface" in line else None
        return bool(self.wait(test, timeout))

    def close(self):
        self.send("scan off")
        self.send("quit")
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        if self.log:
            self.log.close()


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


def _friendly(result):
    """El error de bluetoothctl en palabras."""
    text = str(result or "")
    if "AuthenticationRejected" in text or "AuthenticationFailed" in text:
        return ("El Wiimote rechazó el emparejado. Usa el botón rojo SYNC (no 1+2): "
                "presiónalo justo antes de darle Reintentar")
    if "AuthenticationTimeout" in text or "ConnectionAttemptFailed" in text or "Page Timeout" in text:
        return "El Wiimote dejó de responder. Acércalo, presiona SYNC otra vez y dale Reintentar"
    return f"No se pudo emparejar ({text or 'sin respuesta'})"


def pair(mac=None, status=print, cancel=None, search_time=60, spawn=None, services_time=8):
    """Olvida el Wiimote mac (si se da), lo busca, lo empareja, espera a que BlueZ lea su
    servicio HID, lo marca de confianza y lo conecta. status(texto) recibe el progreso.
    Devuelve (True, mac) o (False, motivo)."""
    mac = mac.upper() if mac and MAC.fullmatch(mac) else None
    log = _log_file()
    try:
        ctl = Ctl(cancel, spawn, log)
    except OSError:
        if log:
            log.close()
        return False, "No se encontró bluetoothctl (instala BlueZ)"
    try:
        ctl.note(f"emparejar {mac or '(nuevo)'}")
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
        status("Emparejando…")
        result = None
        for attempt in range(2):  # a veces el primer intento llega justo cuando el Wiimote se aburre
            ctl.send(f"pair {found}")
            result = ctl.wait(_outcome(("Pairing successful", "AlreadyExists"),
                                       ("Failed to pair", "not available"), found), 25)
            if result is True:
                break
            ctl.note(f"pair falló: {result}")
            if attempt == 0:
                status("Reintentando… presiona SYNC otra vez si los LEDs dejaron de parpadear")
                time.sleep(1)
        if result is not True:
            return False, _friendly(result)
        ctl.send(f"trust {found}")
        ctl.wait(_outcome(("trust succeeded", "Trusted: yes"), ("Failed to set trusted", "not available"), found), 5)

        # BlueZ lee los servicios del Wiimote (SDP) justo después de emparejar. Sin el HID,
        # 1+2 nunca conecta: por eso se espera a tenerlo antes de dar nada por bueno.
        status("Leyendo el Wiimote…")
        end = time.monotonic() + services_time
        hid = False
        while not (hid := ctl.has_hid(found)) and time.monotonic() < end:
            pass
        ctl.note(f"HID conocido: {hid}")

        status("Conectando…")
        connected = None
        for attempt in range(3):  # connect también lee los servicios si faltaban
            ctl.send(f"connect {found}")
            connected = ctl.wait(_outcome(("Connection successful", "AlreadyConnected"),
                                          ("Failed to connect",), found), 15)
            if connected is True:
                break
            ctl.note(f"connect falló: {connected}")
            time.sleep(1)
        if connected is True:
            return True, found
        if hid or ctl.has_hid(found):
            return False, "Quedó emparejado pero no conectó: presiona 1+2 para conectarlo"
        return False, ("Se emparejó, pero el Wiimote se apagó antes de dar sus datos. "
                       "Presiona SYNC otra vez y dale Reintentar")
    except Cancelled:
        ctl.note("cancelado")
        return False, "Cancelado"
    finally:
        ctl.close()


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    mac = args[0] if args else None
    if mac and not MAC.fullmatch(mac):
        print(f"«{mac}» no es una dirección Bluetooth (XX:XX:XX:XX:XX:XX)")
        return 2
    state = adapter_status()
    if state != OK:
        if state not in FIXABLE:
            print(ADAPTER_TEXT[state])
            return 1
        print(ADAPTER_TEXT[state] + ": encendiéndolo…", flush=True)
        ok, why = turn_on(state)
        if not ok:
            print(why)
            return 1
    try:
        ok, info = pair(mac, status=lambda s: print(s, flush=True))
    except KeyboardInterrupt:
        return 130
    print(f"Listo: {info} emparejado. Desde ahora basta con 1+2." if ok else info)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
