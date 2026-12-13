#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Puntero «apuntar» con el Motion Plus: el puntero va a donde apunta el Wiimote.

Se suma el giro del Motion Plus en dos ángulos (izquierda/derecha y arriba/abajo) y una
calibración con 4 dianas los convierte en una posición de la pantalla. Para que se sienta
firme y sin deriva (ideas de PepoMote, GPLv3, github.com/PepoTechYT/PepoMote):

- Congelación: con la mano quieta de verdad el puntero se clava y no muestra el temblor;
  entra y sale con umbrales distintos (histéresis) para no ir a tirones.
- Sesgo aprendido: congelado, lo que marque el giroscopio es su error en reposo, y se resta.
- Filtro One Euro 2D con un solo corte para los dos ejes: las diagonales salen rectas.
- Mediana de 3 lecturas: quita los datos basura sueltos del Motion Plus.

Los ejes del Motion Plus no son iguales en todos los Wiimotes (el RVL-CNT-01-TR y uno con
el accesorio Motion Plus los dan distintos), así que se detectan con dos gestos al calibrar.
Este módulo no toca hardware: el puente le pasa las lecturas y la ventana lo usa al calibrar.
"""

import math

UNITS_PER_DPS = 185.0  # unidades del Motion Plus por °/s (medido en wii_gamepad.Gyro)
AXIS_NAMES = ("RX", "RY", "RZ")

# Congelación (medido: en reposo el Motion Plus tiene ~0.4 °/s de ruido)
FREEZE_ENTER = 1.2   # °/s: por debajo de esto, mantenido FREEZE_DWELL, se congela
FREEZE_EXIT = 2.4    # °/s: por encima se suelta
FREEZE_DWELL = 0.30  # s
FREEZE_ESCAPE = 0.35  # grados acumulados por encima de FREEZE_ENTER que también lo sueltan
RATE_CUTOFF = 2.0    # Hz: suavizado de la velocidad que decide la congelación
# Sesgo aprendido estando congelado: lento, solo con la mano quieta de verdad y cerca del medido en
# reposo. Medido: aprenderlo rápido tomaba los frenones de la mano (al subir y bajar el Wiimote) como
# sesgo y el puntero se iba de lado ~20 px/s.
BIAS_LAMBDA = 0.05   # 1/s (~20 s)
BIAS_STILL = 0.5     # aprende solo por debajo de esta fracción del umbral de congelación
BIAS_MAX_DRIFT = 60  # unidades (0.3 °/s) que puede alejarse del sesgo medido en reposo
# Reposo de verdad (p. ej. sobre la mesa): ventana de ~1 s con poca variación -> su media es el sesgo
REST_WINDOW = 100
REST_RANGE = 450     # unidades: en reposo varía ~300-370
REST_MAX_JUMP = 300   # unidades (1.6 °/s): un reposo nuevo tan lejos del sesgo es un giro lento y parejo, no reposo
CLICK_REWIND = 0.10  # s: «clic firme» lleva el puntero a donde estaba este tiempo antes de apretar
CLICK_HOLD = 0.25    # s: y lo deja quieto este tiempo (apretar el botón mueve el Wiimote)
MAX_DT = 0.2         # s: lecturas más separadas que esto no se suman (se cortó el Bluetooth)

# Calibración
TARGETS = ((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8))  # dianas, en fracción de la pantalla
MIN_SPAN = (2.0, 1.0)  # grados mínimos entre dianas (ancho, alto) para aceptar la calibración
MAX_RESIDUAL = 0.12    # fracción del ancho de la pantalla que puede quedar cada diana de su lugar


def _alpha(cutoff, dt):
    tau = 1 / (2 * math.pi * cutoff)
    return 1 / (1 + tau / dt)


class Median3:
    """Mediana de las 3 últimas lecturas de cada eje: un dato basura suelto no pasa."""

    def __init__(self):
        self.last = []

    def __call__(self, raw):
        self.last = (self.last + [tuple(raw)])[-3:]
        return tuple(sorted(r[j] for r in self.last)[len(self.last) // 2] for j in range(len(raw)))


class OneEuro2D:
    """Filtro One Euro (Casiez 2012) en 2D: suaviza mucho quieto y casi nada al moverse rápido.
    Un solo corte según la rapidez total, así el retraso es igual en x y en y."""

    def __init__(self, mincutoff=0.8, beta=0.004, dcutoff=2.0):
        self.mincutoff, self.beta, self.dcutoff = mincutoff, beta, dcutoff
        self.reset()

    def reset(self):
        self.x = self.dx = self.t = None

    def __call__(self, x, y, t):
        if self.t is None or t <= self.t:
            if self.t is None:
                self.x, self.dx, self.t = (x, y), (0.0, 0.0), t
            return self.x
        dt = t - self.t
        self.t = t
        a = _alpha(self.dcutoff, dt)
        vx, vy = (x - self.x[0]) / dt, (y - self.x[1]) / dt
        self.dx = (self.dx[0] + a * (vx - self.dx[0]), self.dx[1] + a * (vy - self.dx[1]))
        a = _alpha(self.mincutoff + self.beta * math.hypot(*self.dx), dt)
        self.x = (self.x[0] + a * (x - self.x[0]), self.x[1] + a * (y - self.x[1]))
        return self.x


class Engine:
    """Ángulos (yaw, pitch) en grados a partir de las lecturas crudas (rx, ry, rz)."""

    def __init__(self, axes=(0, 2), bias=None, trusted=True, stability=1.0):
        """bias: lectura en reposo. trusted=False (p. ej. la guardada hace días): el primer reposo
        de verdad la reemplaza aunque haya cambiado mucho."""
        self.axes = tuple(axes)
        self.bias = list(bias) if bias else None
        self.trusted = trusted and self.bias is not None
        self.anchor = list(self.bias) if self.bias else None  # el último sesgo medido en reposo
        # estabilidad: más alta = el puntero se queda quieto aunque la mano tiemble más
        self.enter, self.exit = FREEZE_ENTER * stability, FREEZE_EXIT * stability
        self.yaw = self.pitch = 0.0
        self.frozen = False
        self.speed = 0.0  # °/s, suavizada
        self.still_since = None
        self.escape = 0.0
        self.pending = [0.0, 0.0]  # giro mientras se soltaba la congelación
        self.t = None
        self.median = Median3()
        self.window = []

    def _rest(self, raw):
        """Si el Wiimote está en reposo de verdad, su lectura media es el sesgo."""
        self.window = (self.window + [raw])[-REST_WINDOW:]
        if len(self.window) < REST_WINDOW:
            return
        for j in self.axes:
            col = [r[j] for r in self.window]
            if max(col) - min(col) >= REST_RANGE:
                return
        mean = [sum(r[j] for r in self.window) / len(self.window) for j in range(3)]
        if not self.trusted or all(abs(mean[j] - self.bias[j]) < REST_MAX_JUMP for j in self.axes):
            self.bias, self.trusted = mean, True
            self.anchor = list(mean)

    def sample(self, t, raw):
        """Una lectura del Motion Plus. Devuelve la velocidad de giro en °/s (0 si aún no sabe el sesgo)."""
        raw = self.median(raw)
        self._rest(raw)
        dt = t - self.t if self.t is not None else 0.0
        self.t = t
        if self.bias is None or not 0 < dt < MAX_DT:
            return 0.0
        jy, jp = self.axes
        wy = (raw[jy] - self.bias[jy]) / UNITS_PER_DPS
        wp = (raw[jp] - self.bias[jp]) / UNITS_PER_DPS
        speed = math.hypot(wy, wp)
        self.speed += _alpha(RATE_CUTOFF, dt) * (speed - self.speed)
        if self.frozen:
            if speed > self.enter:
                self.escape += speed * dt
                self.pending[0] += wy * dt
                self.pending[1] += wp * dt
            if self.speed > self.exit or self.escape > FREEZE_ESCAPE:
                # se suelta: el giro del arranque también cuenta, así el puntero no se queda atrás
                self.frozen, self.still_since = False, None
                self.yaw += self.pending[0]
                self.pitch += self.pending[1]
                return speed  # esta lectura ya va en lo pendiente
            elif speed <= self.enter * BIAS_STILL:  # congelado y quieto de verdad: lo que marque es sesgo
                k = _alpha(BIAS_LAMBDA / (2 * math.pi), dt)
                for j in self.axes:
                    b = self.bias[j] + k * (raw[j] - self.bias[j])
                    self.bias[j] = min(max(b, self.anchor[j] - BIAS_MAX_DRIFT), self.anchor[j] + BIAS_MAX_DRIFT)
            if self.frozen:
                return speed
        if self.speed < self.enter:
            self.still_since = self.still_since if self.still_since is not None else t
            if t - self.still_since >= FREEZE_DWELL:
                self.frozen, self.escape, self.pending = True, 0.0, [0.0, 0.0]
        else:
            self.still_since = None
        self.yaw += wy * dt
        self.pitch += wp * dt
        return speed


def detect_axes(energy_h, energy_v):
    """Con la energía de cada eje en el gesto izq-der y en el de arriba-abajo, qué eje es cuál.
    Devuelve (eje_yaw, eje_pitch, seguro)."""
    yaw = max(range(3), key=lambda j: energy_h[j])
    pitch = max((j for j in range(3) if j != yaw), key=lambda j: energy_v[j])
    others_h = sorted(energy_h)[1]
    sure = energy_h[yaw] > 4 * others_h and energy_v[pitch] > energy_v[yaw]
    return yaw, pitch, sure


def _solve(m, b):
    """Resuelve m·x = b (3x3) por Gauss con pivoteo; ValueError si es singular."""
    a = [row[:] + [v] for row, v in zip(m, b)]
    for c in range(3):
        p = max(range(c, 3), key=lambda r: abs(a[r][c]))
        if abs(a[p][c]) < 1e-9:
            raise ValueError("sistema singular")
        a[c], a[p] = a[p], a[c]
        for r in range(3):
            if r != c:
                f = a[r][c] / a[c][c]
                a[r] = [x - f * y for x, y in zip(a[r], a[c])]
    return [a[i][3] / a[i][i] for i in range(3)]


def fit(angles, targets):
    """Afín ángulos -> pantalla por mínimos cuadrados con las 4 dianas. angles: [(yaw, pitch)];
    targets: [(x, y)] en px. Devuelve la matriz 2x3. ValueError con el motivo si salió rara."""
    if len(angles) != len(targets) or len(angles) < 3:
        raise ValueError("faltan dianas")
    (a0, a1, a2, a3) = angles[:4]
    wide = (abs(a1[0] - a0[0]) + abs(a2[0] - a3[0])) / 2
    tall = (abs(a3[1] - a0[1]) + abs(a2[1] - a1[1])) / 2
    if wide < MIN_SPAN[0] or tall < MIN_SPAN[1]:
        raise ValueError(f"las dianas quedaron muy juntas ({wide:.1f}° de ancho, {tall:.1f}° de alto)")
    rows = [(y, p, 1.0) for y, p in angles]
    mtm = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    out = []
    for k in range(2):
        mtb = [sum(r[i] * t[k] for r, t in zip(rows, targets)) for i in range(3)]
        out.append(_solve(mtm, mtb))
    # Las 4 medidas tienen que formar un rectángulo: con una medida a medio camino la fórmula
    # deja esa diana lejos de su lugar (medido: una calibración buena queda a <90 px de cada
    # diana en 1920 px de ancho; una diana mal medida, a ~280 px).
    width = max(t[0] for t in targets) / max(t[0] for t in TARGETS)
    for (ya, pa), (tx, ty) in zip(angles, targets):
        x = out[0][0] * ya + out[0][1] * pa + out[0][2]
        y = out[1][0] * ya + out[1][1] * pa + out[1][2]
        if math.hypot(x - tx, y - ty) > MAX_RESIDUAL * width:
            raise ValueError("las dianas no forman un rectángulo (¿te moviste al medir?)")
    return out


class Pointer:
    """Engine + calibración: dónde va el puntero en la pantalla calibrada (px, sin recortar)."""

    def __init__(self, calib, stability=1.0):
        """calib: {"axes": [yaw, pitch], "bias": [3], "matrix": [[3], [3]], "screen": {...}}"""
        self.engine = Engine(calib["axes"], calib.get("bias"), trusted=False, stability=stability)
        self.trail = []  # [(t, x, y)] de las posiciones recientes, para «clic firme»
        self.held, self.hold_until = None, -math.inf
        self.matrix = [list(r) for r in calib["matrix"]]
        self.screen = dict(calib["screen"])
        self.filter = OneEuro2D()
        self.raw = None

    def sample(self, t, raw):
        return self.engine.sample(t, raw)

    def _map(self, yaw, pitch):
        m = self.matrix
        return m[0][0] * yaw + m[0][1] * pitch + m[0][2], m[1][0] * yaw + m[1][1] * pitch + m[1][2]

    def position(self, t):
        """(x, y) filtrado en px de la pantalla calibrada."""
        self.raw = self._map(self.engine.yaw, self.engine.pitch)
        x, y = self.filter(*self.raw, t)
        self.trail = [p for p in self.trail if t - p[0] < 2 * CLICK_REWIND] + [(t, x, y)]
        return self.held if t < self.hold_until else (x, y)

    def hold(self, t):
        """Al apretar o soltar un botón: el puntero vuelve a donde estaba justo antes y se queda
        quieto un momento, así el movimiento de apretar no lo saca del objetivo."""
        if t >= self.hold_until or self.held is None:
            before = [p for p in self.trail if p[0] <= t - CLICK_REWIND]
            p = before[-1] if before else (self.trail[0] if self.trail else None)
            if p is None:
                return None
            self.held = (p[1], p[2])
        self.hold_until = t + CLICK_HOLD
        return self.held

    def recenter(self):
        """Apuntando al centro de la pantalla: el puntero vuelve ahí."""
        x, y = self._map(self.engine.yaw, self.engine.pitch)
        self.matrix[0][2] += self.screen["w"] / 2 - x
        self.matrix[1][2] += self.screen["h"] / 2 - y
        self.filter.reset()

    def desktop(self, x, y):
        """px de la pantalla -> fracción 0..1 del escritorio entero (para el puntero absoluto),
        recortado a la pantalla calibrada."""
        s = self.screen
        x = min(max(x, 0), s["w"] - 1)
        y = min(max(y, 0), s["h"] - 1)
        return (s["x"] + x) / s["desk_w"], (s["y"] + y) / s["desk_h"]

    def calibration(self):
        """Lo que se guarda: la calibración con el ancla y el sesgo de ahora."""
        return {"axes": list(self.engine.axes), "bias": self.engine.bias, "matrix": self.matrix,
                "screen": self.screen}


def valid(calib):
    """¿Es una calibración utilizable (por si el archivo de configuración se editó a mano)?"""
    try:
        axes, m, s = calib["axes"], calib["matrix"], calib["screen"]
        return (len(axes) == 2 and all(a in (0, 1, 2) for a in axes) and axes[0] != axes[1]
                and len(m) == 2 and all(len(r) == 3 and all(math.isfinite(v) for v in r) for r in m)
                and all(s[k] > 0 for k in ("w", "h", "desk_w", "desk_h")) and "x" in s and "y" in s)
    except (KeyError, TypeError, ValueError):
        return False
