#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Los mandos del editor visual sin dibujar: dónde está cada botón, qué dice su etiqueta y
los pasos del asistente. Lo usan la ventana de Linux (wii_mapper.py, GTK) y la de Windows
(wii_windows_gui.py, Qt), así las dos muestran lo mismo."""
import wii_gamepad as wg

# Etiquetas cortas de los destinos, para las etiquetas del dibujo y la cuadrícula.
SHORT = {"none": "Nada", "LT": "LT", "RT": "RT", "Back": "Back", "Start": "Start", "Guide": "Guide",
         "L3": "L3", "R3": "R3", "DUp": "↑", "DDown": "↓", "DLeft": "←", "DRight": "→",
         "LSUp": "↑", "LSDown": "↓", "LSLeft": "←", "LSRight": "→",
         "RSUp": "↑", "RSDown": "↓", "RSLeft": "←", "RSRight": "→"}
TARGET_SECTIONS = (
    ("Botones", ("A", "B", "X", "Y", "LB", "RB", "LT", "RT", "Back", "Start", "Guide", "L3", "R3")),
    ("Cruceta", ("DUp", "DDown", "DLeft", "DRight")),
    ("Stick izquierdo", ("LSUp", "LSDown", "LSLeft", "LSRight")),
    ("Stick derecho", ("RSUp", "RSDown", "RSLeft", "RSRight")),
)
FACE = {"A", "B", "X", "Y"}


def chip_text(target, kind):
    if kind == "stick":
        return wg.STICK_TARGETS.get(target, "— Nada —")
    if target.startswith("D") and target in SHORT:
        return "Cruceta " + SHORT[target]
    if target.startswith("LS"):
        return "Stick izq. " + SHORT[target]
    if target.startswith("RS"):
        return "Stick der. " + SHORT[target]
    return SHORT.get(target, wg.TARGETS.get(target, target))


class Spot:
    """Un botón (o stick) del dibujo: dónde está y cómo se ilumina."""

    def __init__(self, src, x, y, shape, side, kind="button", key=None, label=None, back=False):
        self.src, self.x, self.y, self.shape, self.side = src, x, y, shape, side
        self.kind = kind  # "button": profile["buttons"][src]; "stick": profile[key]
        self.key = key
        self.label = label or wg.source_label(src)
        self.back = back  # está por detrás del mando (el B del Wiimote): se dibuja punteado
        self.chip = True  # lleva etiqueta con lo que hace (no los botones sin uso en el modo mouse)

    def title(self):
        return self.label if self.kind == "stick" else wg.source_label(self.src)

    def text(self, value):
        """Lo que se lee en su etiqueta."""
        return chip_text(value, self.kind)

    def describe(self, value):
        """Lo que hace, completo, para el tooltip."""
        return self.options().get(value, value)

    def face(self, value):
        """El botón A/B/X/Y del mando Xbox con su color, si es eso."""
        return value if self.kind == "button" and value in FACE else None

    def get(self, profile):
        if self.kind == "stick":
            return profile.get(self.key, "none")
        return profile["buttons"].get(self.src, "none")

    def set(self, profile, value):
        if self.kind == "stick":
            profile[self.key] = value
        else:
            profile["buttons"][self.src] = value

    def options(self):
        return wg.STICK_TARGETS if self.kind == "stick" else wg.TARGETS


def circle(r):
    return ("circle", r)


def rect(w, h, r=6):
    return ("rect", w, h, r)


class Layout:
    """Un mando: su tamaño base, sus botones y cómo se dibuja."""

    def __init__(self, key, title, size, spots, draw=None):
        self.key, self.title, self.size, self.spots, self.draw = key, title, size, spots, draw


WIIMOTE_LAYOUT = Layout("wiimote", "Wiimote y Nunchuk", (300, 440), [
    Spot("C", 85, 28, rect(34, 18, 8), "l"),
    Spot("Z", 85, 54, rect(58, 24, 9), "l"),
    Spot("nunchuk_stick", 85, 140, circle(32), "l", "stick", "nunchuk_stick", "Stick"),
    Spot("Up", 232, 70, rect(20, 22, 4), "r", label="↑"),
    Spot("Left", 210, 92, rect(22, 20, 4), "r", label="←"),
    Spot("Right", 254, 92, rect(22, 20, 4), "r", label="→"),
    Spot("Down", 232, 114, rect(20, 22, 4), "r", label="↓"),
    Spot("A", 232, 160, circle(18), "r"),
    Spot("B", 232, 206, rect(48, 28, 12), "r", label="B", back=True),
    Spot("-", 204, 258, circle(9), "r"),
    Spot("Home", 232, 258, circle(11), "r", label="⌂"),
    Spot("+", 260, 258, circle(9), "r"),
    Spot("1", 232, 345, circle(15), "r"),
    Spot("2", 232, 385, circle(15), "r"),
])

CLASSIC_LAYOUT = Layout("classic", "Classic / Classic Pro", (440, 268), [
    Spot("cZL", 88, 12, rect(76, 16, 7), "l"),
    Spot("cL", 88, 31, rect(88, 15, 6), "l"),
    Spot("cUp", 88, 73, rect(18, 20, 4), "l", label="↑"),
    Spot("cLeft", 69, 92, rect(20, 18, 4), "l", label="←"),
    Spot("cRight", 107, 92, rect(20, 18, 4), "l", label="→"),
    Spot("cDown", 88, 111, rect(18, 20, 4), "l", label="↓"),
    Spot("classic_lstick", 165, 150, circle(28), "l", "stick", "classic_lstick", "Stick izq."),
    Spot("c-", 190, 84, circle(8), "l"),
    Spot("cZR", 352, 12, rect(76, 16, 7), "r"),
    Spot("cR", 352, 31, rect(88, 15, 6), "r"),
    Spot("cX", 352, 66, circle(13), "r"),
    Spot("cY", 326, 92, circle(13), "r"),
    Spot("cA", 378, 92, circle(13), "r"),
    Spot("cB", 352, 118, circle(13), "r"),
    Spot("classic_rstick", 275, 150, circle(28), "r", "stick", "classic_rstick", "Stick der."),
    Spot("cHome", 220, 104, circle(10), "r", label="⌂"),
    Spot("c+", 250, 84, circle(8), "r"),
])

LAYOUTS = {l.key: l for l in (WIIMOTE_LAYOUT, CLASSIC_LAYOUT)}
WIIMOTE_ALONE_DX = 180  # el Wiimote solo empieza donde termina el Nunchuk


# --- modo mouse ---------------------------------------------------------------------
# Las acciones del modo mouse, por tema, para elegirlas en el menú de cada botón.
ACTION_SECTIONS = (
    ("Mouse", ("left", "right", "middle", "wheel_up", "wheel_down", "aim_toggle")),
    ("Teclas", ("enter", "esc", "backspace", "space", "tab", "up", "down", "left_key", "right_key", "super",
                "keyboard")),
    ("Ventanas", ("alt_tab", "alt_tab_prev", "close", "fullscreen", "screenshot")),
    ("Navegador", ("nav_back", "nav_fwd", "reload", "tab_next", "tab_prev", "tab_new", "tab_close", "tab_reopen",
                   "browser_close")),
    ("Edición", ("copy", "paste", "cut", "undo", "select_all")),
    ("Multimedia", ("vol_up", "vol_down", "mute", "play")),
)
POINTER = "pointer"  # lo que muestra la cruceta cuando mueve el puntero
DPAD = ("Up", "Down", "Left", "Right")


def action_short(action):
    """Nombre corto de una acción, sin las teclas entre paréntesis: «Cambiar ventana»."""
    if action == "none":
        return "Nada"
    return wg.MOUSE_ACTIONS.get(action, ((), action))[1].split(" (")[0]


def dpad_moves(m, pad):
    """Si en modo mouse la cruceta mueve el puntero en ese mando (como Player.dpad_moves)."""
    return m["move"] == "dpad" or (m["move"] == "stick" and pad == "wiimote")


class MouseSpot(Spot):
    """Un botón del dibujo en el modo mouse: lee y cambia la acción del botón del Wiimote/Nunchuk
    al que equivale (en el Classic, b hace de A, ZL de C...). El stick elige con qué se mueve el puntero."""

    def __init__(self, base, pad, m, dx=0, side=None):
        super().__init__(base.src, base.x + dx, base.y, base.shape, side or base.side, base.kind, base.key,
                         base.label, base.back)
        self.pad, self.m = pad, m
        self.alias = wg.CLASSIC_MOUSE_ALIAS.get(base.src) if pad == "classic" else base.src
        # Sin uso en el modo mouse: x, y y el stick derecho del Classic.
        self.chip = self.alias is not None if self.kind == "button" else base.src != "classic_rstick"

    def value(self, m):
        return m["move"] if self.kind == "stick" else m["buttons"].get(self.alias, "none")

    def moves_pointer(self):
        return self.kind == "button" and self.alias in DPAD and dpad_moves(self.m, self.pad)

    def get(self, m):
        return POINTER if self.moves_pointer() else self.value(m)

    def set(self, m, value):
        if self.kind == "stick":
            m["move"] = value
        else:
            m["buttons"][self.alias] = value

    def options(self):
        if self.kind == "stick":
            return wg.MOUSE_MOVES
        return {k: label for k, (_, label) in wg.MOUSE_ACTIONS.items()}

    def text(self, value):
        if self.kind == "stick":
            return "Mueve el puntero" if value == "stick" else "Nada"
        return "Mueve el puntero" if value == POINTER else action_short(value)

    def describe(self, value):
        if self.kind == "stick":
            return "Mueve el puntero" if value == "stick" else f"Nada: el puntero va con {wg.MOUSE_MOVES[value]}"
        if value == POINTER:
            return f"Mueve el puntero. Si no, {self.options().get(self.value(self.m))}"
        return self.options().get(value, value)

    def face(self, value):
        return None


MOUSE_PAD_TITLES = {"wiimote": "Wiimote solo", "nunchuk": "Wiimote + Nunchuk", "classic": "Classic"}


def mouse_layout(pad, m):
    """El mando del modo mouse sin dibujar: el Wiimote solo, con Nunchuk o el Classic. El de
    «wiimote» es el Wiimote corrido a la izquierda (sin el Nunchuk): se dibuja corrido igual."""
    if pad == "classic":
        return Layout("mouse-classic", MOUSE_PAD_TITLES[pad], CLASSIC_LAYOUT.size,
                      [MouseSpot(s, pad, m) for s in CLASSIC_LAYOUT.spots])
    if pad == "nunchuk":
        return Layout("mouse-nunchuk", MOUSE_PAD_TITLES[pad], WIIMOTE_LAYOUT.size,
                      [MouseSpot(s, pad, m) for s in WIIMOTE_LAYOUT.spots])
    # Sin Nunchuk las etiquetas se reparten a los dos lados del Wiimote.
    left = {"Left", "-", "1", "B"}
    spots = [MouseSpot(s, pad, m, -WIIMOTE_ALONE_DX, "l" if s.src in left else "r")
             for s in WIIMOTE_LAYOUT.spots if s.src in wg.WIIMOTE_SOURCES]
    return Layout("mouse-wiimote", MOUSE_PAD_TITLES[pad], (104, WIIMOTE_LAYOUT.size[1]), spots)


# --- asistente ------------------------------------------------------------------
LEARN_STEPS = [
    ("A", "A", {"A": 1}), ("B", "B", {"B": 1}), ("X", "X", {"X": 1}), ("Y", "Y", {"Y": 1}),
    ("LB", "LB (bumper izquierdo)", {"LB": 1}), ("RB", "RB (bumper derecho)", {"RB": 1}),
    ("LT", "LT (gatillo izquierdo)", {"LT": 1}), ("RT", "RT (gatillo derecho)", {"RT": 1}),
    ("DUp", "Cruceta ↑", {"DUp": 1}), ("DDown", "Cruceta ↓", {"DDown": 1}),
    ("DLeft", "Cruceta ←", {"DLeft": 1}), ("DRight", "Cruceta →", {"DRight": 1}),
    ("Back", "Back / Select", {"Back": 1}), ("Start", "Start", {"Start": 1}), ("Guide", "Guide (Xbox)", {"Guide": 1}),
    ("L3", "L3 (clic del stick izquierdo)", {"L3": 1}), ("R3", "R3 (clic del stick derecho)", {"R3": 1}),
    ("left", "Stick izquierdo", {"L3": 0.6, "lx": 0.7, "ly": -0.4}),
    ("right", "Stick derecho", {"R3": 0.6, "rx": 0.7, "ry": -0.4}),
]
STICK_STEPS = {"left", "right"}
# Botones y sticks de cada mando físico: asignar uno quita ese destino a los demás del mismo mando.
FAMILIES = (
    (set(wg.SOURCES), {"nunchuk_stick"}),
    (set(wg.CLASSIC_BUTTONS), {"classic_lstick", "classic_rstick"}),
)


def physical_name(src):
    """«b» del Classic, «C» del Nunchuk, «2» del Wiimote, «el stick del Nunchuk»..."""
    if src.startswith("stick:"):
        return {"nunchuk_stick": "el stick del Nunchuk", "classic_lstick": "el stick izquierdo del Classic",
                "classic_rstick": "el stick derecho del Classic"}.get(src[6:], src[6:])
    where = ("del Classic" if src in wg.CLASSIC_BUTTONS else
             "del Nunchuk" if src in wg.NUNCHUK_SOURCES else "del Wiimote")
    return f"«{wg.source_label(src)}» {where}"


def current_sources(profile, target):
    """Qué botones físicos hacen hoy ese destino, en palabras («A» del Wiimote, ...) o «nada»."""
    if target in STICK_STEPS:
        keys = [k for _, sticks in FAMILIES for k in sorted(sticks) if profile.get(k) == target]
        names = [physical_name("stick:" + k) for k in keys]
    else:
        names = [physical_name(s) for s, t in profile["buttons"].items() if t == target]
    return ", ".join(names) if names else "nada"


def assign_learned(profile, target, src):
    """El asistente detectó src (un botón o "stick:<clave>") para target. Devuelve un error si no
    encaja (un stick para un botón o al revés); si no, lo asigna y quita ese destino a los
    demás controles del mismo mando físico, y devuelve None."""
    stick = src.startswith("stick:")
    if (target in STICK_STEPS) != stick:
        return ("Eso es un stick: aprieta un botón." if stick else
                "Eso es un botón: mueve un stick (o salta este paso).")
    for buttons, sticks in FAMILIES:
        if stick and src[6:] in sticks:
            for k in sticks:
                if profile.get(k) == target:
                    profile[k] = "none"
            profile[src[6:]] = target
        elif not stick and src in buttons:
            for k in buttons:
                if profile["buttons"].get(k) == target:
                    profile["buttons"][k] = "none"
            profile["buttons"][src] = target
    return None


# --- tutorial del modo mouse (Linux y Windows) ------------------------------------------
def mouse_tour(cfg, pad="nunchuk", aim=False):
    """El tutorial del modo mouse con la configuración de ahora (botones con su nombre en el mando):
    [(emoji, título, texto, página de la barra lateral de Windows o -1)]. aim: con el paso de apuntar
    con el Motion Plus (solo Linux por ahora)."""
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
    toggle = next((wg.combo_label(b, pad) for b, a in wg.parse_combos(m["combos"]) if a == "aim_toggle"), None)
    if aim and pad != "classic" and toggle:
        recenter = wg.RECENTER_COMBOS.get(cfg["recenter_combo"], wg.RECENTER_COMBOS["none"])
        pasos.append(("🎯", "Apuntar como en la Wii",
                      "Con Motion Plus, el puntero va a donde apuntas. Calíbralo una vez en la página Modo mouse, "
                      "ya a la distancia a la que vas a jugar, y no te acerques ni te alejes hasta que termine. "
                      f"Después {toggle} alterna entre apuntar y {mueve.split(' (')[0]}."
                      + (f" Si se corre, apunta al centro de la pantalla y presiona {recenter[1]}." if recenter[0]
                         else ""), -1))
    pasos.append(("🛠️", "A tu gusto",
                  "En la página Modo mouse cambias lo que hace cada botón, la velocidad y tus combinaciones.", 2))
    return pasos
