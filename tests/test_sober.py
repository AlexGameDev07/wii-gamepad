#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Prueba la revisión y activación de los mandos en Sober (Roblox) con archivos de prueba.

    python3 tests/test_sober.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import wii_sober as ws  # noqa: E402

# Como lo deja Sober 1.8: comentarios // arriba (no es JSON válido)
REAL = """// !!! STOP !!!
// This file is not meant to be edited by hand unless you know what you're doing.
{
    "allow_gamepad_permission": false,
    "close_on_leave": false,
    "discord_rpc_enabled": true,
    "fflags": {
        "FFlagExample": true
    },
    "touch_mode": "off",
    "use_opengl": false
}
"""


class Sober(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.cfg = Path(self.dir.name) / "config.json"
        self.cfg.write_text(REAL)

    def tearDown(self):
        self.dir.cleanup()

    def test_sin_archivo(self):
        self.assertEqual(ws.status(self.cfg.with_name("no.json")), ws.MISSING)
        self.assertFalse(ws.enable(self.cfg.with_name("no.json"), lambda: False))

    def test_activar_solo_cambia_esa_linea(self):
        self.assertEqual(ws.status(self.cfg), ws.OFF)
        self.assertTrue(ws.enable(self.cfg, lambda: False))
        self.assertEqual(ws.status(self.cfg), ws.ON)
        self.assertEqual(self.cfg.read_text(), REAL.replace('permission": false', 'permission": true'))
        backup = self.cfg.with_name("config.json" + ws.BACKUP_SUFFIX)
        self.assertEqual(backup.read_text(), REAL)  # copia del original
        self.assertFalse(ws.pending_path(self.cfg).exists())

    def test_ya_activado_no_toca_nada(self):
        on = REAL.replace('permission": false', 'permission": true')
        self.cfg.write_text(on)
        self.assertTrue(ws.enable(self.cfg, lambda: False))
        self.assertFalse(self.cfg.with_name("config.json" + ws.BACKUP_SUFFIX).exists())

    def test_sin_la_opcion_la_agrega(self):
        self.cfg.write_text(REAL.replace('    "allow_gamepad_permission": false,\n', ""))
        self.assertEqual(ws.status(self.cfg), ws.OFF)
        self.assertTrue(ws.enable(self.cfg, lambda: False))
        self.assertEqual(ws.status(self.cfg), ws.ON)
        self.assertIn('"close_on_leave": false', self.cfg.read_text())

    def test_abierto_se_reaplica_al_cerrar(self):
        abierto = [True]
        w = ws.Watcher(self.cfg, lambda: abierto[0])
        self.assertEqual(w.check(), "opened-off")  # se abre con los mandos apagados: avisar
        self.assertIsNone(w.check())  # solo una vez
        ws.enable(self.cfg, lambda: True)
        self.assertTrue(ws.pending_path(self.cfg).exists())
        self.cfg.write_text(REAL)  # Sober lo reescribe con lo que tenía en memoria
        abierto[0] = False
        self.assertEqual(w.check(), "closed-fixed")
        self.assertEqual(ws.status(self.cfg), ws.ON)
        self.assertFalse(ws.pending_path(self.cfg).exists())

    def test_abierto_con_mandos_no_avisa(self):
        self.cfg.write_text(REAL.replace('permission": false', 'permission": true'))
        abierto = [True]
        w = ws.Watcher(self.cfg, lambda: abierto[0])
        self.assertIsNone(w.check())
        abierto[0] = False
        self.assertIsNone(w.check())

    def test_proceso(self):
        with tempfile.TemporaryDirectory() as proc:
            (Path(proc) / "123").mkdir()
            (Path(proc) / "123" / "comm").write_text("bash\n")
            self.assertFalse(ws.running(Path(proc)))
            (Path(proc) / "456").mkdir()
            (Path(proc) / "456" / "comm").write_text("sober\n")
            self.assertTrue(ws.running(Path(proc)))


if __name__ == "__main__":
    unittest.main()
