#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Novedades de cada versión y avisos dentro de la app, para las dos ventanas.

Para una versión nueva: sube VERSION y agrega su entrada arriba en RELEASES. Para un aviso,
agrega una entrada a NOTICES con un id que no se haya usado. target dice a dónde lleva «action»:
"preferences:<página>" (general, alerts o experimental) o "mouse" (la página del modo mouse)."""

VERSION = "2.0"

# Cada página: (icono simbólico, título, texto)
RELEASES = [
    {"version": "2.0", "title": "Novedades de Wii Gamepad 2.0", "pages": [
        ("wii-object-select-symbolic", "Apunta como en la Wii",
         "Con Motion Plus, el puntero del modo mouse va a donde apuntas, sin sensor bar. Calíbralo una vez "
         "en Modo mouse, a tu distancia de juego, y en modo mouse 1+2 alterna entre apuntar y el stick. "
         "Si se corre, apunta al centro y presiona B+↓. Por ahora solo en Linux."),
        ("wii-input-mouse-symbolic", "Fácil de atinar",
         "Al apuntar el puntero se agranda para verlo de lejos, y con «Clic firme» apretar el botón ya no "
         "te saca del objetivo. Se cambian en Modo mouse → Al apuntar."),
        ("wii-applications-games-symbolic", "El giroscopio, en el eje correcto",
         "Los Wiimotes con el accesorio Motion Plus giraban la cámara con el eje equivocado. Con el puntero "
         "calibrado, el giroscopio de los perfiles usa los ejes de tu Wiimote."),
        ("wii-starred-symbolic", "Tutorial del modo mouse",
         "La primera vez que entras al modo mouse te ofrece un tutorial de un minuto. Vuelve cuando quieras "
         "desde la página Modo mouse."),
    ]},
    {"version": "1.7.1", "title": "Novedades de Wii Gamepad 1.7", "pages": [
        ("wii-applications-games-symbolic", "Roblox ya mueve tu personaje",
         "En Linux, Roblox (Sober) trae los mandos desactivados y no veía el Wiimote. Ahora se activan "
         "al instalar o actualizar, y si se vuelven a apagar te avisa al abrir Roblox con un botón para arreglarlo."),
        ("wii-software-update-available-symbolic", "Instalar y actualizar vuelve a funcionar",
         "Desde la 1.6 la instalación en Linux se cortaba al copiar los sonidos. Ya está corregido."),
    ]},
    {"version": "1.6", "title": "Novedades de Wii Gamepad 1.6", "pages": [
        ("wii-applications-games-symbolic", "Ahora también en Windows",
         "Wii Gamepad tiene versión para Windows (beta): empareja los Wiimotes sin ir a Bluetooth y los "
         "convierte en mandos de Xbox. Su instalador está en la página de la versión en GitHub."),
        ("wii-input-mouse-symbolic", "Todo lo de Linux, en las dos",
         "En Windows también hay modo mouse con teclado en pantalla, el editor con el mando dibujado, "
         "«Configurar con tu mando», avisos con sonido, apagado sin uso y un nombre y perfil para cada Wiimote."),
        ("wii-software-update-available-symbolic", "Se actualiza sola, también en Windows",
         "La versión de Windows avisa cuando sale una nueva y se instala con un clic."),
    ]},
    {"version": "1.5", "title": "Novedades de Wii Gamepad 1.5", "pages": [
        ("wii-bluetooth-active-symbolic", "Emparejar sin ir a Bluetooth",
         "Si usaste el Wiimote en una Wii, «Reemparejar» lo deja listo otra vez: enciende el Bluetooth "
         "si hace falta, lo empareja con el botón SYNC y te pide un nombre."),
        ("wii-input-gaming-symbolic", "Tu Wiimote, en vivo",
         "En su página aparece dibujado tal como lo tienes: solo, con Nunchuk o con el Classic. "
         "Cada botón se ilumina al apretarlo."),
        ("wii-input-mouse-symbolic", "Teclado nuevo con atajos",
         "El teclado del modo mouse tiene el estilo de la app. La tecla «atajos» (o Home) te recuerda "
         "todos los botones y combinaciones."),
        ("wii-software-update-available-symbolic", "Actualizaciones desde la app",
         "Cuando salga una versión nueva te avisa la campana. Con «Actualizar» y tu contraseña se instala sola."),
    ]},
    {"version": "1.4", "title": "Novedades de Wii Gamepad 1.4", "pages": [
        ("wii-input-gaming-symbolic", "Classic Controller y Classic Pro",
         "Enchúfalo al Wiimote y funciona solo: los dos sticks, todos sus botones y también el modo mouse."),
        ("wii-applications-games-symbolic", "Editor de botones nuevo",
         "El mando aparece dibujado con lo que hace cada botón. Haz clic en uno para cambiarlo."),
        ("wii-object-select-symbolic", "Configurar con tu mando",
         "Se ilumina un botón del mando Xbox y aprietas en tu mando el que quieres para él, como en Steam."),
        ("wii-input-mouse-symbolic", "El modo mouse, a la vista",
         "Ahora tiene su página en la barra lateral, con tu mando dibujado. Los botones y combinaciones se "
         "nombran como en el mando que usas: Wiimote solo, con Nunchuk o el Classic."),
    ]},
    {"version": "1.3", "title": "Novedades de Wii Gamepad 1.3", "pages": [
        ("wii-audio-speakers-symbolic", "La bocina del Wiimote",
         "Ahora los avisos también pueden sonar en el propio Wiimote. Es experimental: se activa en Preferencias."),
        ("wii-input-gaming-symbolic", "Combinaciones en el modo mouse",
         "Alt+Tab, pestañas, cerrar ventanas, copiar y pegar con 2 a 4 botones. Puedes crear las tuyas."),
        ("wii-preferences-system-notifications-symbolic", "Avisos dentro de la app",
         "La campana te cuenta lo nuevo y te lleva directo a donde se activa."),
    ]},
]

NOTICES = [
    {"id": "bocina-experimental", "title": "Bocina del Wiimote",
     "body": "Función experimental: el sonido es áspero y gasta más pilas. Actívala si quieres probarla.",
     "action": "Ir", "target": "preferences:experimental"},
]


def pending_release(cfg):
    """La entrada que falta por mostrar de esta versión, o None."""
    if cfg["news"]["seen"] == VERSION:
        return None
    return next((r for r in RELEASES if r["version"] == VERSION), None)


def mark_seen(cfg):
    cfg["news"]["seen"] = VERSION


def unread_notices(cfg):
    return [n for n in NOTICES if n["id"] not in cfg["news"]["read"]]


def mark_read(cfg, notice_id):
    if notice_id not in cfg["news"]["read"]:
        cfg["news"]["read"].append(notice_id)
