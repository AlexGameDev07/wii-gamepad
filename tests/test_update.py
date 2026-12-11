#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Prueba el aviso de versiones nuevas y la actualización sin red ni sudo de verdad.

    python3 tests/test_update.py
"""
import io
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import wii_update as wu  # noqa: E402

RELEASE = {"tag_name": "v9.0", "tarball_url": "https://example.invalid/t.tar.gz", "target_commitish": "main",
           "draft": False, "prerelease": False, "body": "Cosas nuevas", "html_url": "https://example.invalid/r"}


class Versiones(unittest.TestCase):
    def test_comparar(self):
        self.assertTrue(wu.newer("1.10", "1.9"))
        self.assertTrue(wu.newer("v1.5", "1.4"))
        self.assertFalse(wu.newer("1.4", "1.4"))
        self.assertFalse(wu.newer("1.3", "1.4"))
        self.assertFalse(wu.newer("", "1.4"))

    def test_solo_main_y_publicadas(self):
        self.assertEqual(wu.latest(fetch=lambda: RELEASE)["version"], "9.0")
        for cambio in ({"draft": True}, {"prerelease": True}, {"target_commitish": "develop"}, {"tag_name": "nada"}):
            self.assertIsNone(wu.latest(fetch=lambda c=cambio: RELEASE | c), cambio)

    def test_sin_red(self):
        def falla():
            raise OSError("sin red")
        self.assertIsNone(wu.check(fetch=falla))

    def test_check(self):
        self.assertIsNotNone(wu.check(fetch=lambda: RELEASE))
        self.assertIsNone(wu.check(fetch=lambda: RELEASE | {"tag_name": "v0.1"}))

    def test_tipo_de_instalacion(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(wu.install_kind(Path(d)), wu.SCRIPT)
            (Path(d) / ".git").mkdir()
            self.assertEqual(wu.install_kind(Path(d)), wu.DEV)
        self.assertEqual(wu.install_kind(Path("/usr/share/wii-gamepad")), wu.PACKAGE)


def hacer_tarball(path, archivos):
    with tarfile.open(path, "w:gz") as tar:
        for nombre, texto in archivos.items():
            data = texto.encode()
            info = tarfile.TarInfo(nombre)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


class Actualizar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        wu.LOG = Path(self.tmp.name) / "actualizar.log"
        wu.SERVICE = Path(self.tmp.name) / "no-existe.service"

    def tearDown(self):
        self.tmp.cleanup()

    def correr(self, archivos, codigo=0):
        llamadas = []

        def download(_url, dest):
            hacer_tarball(dest, archivos)

        class Proc:
            def __init__(self, args, cwd, env, **_kw):
                llamadas.append((args, cwd, env))
                self.stdout = iter(["\x1b[1;34m==>\x1b[0m Instalando el programa\n", "otra línea\n"])

            def wait(self):
                return codigo

        textos = []
        ok, why = wu.update({"version": "9.0", "tarball": "x"}, "secreta", textos.append, download, Proc)
        return ok, why, llamadas, textos

    def test_instala_con_askpass(self):
        ok, why, llamadas, textos = self.correr({"wii-gamepad-9.0/install.sh": "echo hola"})
        self.assertTrue(ok, why)
        args, cwd, env = llamadas[0]
        self.assertEqual(args[0], "bash")
        self.assertTrue(args[1].endswith("install.sh"))
        self.assertEqual(env["WII_GAMEPAD_PW"], "secreta")
        self.assertTrue(env["PATH"].startswith(str(Path(env["SUDO_ASKPASS"]).parent)))
        self.assertIn("Instalando el programa", textos)
        self.assertNotIn("secreta", wu.LOG.read_text())

    def test_falla_la_instalacion(self):
        ok, why, _, _ = self.correr({"wii-gamepad-9.0/install.sh": "exit 1"}, codigo=3)
        self.assertFalse(ok)
        self.assertIn("3", why)

    def test_descarga_sin_install(self):
        ok, why, llamadas, _ = self.correr({"wii-gamepad-9.0/README.md": "x"})
        self.assertFalse(ok)
        self.assertEqual(llamadas, [])

    def test_rechaza_rutas_fuera(self):
        ok, _, llamadas, _ = self.correr({"../fuera.sh": "x", "wii-gamepad-9.0/install.sh": "x"})
        self.assertFalse(ok)
        self.assertEqual(llamadas, [])

    def test_contrasena(self):
        def run(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 0 if kw["input"] == "buena\n" else 1)
        self.assertTrue(wu.password_ok("buena", run))
        self.assertFalse(wu.password_ok("mala", run))



class InstaladorWindows(unittest.TestCase):
    URL = "https://github.com/AlexGameDev07/wii-gamepad/releases/download/v9.0/"

    def release(self, *nombres):
        return {"tag_name": "v9.0", "target_commitish": "main", "tarball_url": "https://x/t.tar.gz",
                "assets": [{"name": n, "browser_download_url": self.URL + n, "size": 5} for n in nombres]
                + [{"name": "malo-instalador.exe", "browser_download_url": "https://otro.sitio/x.exe"}]}

    def test_elige_el_instalador(self):
        info = wu.latest(fetch=lambda: self.release("wii-gamepad.tar.gz", "WiiGamepad-9.0-portatil.zip",
                                                     "WiiGamepad-9.0-instalador.exe"))
        self.assertEqual(wu.windows_installer(info),
                         {"name": "WiiGamepad-9.0-instalador.exe", "url": self.URL + "WiiGamepad-9.0-instalador.exe",
                          "size": 5})
        self.assertNotIn("malo-instalador.exe", info["assets"])  # solo lo que viene de este repo
        self.assertIsNone(wu.windows_installer(wu.latest(fetch=lambda: self.release("wii-gamepad.tar.gz"))))

    def test_descarga(self):
        import io

        class Resp(io.BytesIO):
            headers = {"Content-Length": "5"}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        with tempfile.TemporaryDirectory() as tmp:
            pasos = []
            dest = wu.download("https://x/u", Path(tmp) / "x.exe", pasos.append, 5, opener=lambda *a, **k: Resp(b"12345"))
            self.assertEqual(dest.read_bytes(), b"12345")
            self.assertEqual(pasos[-1], 1.0)
            with self.assertRaises(OSError):  # incompleta: no queda nada
                wu.download("https://x/u", Path(tmp) / "y.exe", size=9, opener=lambda *a, **k: Resp(b"123"))
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["x.exe"])


if __name__ == "__main__":
    unittest.main()
