#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Asistente para calibrar el puntero «apuntar» (Motion Plus), a pantalla completa.

Pasos, sin botones (las medidas se toman solas al quedarse quieto):
1. El Wiimote quieto sobre la mesa: su lectura en reposo (sesgo) y su ruido.
2. Tomarlo y alejarse a la distancia de juego.
3. Dos gestos, izquierda-derecha y arriba-abajo: qué eje del Motion Plus es cuál.
4. Cuatro dianas: los ángulos del Wiimote -> la pantalla. Se guarda al terminar.
5. Cinco dianas de puntería para ver qué tan preciso quedó, y uso libre.

Mientras está abierto, el puente suelta el Motion Plus (wii_gamepad.AIM_CALIBRATING).
"""

import json
import math
import os
import random
import threading
import time

import evdev
import gi
from evdev import ecodes as e

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

import wii_gamepad as wg  # noqa: E402
import wii_pointer as wp  # noqa: E402

PAUSE = 3.0      # s entre diana y diana antes de poder medir
STILL = 1.5      # s quieto para tomar la medida
STILL_DEG = 0.6  # «quieto»: el ángulo no cambió más que esto en STILL_WINDOW
STILL_WINDOW = 0.5
REST = 3.0       # s quieto sobre la mesa
REST_MAX = 4000  # unidades: si la lectura varía más, se movió
STEP_BACK = 10.0  # s para tomar el Wiimote y alejarse
GESTURE = 5.0    # s de cada gesto
TESTS = 5
RELEASE_WAIT = 6.0  # s esperando a que el puente suelte el Motion Plus


def motionplus_path(device_id):
    """El Motion Plus del Wiimote con ese identificador (su MAC), o None."""
    for path in evdev.list_devices():
        if (wg.sysfs(path, "name") or "").strip() == wg.MOTIONPLUS and wg.device_id(path) == device_id:
            return path
    return None


def monitors():
    """Las pantallas: [{connector, label, x, y, w, h}] y el tamaño del escritorio entero."""
    out = []
    for m in Gdk.Display.get_default().get_monitors():
        g = m.get_geometry()
        name = m.get_description() or m.get_model() or m.get_connector() or "Pantalla"
        out.append({"connector": m.get_connector() or "", "label": f"{name} ({g.width}×{g.height})",
                    "x": g.x, "y": g.y, "w": g.width, "h": g.height, "monitor": m})
    desk_w = max((o["x"] + o["w"] for o in out), default=1) - min((o["x"] for o in out), default=0)
    desk_h = max((o["y"] + o["h"] for o in out), default=1) - min((o["y"] for o in out), default=0)
    x0 = min((o["x"] for o in out), default=0)
    y0 = min((o["y"] for o in out), default=0)
    for o in out:  # relativo a la esquina del escritorio
        o["x"] -= x0
        o["y"] -= y0
    return out, desk_w, desk_h


class Reader:
    """Lee el Motion Plus en un hilo y pasa cada lectura (t, (rx, ry, rz)), sin datos basura."""

    def __init__(self, device_id, on_sample):
        self.device_id, self.on_sample = device_id, on_sample
        self.error = "Esperando el Motion Plus…"
        self.running = True
        self.dev = None
        threading.Thread(target=self.run, daemon=True).start()

    def open(self):
        end = time.monotonic() + RELEASE_WAIT
        while self.running:
            path = motionplus_path(self.device_id)
            if path:
                try:
                    dev = evdev.InputDevice(path)
                    dev.grab()  # que no llegue a juegos mientras se calibra
                    return dev
                except OSError:
                    self.error = "Esperando a que Wii Gamepad suelte el Motion Plus…"
            elif time.monotonic() > end:
                self.error = "No encuentro el Motion Plus de este Wiimote: ¿está encendido y con Motion Plus?"
            time.sleep(0.3)
        return None

    def run(self):
        while self.running:
            self.dev = self.open()
            if self.dev is None:
                return
            self.error = None
            median, v = wp.Median3(), {}
            try:
                for ev in self.dev.read_loop():
                    if not self.running:
                        break
                    if ev.type == e.EV_ABS:
                        v[ev.code] = ev.value
                    elif ev.type == e.EV_SYN and len(v) == 3:
                        self.on_sample(ev.timestamp(), median((v[e.ABS_RX], v[e.ABS_RY], v[e.ABS_RZ])))
            except OSError:  # se apagó: esperar a que vuelva
                self.error = "Se desconectó el Wiimote: presiona 1+2 para volver a conectarlo"
            self.close_dev()

    def close_dev(self):
        if self.dev:
            try:
                self.dev.ungrab()
            except OSError:
                pass
            self.dev.close()
            self.dev = None

    def stop(self):
        self.running = False


class Calibrator(Gtk.Window):
    """El asistente. on_saved(calib) se llama con la calibración nueva, para guardarla."""

    def __init__(self, parent, device_id, label, screen, desk, on_saved):
        super().__init__(title=f"Calibrar el puntero · {label}", transient_for=parent, modal=True)
        self.screen = {k: screen[k] for k in ("connector", "x", "y", "w", "h")}
        self.screen["desk_w"], self.screen["desk_h"] = desk
        self.on_saved = on_saved
        self.phase, self.phase_since, self.i = "rest", time.monotonic(), 0
        self.rest = []
        self.rest_since = None
        self.bias = None
        self.gesture = []
        self.energy_h = None
        self.engine = None
        self.angles = []
        self.pointer = None
        self.cursor = None
        self.history = []
        self.still_since = None
        self.progress = 0.0
        self.tests = [(random.uniform(0.1, 0.9), random.uniform(0.12, 0.88)) for _ in range(TESTS)]
        self.errors = []
        self.msg = ""
        self.lock = threading.Lock()
        self.mark_calibrating(True)
        self.reader = Reader(device_id, self.sample)
        area = Gtk.DrawingArea()
        area.set_draw_func(self.draw)
        self.area = area
        self.set_child(area)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", lambda _c, kv, *_: kv == Gdk.KEY_Escape and self.close())
        self.add_controller(keys)
        click = Gtk.GestureClick()
        click.connect("released", lambda *_: (self.phase == "fin" or self.reader.error) and self.close())
        area.add_controller(click)
        self.connect("close-request", self.closing)
        self.tick_id = GLib.timeout_add(16, self.tick)
        self.fullscreen_on_monitor(screen["monitor"])
        self.present()

    # --- puente ---------------------------------------------------------------------
    @staticmethod
    def mark_calibrating(on):
        try:
            if on:
                wg.AIM_CALIBRATING.parent.mkdir(parents=True, exist_ok=True)
                wg.AIM_CALIBRATING.write_text(json.dumps({"pid": os.getpid()}))
            else:
                wg.AIM_CALIBRATING.unlink(missing_ok=True)
        except OSError:
            pass

    def closing(self, *_):
        GLib.source_remove(self.tick_id)
        self.reader.stop()
        self.mark_calibrating(False)
        return False

    # --- lecturas (hilo del lector) -------------------------------------------------------
    def sample(self, t, raw):
        with self.lock:
            if self.phase == "rest":
                self.rest.append(raw)
            elif self.phase in ("gesture_h", "gesture_v") and self.bias:
                self.gesture.append([(raw[j] - self.bias[j]) / wp.UNITS_PER_DPS for j in range(3)])
            if self.engine:
                self.engine.sample(t, raw)

    # --- pasos ----------------------------------------------------------------------------
    def go(self, phase, sound="maximize_006.ogg"):
        self.phase, self.phase_since, self.i = phase, time.monotonic(), 0
        self.still_since, self.progress = None, 0.0
        if sound:
            wg.play_on_pc(sound)

    def tick(self):
        now = time.monotonic()
        if self.reader.error:
            self.area.queue_draw()
            return True
        with self.lock:
            if self.phase == "rest":
                self.step_rest(now)
            elif self.phase == "step_back" and now - self.phase_since >= STEP_BACK:
                self.gesture = []
                self.go("gesture_h", "switch_003.ogg")
            elif self.phase in ("gesture_h", "gesture_v") and now - self.phase_since >= GESTURE:
                self.step_gesture()
            elif self.phase in ("calib", "test"):
                self.step_target(now)
            if self.engine:
                self.history = [h for h in self.history if now - h[0] < STILL_WINDOW]
                self.history.append((now, self.engine.yaw, self.engine.pitch))
            if self.pointer:
                self.cursor = self.pointer.position(now)
        self.area.queue_draw()
        return True

    def step_rest(self, now):
        if now - self.phase_since < 1.0:  # que se asiente después de dejarlo
            self.rest = []
            return
        if self.rest and any(max(r[j] for r in self.rest) - min(r[j] for r in self.rest) > REST_MAX for j in range(3)):
            self.rest, self.rest_since = [], now
            self.msg = "Se movió: déjalo quieto sobre la mesa"
            return
        self.rest_since = self.rest_since or now
        self.progress = min(1.0, (now - self.rest_since) / REST)
        if self.progress >= 1.0 and len(self.rest) > 50:
            n = len(self.rest)
            self.bias = [sum(r[j] for r in self.rest) / n for j in range(3)]
            self.msg = ""
            self.go("step_back")

    def step_gesture(self):
        energy = [sum(g[j] ** 2 for g in self.gesture) / max(len(self.gesture), 1) for j in range(3)]
        self.gesture = []
        if self.phase == "gesture_h":
            self.energy_h = energy
            self.go("gesture_v", "switch_003.ogg")
            return
        yaw, pitch, sure = wp.detect_axes(self.energy_h, energy)
        if not sure:
            self.msg = "No distinguí bien los movimientos: repitámoslos un poco más amplios"
            self.go("gesture_h", "bong_001.ogg")
            return
        self.msg = ""
        self.engine = wp.Engine((yaw, pitch), self.bias)
        self.angles = []
        self.go("calib")

    def still(self):
        if len(self.history) < 5:
            return False
        ys = [h[1] for h in self.history]
        ps = [h[2] for h in self.history]
        return max(ys) - min(ys) < STILL_DEG and max(ps) - min(ps) < STILL_DEG

    def step_target(self, now):
        if now - self.phase_since < PAUSE or not self.still():
            self.still_since, self.progress = None, 0.0
            return
        self.still_since = self.still_since or now
        self.progress = min(1.0, (now - self.still_since) / STILL)
        if self.progress < 1.0:
            return
        self.still_since, self.progress, self.phase_since = None, 0.0, now
        w, h = self.screen["w"], self.screen["h"]
        if self.phase == "calib":
            self.angles.append((self.engine.yaw, self.engine.pitch))
            self.i += 1
            wg.play_on_pc("confirmation_001.ogg")
            if self.i < len(wp.TARGETS):
                return
            try:
                matrix = wp.fit(self.angles, [(x * w, y * h) for x, y in wp.TARGETS])
            except ValueError as err:
                self.msg = f"La calibración salió rara: {err}. Repitámosla."
                self.angles = []
                self.go("calib", "bong_001.ogg")
                return
            self.pointer = wp.Pointer({"axes": list(self.engine.axes), "bias": self.engine.bias,
                                       "matrix": matrix, "screen": self.screen})
            self.pointer.engine = self.engine  # sigue con el mismo estado
            calib = self.pointer.calibration()
            calib["bias"] = list(self.bias)  # el medido en la mesa, no el aprendido con el Wiimote en la mano
            self.on_saved(calib)
            self.msg = ""
            self.go("test")
        else:
            tx, ty = self.tests[self.i]
            self.errors.append(math.dist(self.cursor, (tx * w, ty * h)))
            self.i += 1
            wg.play_on_pc("select_003.ogg")
            if self.i == TESTS:
                self.go("fin")

    # --- dibujo ---------------------------------------------------------------------------
    def text(self, cr, txt, size, y, w, color=(1, 1, 1)):
        cr.set_source_rgb(*color)
        cr.set_font_size(size)
        ext = cr.text_extents(txt)
        cr.move_to((w - ext.width) / 2, y)
        cr.show_text(txt)

    def target(self, cr, x, y, color, pause):
        cr.set_source_rgb(*color)
        cr.set_line_width(4)
        for r in (40, 24, 8):
            cr.arc(x, y, r, 0, 2 * math.pi)
            cr.stroke()
        for value, rgb, width in ((pause, (0.5, 0.5, 0.5), 4), (self.progress, (0.4, 1, 0.5), 8)):
            if value > 0:  # gris = espera, verde = midiendo
                cr.set_source_rgb(*rgb)
                cr.set_line_width(width)
                cr.arc(x, y, 56, -math.pi / 2, -math.pi / 2 + 2 * math.pi * value)
                cr.stroke()

    def countdown(self, cr, total, w, h):
        left = max(0, math.ceil(total - (time.monotonic() - self.phase_since)))
        self.text(cr, str(left), 90, h / 2 + 120, w)

    def draw(self, _area, cr, w, h):
        cr.set_source_rgb(0.08, 0.08, 0.1)
        cr.paint()
        cr.select_font_face("Sans")
        dim = (0.7, 0.7, 0.7)
        sx, sy = w / self.screen["w"], h / self.screen["h"]  # por si la ventana no ocupa toda la pantalla
        if self.reader.error:
            self.text(cr, self.reader.error, 32, h / 2, w, (1, 0.6, 0.5))
            self.text(cr, "Esc para cancelar", 22, h / 2 + 44, w, dim)
            return
        pause = max(0.0, 1 - (time.monotonic() - self.phase_since) / PAUSE)
        if self.phase == "rest":
            self.text(cr, "Deja el Wiimote QUIETO sobre la mesa", 44, h / 2 - 30, w)
            self.text(cr, "Midiendo el giroscopio…", 26, h / 2 + 20, w, dim)
            if self.progress > 0:
                cr.set_source_rgb(0.4, 1, 0.5)
                cr.rectangle(w / 2 - 200, h / 2 + 50, 400 * self.progress, 14)
                cr.fill()
        elif self.phase == "step_back":
            self.text(cr, "Toma el Wiimote y aléjate a tu distancia de juego", 44, h / 2 - 40, w)
            self.text(cr, "Siéntate o párate donde vas a usarlo, y quédate a esa distancia hasta terminar", 26,
                      h / 2 + 5, w, dim)
            self.countdown(cr, STEP_BACK, w, h)
        elif self.phase in ("gesture_h", "gesture_v"):
            horizontal = self.phase == "gesture_h"
            self.text(cr, "Mueve el Wiimote de IZQUIERDA a DERECHA" if horizontal else "Ahora de ARRIBA a ABAJO",
                      46, h / 2 - 40, w)
            self.text(cr, "varias veces, como diciendo «no»" if horizontal else "varias veces, como diciendo «sí»",
                      26, h / 2 + 5, w, dim)
            self.countdown(cr, GESTURE, w, h)
        elif self.phase == "calib":
            x, y = wp.TARGETS[self.i]
            self.target(cr, x * w, y * h, (0.95, 0.75, 0.2), pause)
            self.text(cr, f"Diana {self.i + 1} de {len(wp.TARGETS)}: apunta al centro y quédate quieto",
                      30, h / 2 - 20, w)
            self.text(cr, "No te acerques ni te alejes · anillo gris = espera · anillo verde = midiendo", 22,
                      h / 2 + 20, w, dim)
        elif self.phase == "test":
            x, y = self.tests[self.i]
            self.target(cr, x * w, y * h, (0.3, 0.8, 1.0), pause)
            self.text(cr, f"Calibrado y guardado. Prueba {self.i + 1} de {TESTS}: pon el puntero en la diana",
                      30, 60, w)
        elif self.phase == "fin":
            err = sorted(self.errors)
            self.text(cr, f"Listo: el puntero queda a {sum(err) / len(err):.0f} px de media de donde apuntas",
                      32, 60, w)
            self.text(cr, "Pruébalo libremente · Esc o clic para cerrar · en modo mouse, "
                      "1+2 alterna entre apuntar y el stick", 20, 100, w, dim)
            cr.set_source_rgb(0.4, 0.4, 0.45)  # cruz del centro: ahí apuntas al recentrar
            cr.set_line_width(2)
            cr.move_to(w / 2 - 20, h / 2)
            cr.line_to(w / 2 + 20, h / 2)
            cr.move_to(w / 2, h / 2 - 20)
            cr.line_to(w / 2, h / 2 + 20)
            cr.stroke()
        if self.msg:
            self.text(cr, self.msg, 26, h - 60, w, (1, 0.6, 0.5))
        if self.cursor and self.phase in ("test", "fin"):
            x, y = self.cursor[0] * sx, self.cursor[1] * sy
            cr.set_source_rgb(1, 1, 1)
            cr.move_to(x, y)
            cr.line_to(x, y + 26)
            cr.line_to(x + 7, y + 19)
            cr.line_to(x + 18, y + 19)
            cr.close_path()
            cr.fill()
