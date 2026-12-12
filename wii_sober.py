#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Roblox en Linux (Sober): que acepte mandos.

Sober trae apagada su opción «allow_gamepad_permission» y así ignora cualquier mando, real
o virtual, aunque el flatpak tenga acceso a /dev/input. Este módulo la revisa y la activa.

Su config.json empieza con comentarios // (no es JSON válido), así que solo se cambia esa
línea y se deja el resto tal cual. Sober lee el archivo al arrancar: si está abierto, hay
que reiniciarlo, y como podría reescribirlo al cerrarse, se vuelve a aplicar entonces.

Uso: wii_sober.py [--enable]   (sin opciones solo dice el estado)
"""

import os
import re
import shutil
import sys
from pathlib import Path

APP_ID = "org.vinegarhq.Sober"
CONFIG = Path.home() / ".var/app" / APP_ID / "config/sober/config.json"
BACKUP_SUFFIX = ".antes-de-wii-gamepad"
PENDING_SUFFIX = ".wii-gamepad-reaplicar"  # se activó con Sober abierto: repetir al cerrarse
OPTION = re.compile(r'("allow_gamepad_permission"\s*:\s*)(true|false)')
FIRST_KEY = re.compile(r"^(\s*)\{\s*$", re.M)

# Estados
MISSING, OFF, ON = "missing", "off", "on"  # MISSING: Sober no instalado o nunca abierto


def status(path=CONFIG):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return MISSING
    m = OPTION.search(text)
    return ON if m and m.group(2) == "true" else OFF  # sin la opción, Sober usa false


def pending_path(path=CONFIG):
    return Path(path).with_name(Path(path).name + PENDING_SUFFIX)


def enable(path=CONFIG, is_running=None):
    """Activa la opción. Devuelve True si quedó activada (o ya lo estaba). Guarda una copia
    del archivo original la primera vez. Si Sober está abierto, deja anotado que hay que
    repetirlo cuando se cierre (lo hace el Watcher del puente)."""
    path = Path(path)
    if (is_running or running)():
        try:
            pending_path(path).touch()
        except OSError:
            pass
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    if OPTION.search(text):
        new = OPTION.sub(r"\1true", text, count=1)
    else:  # versión de Sober que no la escribió: se agrega como primera clave
        m = FIRST_KEY.search(text)
        if not m:
            return False
        new = text[:m.end()] + f'\n{m.group(1)}    "allow_gamepad_permission": true,' + text[m.end():]
    if new == text:
        return True
    try:
        backup = path.with_name(path.name + BACKUP_SUFFIX)
        if not backup.exists():
            shutil.copy2(path, backup)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(new, encoding="utf-8")
        tmp.replace(path)
    except OSError:
        return False
    return status(path) == ON


def running(proc=Path("/proc")):
    """¿Está abierto Sober? (sus procesos se llaman «sober»)."""
    try:
        entries = os.listdir(proc)
    except OSError:
        return False
    for pid in entries:
        if pid.isdigit():
            try:
                if (proc / pid / "comm").read_text().strip() == "sober":
                    return True
            except OSError:
                pass
    return False


class Watcher:
    """Para el puente: avisa una vez cada vez que se abre Sober con los mandos apagados y,
    si se activaron con Sober abierto, lo vuelve a aplicar cuando se cierra.

    check() devuelve el evento: "opened-off" (avisar), "closed-fixed" (se reaplicó al
    cerrarse) o None."""

    def __init__(self, path=CONFIG, is_running=running):
        self.path, self.is_running = path, is_running
        self.was_running = None

    def check(self):
        now = self.is_running()
        before, self.was_running = self.was_running, now
        if now and not before and status(self.path) == OFF:
            return "opened-off"
        pending = pending_path(self.path)
        if before and not now and pending.exists():
            pending.unlink(missing_ok=True)
            if status(self.path) == OFF:
                enable(self.path, lambda: False)
            return "closed-fixed"
        return None


def main(argv=sys.argv[1:]):
    st = status()
    if st == MISSING:
        print("Sober no tiene configuración todavía (no está instalado o no se ha abierto).")
        return 0
    if "--enable" in argv and st == OFF:
        if not enable():
            print(f"No se pudo cambiar {CONFIG}")
            return 1
        st = ON
        if running():
            print("Mandos activados en Sober. Cierra y vuelve a abrir Roblox para que los use.")
            return 0
    print("Sober acepta mandos." if st == ON else "Sober tiene los mandos desactivados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
