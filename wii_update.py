#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Avisa de versiones nuevas y actualiza la instalación hecha con install.sh.

Solo cuentan las versiones publicadas en GitHub desde main (la última release que no sea
borrador ni prerelease). Actualizar baja el código de esa release, prueba la contraseña y
corre su install.sh; su sudo recibe la contraseña con SUDO_ASKPASS, así no hace falta terminal.
Si la app vino en un paquete (AUR…) o corre desde una copia de git, solo se avisa.
"""

import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

import wii_news

REPO = "AlexGameDev07/wii-gamepad"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE = f"https://github.com/{REPO}/releases/latest"
HERE = Path(__file__).resolve().parent
LOG = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "wii-gamepad" / "actualizar.log"
SERVICE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd/user/wii-gamepad.service"

# Cómo se instaló esta copia
SCRIPT, PACKAGE, DEV = "script", "package", "dev"


def version_tuple(text):
    """«v1.10» -> (1, 10); lo que no sea número se ignora."""
    return tuple(int(n) for n in re.findall(r"\d+", text or ""))


def newer(remote, local=wii_news.VERSION):
    return bool(version_tuple(remote)) and version_tuple(remote) > version_tuple(local)


def install_kind(here=HERE):
    if (here / ".git").exists():
        return DEV  # quien programa actualiza con git
    if str(here).startswith(("/usr/", "/opt/")):
        return PACKAGE  # lo actualiza el gestor de paquetes
    return SCRIPT


def latest(timeout=6, fetch=None):
    """La última versión de main en GitHub: {"version", "tarball", "notes", "url"}, o None si
    no hay red, no hay releases o la última no viene de main."""
    try:
        if fetch:
            data = fetch()
        else:
            req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json",
                                                       "User-Agent": "wii-gamepad-updater"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.load(r)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    if data.get("target_commitish", "main") != "main":
        return None
    tag = data.get("tag_name") or ""
    if not version_tuple(tag) or not data.get("tarball_url"):
        return None
    assets = {a["name"]: {"url": a["browser_download_url"], "size": a.get("size") or 0}
              for a in data.get("assets") or [] if isinstance(a, dict) and a.get("name")
              and str(a.get("browser_download_url", "")).startswith(f"https://github.com/{REPO}/")}
    return {"version": tag.lstrip("vV"), "tarball": data["tarball_url"],
            "notes": (data.get("body") or "").strip(), "url": data.get("html_url") or PAGE, "assets": assets}


WINDOWS_INSTALLER = re.compile(r"^WiiGamepad-[\w.]+-instalador\.exe$")


def windows_installer(info):
    """El instalador de Windows de esa versión ({"name", "url", "size"}) o None si aún no está
    (lo sube GitHub Actions unos minutos después de publicar la release)."""
    for name, asset in (info or {}).get("assets", {}).items():
        if WINDOWS_INSTALLER.match(name):
            return {"name": name, **asset}
    return None


def download(url, dest, progress=None, size=0, opener=urllib.request.urlopen):
    """Baja url a dest; progress(0..1) si se sabe el tamaño. Si el tamaño no coincide con el
    esperado, falla (OSError) y no deja el archivo a medias."""
    req = urllib.request.Request(url, headers={"User-Agent": "wii-gamepad-updater"})
    dest = Path(dest)
    part = dest.with_name(dest.name + ".part")
    try:
        with opener(req, timeout=60) as r, open(part, "wb") as f:
            total = size or int(r.headers.get("Content-Length") or 0)
            done = 0
            while chunk := r.read(64 * 1024):
                f.write(chunk)
                done += len(chunk)
                if progress and total:
                    progress(min(done / total, 1.0))
        if size and part.stat().st_size != size:
            raise OSError(f"la descarga quedó incompleta ({part.stat().st_size} de {size} bytes)")
        part.replace(dest)
    finally:
        part.unlink(missing_ok=True)
    return dest


def check(fetch=None):
    """La versión nueva si la hay (ver latest), o None."""
    info = latest(fetch=fetch)
    return info if info and newer(info["version"]) else None


# --- actualizar ---------------------------------------------------------------------
def password_ok(password, run=subprocess.run):
    """Si la contraseña sirve para sudo (sin dejarla guardada)."""
    try:
        r = run(["sudo", "-S", "-k", "-p", "", "-v"], input=password + "\n", capture_output=True,
                text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def _extract(tarball, dest):
    with tarfile.open(tarball) as tar:
        try:
            tar.extractall(dest, filter="data")  # nada fuera de dest ni enlaces raros
        except TypeError:  # Python < 3.12
            for m in tar.getmembers():
                if m.name.startswith("/") or ".." in Path(m.name).parts or m.issym() or m.islnk():
                    raise OSError(f"archivo sospechoso en la descarga: {m.name}")
            tar.extractall(dest)
    roots = [p for p in Path(dest).iterdir() if p.is_dir()]
    if len(roots) != 1 or not (roots[0] / "install.sh").is_file():
        raise OSError("la descarga no trae install.sh")
    return roots[0]


def update(info, password, status=print, download=None, run=None):
    """Baja la versión info (de check) y la instala con su install.sh. status(texto) recibe el
    progreso. Devuelve (True, "") o (False, motivo). El registro queda en LOG."""
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as log, tempfile.TemporaryDirectory(prefix="wii-gamepad-") as tmp:
        log.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} {wii_news.VERSION} -> {info['version']} =====\n")
        tmp = Path(tmp)
        try:
            status("Descargando la versión nueva…")
            tarball = tmp / "wii-gamepad.tar.gz"
            if download:
                download(info["tarball"], tarball)
            else:
                req = urllib.request.Request(info["tarball"], headers={"User-Agent": "wii-gamepad-updater"})
                with urllib.request.urlopen(req, timeout=60) as r, open(tarball, "wb") as f:
                    shutil.copyfileobj(r, f)
            src = _extract(tarball, tmp / "src")
        except (OSError, tarfile.TarError) as err:
            log.write(f"descarga: {err}\n")
            return False, f"No se pudo descargar ({err})"

        # sudo -A en todo install.sh: un «sudo» propio delante en el PATH y un askpass que
        # devuelve la contraseña desde el entorno de este proceso (no se escribe en disco)
        bindir = tmp / "bin"
        bindir.mkdir()
        askpass = bindir / "askpass"
        askpass.write_text('#!/bin/sh\nprintf "%s\\n" "$WII_GAMEPAD_PW"\n')
        real_sudo = shutil.which("sudo") or "/usr/bin/sudo"
        wrapper = bindir / "sudo"
        wrapper.write_text(f'#!/bin/sh\nexec "{real_sudo}" -A "$@"\n')
        for f in (askpass, wrapper):
            f.chmod(0o700)
        env = os.environ | {"SUDO_ASKPASS": str(askpass), "WII_GAMEPAD_PW": password,
                            "PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}"}
        args = ["bash", str(src / "install.sh")] + (["--service"] if SERVICE.exists() else [])
        status("Instalando…")
        try:
            proc = (run or subprocess.Popen)(args, cwd=src, env=env, stdin=subprocess.DEVNULL,
                                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in proc.stdout:
                line = re.sub(r"\x1b\[[0-9;]*m", "", line).rstrip()
                log.write(line + "\n")
                if line.startswith("==>"):
                    status(line[3:].strip())
            code = proc.wait()
        except OSError as err:
            log.write(f"install.sh: {err}\n")
            return False, f"No se pudo instalar ({err})"
        if code != 0:
            return False, f"La instalación falló (código {code}). Detalles en {LOG}"
        return True, ""


def restart_bridge():
    """Reinicia el puente si corre como servicio, para que use el código nuevo."""
    subprocess.run(["systemctl", "--user", "try-restart", "wii-gamepad.service"],
                   capture_output=True, timeout=15)
