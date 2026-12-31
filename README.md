# Wii Gamepad

[![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue.svg)](LICENSE)
![Linux and Windows](https://img.shields.io/badge/platform-Linux%20%7C%20Windows-informational)
[![Support me on Ko-fi](https://img.shields.io/badge/Ko--fi-support%20me-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/alexdev07)

**Play your PC games with a Wii Remote.** Wii Gamepad turns a Wiimote, alone or with a Nunchuk,
Classic Controller or Classic Pro, into an Xbox 360 controller that Steam, Proton, Rocket League,
Geometry Dash, Roblox (Sober) and any other game with controller support recognize.

[Install](#install) · [Pair your Wiimote](#pair-the-wiimote-first-time-only) · [Usage](#usage) · [FAQ](#faq) · [Español](README.es.md)

![Live Wiimote: buttons, Nunchuk stick, gyro and switching profiles without restarting](docs/demo.gif)

*Every Wiimote button lights up on the virtual controller. At the end the profile switches
to "Geometry Dash" and the same B button becomes A, without restarting anything.*

> [!NOTE]
> The app's interface is in Spanish only for now. This guide explains the labels you will
> use, and there is a [short glossary](#interface-glossary).

## Highlights

- **Remap everything on a drawing of your controller**, with one profile per game. Changes apply
  instantly, without restarting the game.
- **Gyro** with Motion Plus: move the camera, or point at the screen without a sensor bar.
- **Rumble**, sound alerts and battery level.
- **Mouse mode** with an on-screen keyboard, to use the desktop from the couch.
- **Up to 4 Wiimotes**, each with its own profile, name and player LED.
- **Starts by itself** when you turn the Wiimote on, and turns it off when idle.

## Compared with other tools

| | Wii Gamepad | wminput (cwiid) | xwiimote | Dolphin | SDL / Steam |
|---|:-:|:-:|:-:|:-:|:-:|
| Xbox 360 controller that any game recognizes | ✅ | ⚠️ generic keyboard/joystick | ❌ library only | ❌ emulator only | ⚠️ basic |
| Remapping window with per-game profiles | ✅ | ❌ text files | ❌ | — | ❌ |
| Changes apply instantly, no restart | ✅ | ❌ | ❌ | — | — |
| Game rumble on the Wiimote | ✅ | ❌ | — | ✅ | ⚠️ |
| Gyro (Motion Plus) as a stick, Wii-style "aim" mode | ✅ | ❌ | — | ✅ | ⚠️ no aim mode |
| Mouse mode and on-screen keyboard driven by the Wiimote | ✅ | ⚠️ mouse only | ❌ | ❌ | ❌ |
| Starts and stops with the Wiimote; saves battery | ✅ | ❌ | ❌ | ❌ | ❌ |
| Up to 4 Wiimotes at once, each with its own profile | ✅ | ⚠️ one process per Wiimote | — | ✅ | — |
| Classic Controller and Classic Pro | ✅ | ⚠️ | — | ✅ | ⚠️ |
| Maintained | ✅ | ❌ abandoned | ⚠️ barely | ✅ | ✅ |

It relies on the kernel's own driver (`hid-wiimote`), so it doesn't reimplement the Wiimote
protocol: it only translates its events into a virtual controller through `uinput`.

## Install

<!-- COPR: quitar esta línea y la de cierre, y cambiar USUARIO, cuando el proyecto de COPR esté publicado.
### Fedora

```sh
sudo dnf copr enable USUARIO/wii-gamepad
sudo dnf install wii-gamepad
```

It updates with the rest of your system. If you had installed it with `install.sh`, first run
`./install.sh --uninstall`; your profiles are kept.

fin de COPR -->
### Any Linux distro

Download the project ([Releases](https://github.com/AlexGameDev07/wii-gamepad/releases) or
`git clone https://github.com/AlexGameDev07/wii-gamepad.git`) and run, as your normal user
(**no sudo**; it asks for your password when needed):

```sh
cd wii-gamepad
./install.sh --service  # recommended: starts by itself when the Wiimote connects
```

| Option | What it does |
|---|---|
| `./install.sh` | Dependencies, permissions, commands and menu entry |
| `--service` | Also starts the bridge when the Wiimote turns on and stops it when it turns off |
| `--uninstall` | Removes everything (system packages stay installed) |

**Updating:** when a new version comes out, the window shows it under the bell. Click
**Actualizar** (update), type your password and it installs by itself, keeping your profiles
(it can be turned off in Preferences). If you installed it as a package, update it with your
package manager.

The installer detects your distro, installs packages, enables Bluetooth and loads the kernel
modules. If the distro has no `python3-evdev` package, it builds it with pip in an isolated
environment.

| Distro | Before `./install.sh` |
|---|---|
| Fedora, Ubuntu, Debian, Mint, Pop!_OS, openSUSE, Arch, Manjaro, EndeavourOS, Void | Nothing |
| Alpine | `apk add bash` |
| Gentoo, Solus | Nothing (supported, untested) |
| Fedora Silverblue, Bazzite and other immutable distros | `rpm-ostree install python3-evdev python3-tkinter`, then reboot |
| SteamOS, NixOS | Not supported by the installer (manual install) |

Requirements: a kernel with `hid-wiimote` and `uinput` (every common one), BlueZ, Python 3.9+
and `sudo` or `doas`. The window uses GTK4 and libadwaita 1.5 or newer (installed by
`install.sh`); older distros such as Debian 12 get the classic window instead. Works on X11 and
Wayland.

### Windows (beta)

Download `WiiGamepad-…-instalador.exe` from the [latest release](https://github.com/AlexGameDev07/wii-gamepad/releases/latest)
and run it. It also installs the ViGEmBus driver (the virtual Xbox controller) if needed. In the
app, click **Emparejar Wiimote** and press the red SYNC button: no need to go through the
Windows Bluetooth settings. A short tutorial shows each section the first time.

It has the same features as on Linux: profiles with the drawn controller and "Configurar con tu
mando", mouse mode with the on-screen keyboard, Nunchuk and Classic, several Wiimotes with their
own name and profile, alerts with sounds, battery and auto power-off. It updates itself from the
app (Ajustes → Actualizaciones). Not yet: Motion Plus, accelerometer or the speaker. There is
also a portable version (`…-portatil.zip`) that does not update itself.

## Pair the Wiimote (first time only)

1. Open your desktop's Bluetooth settings, or run `bluetoothctl` and then `scan on`.
2. Remove the battery cover and press the red **SYNC** button (the LEDs blink). It shows up
   as `Nintendo RVL-CNT-01` (or `-TR`).
3. Pair it. If asked for a PIN, leave it empty or choose "no PIN". With `bluetoothctl`:
   `pair XX:XX:...`, `trust XX:XX:...` and `connect XX:XX:...`.
4. Mark it as **trusted**: from then on pressing 1+2 is enough to reconnect.

You can also do it from the window: **Emparejar un Wiimote** in the sidebar (or ☰ menu →
**Emparejar un Wiimote…**), or with `python3 wii_pair.py`. If Bluetooth is off the window
offers to turn it on, and at the end it asks you to name the Wiimote.

**Used it on a Wii and 1+2 no longer connects?** Syncing it with the console makes the key
saved on the PC useless. On the Wiimote's page, click **Reemparejar** (shown at the top while it's disconnected) and press the red SYNC
button: it forgets the old pairing and makes a new one, keeping its name and profile
(from a terminal: `python3 wii_pair.py XX:XX:...`).

## Usage

![Configuration window](docs/ventana.png)

1. Turn the Wiimote on with 1+2.
2. With `--service` the bridge starts by itself; otherwise run `wii-gamepad` and keep the
   terminal open.
3. Open **Wii Gamepad** from the app menu (`wii-gamepad-config`).

The sidebar lists the connected Wiimotes (player number and battery) and the profiles. Each
Wiimote's page sets its profile and name, tests rumble and shows it drawn live (alone, with Nunchuk or with the Classic), lighting up
each button you press;
each profile's page chooses which Xbox button every button maps to, Steam style: the controller
is drawn with a label on each button; click the label or the button in the drawing to change it.
**Configurar con tu mando** (set up with your controller) works like Steam: an Xbox button lights
up and you press the button you want for it on your controller (the Wiimote, sideways or not,
the Nunchuk or the Classic), and move the stick you want for each stick. While it's open, your
buttons don't reach the game. A switch at the top toggles between the
Wiimote + Nunchuk drawing and the Classic Controller one. The window adapts to its size (when
narrow, the profile's buttons become a list), follows the system's light or dark style and is animated; ☰ →
**Preferencias** has the theme, a switch to turn animations off and alerts. Mouse mode has its own
page in the sidebar.

![Profile editor](docs/perfil.png)

Changes apply instantly and are saved in `~/.config/wii-gamepad/config.json`, with one profile
per game: Recommended (Nunchuk), Rocket League, Geometry Dash, Roblox (gyro camera),
Sideways Wiimote (NES style) and Steam Input (1:1). The **default** profile (the star) is used by
Wiimotes without one of their own; `wii-gamepad --profile "Geometry Dash"` changes it.

## Several Wiimotes

Connect up to 4 Wiimotes: each one is a player with its own virtual Xbox controller, and its LED
shows the player number. Every Wiimote remembers its profile and name (by its Bluetooth address).
If one turns off, its virtual controller stays, so the game doesn't lose it and the Wiimote gets
the same number back. One Wiimote at a time can use mouse mode; Preferences chooses whether
anyone can or only player 1.

### Recommended layout (Wiimote + Nunchuk)

| Wiimote / Nunchuk | Xbox | Why |
|---|---|---|
| Nunchuk stick | Left stick | Movement |
| Z / C (left index) | LT / LB | Left hand triggers |
| B (right index) | RT | Right hand trigger |
| A | A | Main button, under the thumb |
| D-pad ↑ ← → ↓ | Y, X, B, RB | Right thumb, same order as the Xbox diamond |
| − / + | L3 / R3 | Sprint, crouch, aim… |
| 1 / 2 | Back / Start | Pause and map: out of the way so you don't hit them by accident |
| Home | Guide | Steam menu |

## Classic Controller and Classic Pro

Plug a Classic Controller or Classic Controller Pro into the Wiimote and it just works, like
the Nunchuk: both sticks, the D-pad and every button. The bridge takes it over, so games don't
see it as a separate controller, and the Wiimote's buttons keep working too.

By default buttons map by position, like an Xbox controller: b / a / y / x (bottom, right,
left, top) → A / B / X / Y, L / R → LB / RB, ZL / ZR → LT / RT, − / + / Home → Back / Start /
Guide, and each stick to its stick. To map by letter instead (a = A), change it in the
profile's Classic drawing.

**Mouse mode with the Classic:** + and − together toggle it, like on the Wiimote. The left stick
moves the pointer and each button does what its Wiimote/Nunchuk counterpart does (with your
actions and combos from Preferences): b = A (click), a = B (backspace), ZR = Z (right click),
ZL = C (Enter and the combo modifier), L / R = 1 / 2 (Esc / on-screen keyboard), D-pad = D-pad
(scroll), Home = Home. Gyro recentering is still done on the Wiimote.

## Mouse mode

![Mouse mode window](docs/modo-mouse.png)

Press **+ and − together** and the Wiimote drives the desktop mouse; press them again to go back
to gamepad mode (it rumbles and plays a sound). Nunchuk stick (or gyro, or D-pad) moves the
pointer, A/Z click, the D-pad scrolls and goes back/forward, and 2 opens the on-screen keyboard.
Button combinations: with the Nunchuk attached, hold C or Z and press another button. C + D-pad → / ←
switches windows (keep holding C and repeat), Z + D-pad → / ← switches tabs, C + B closes the window,
Z + B closes the tab, and C + Z + B closes the browser window. Create your own with 2 to 4 buttons in
**Modo mouse → Combinaciones** (in the sidebar). When C or Z belongs to a combination, its normal function
runs on release.

Everything is configurable on the **Modo mouse** page in the sidebar, over a drawing of your
controller. A switch at the top picks Wiimote alone, Wiimote + Nunchuk or Classic Controller (it
follows what's plugged in), and every button and combination is named as on that controller: on the
Classic, left click is its b button, not B.

### Aiming with the Motion Plus (Linux)

With a Motion Plus, the pointer can go **where you point**, like on the Wii, without a sensor
bar. On the **Modo mouse → Apuntar con el Motion Plus** page, pick the screen and press
**Calibrar**. First stand or sit at the distance you will play from, and don't move closer or
farther until it ends. The assistant needs no buttons: leave the Wiimote still on the table, step
back, move it left-right and up-down (that's how it finds your Wiimote's axes) and point at four
targets; each one is taken when you hold still. The calibration is saved for that Wiimote.

Then, in mouse mode, **1 + 2** toggles between aiming and moving the pointer with the stick or
D-pad. If it drifts, point at the center of the screen and press **B + D-pad ↓**. **Al apuntar**
has three options: a **bigger pointer** while aiming (GNOME), **Clic firme** (the click lands where
you were pointing right before pressing the button) and **Estabilidad** (how easily the pointer
holds still over something).

The gyro only measures rotation: the pointer follows your wrist, not your arm. If you change
seats, recenter. Not on Windows yet.

### On-screen keyboard

![On-screen keyboard](docs/teclado.png)

In mouse mode, entering a text field shows a keyboard at the bottom of the screen (button 2 also
toggles it). It never steals focus from the field: pick keys with the D-pad or stick, A types,
B deletes, C closes, Z is shift, 1 is space, 2 is Enter and Home (or the «atajos» key) shows
every mouse-mode button and combination as a reminder. It types correctly with your keyboard
layout (latam, es, us…) because it reads it from the desktop. Text fields are detected through
desktop accessibility (AT-SPI); for Firefox and Chrome run
`gsettings set org.gnome.desktop.interface toolkit-accessibility true` and restart the browser.

## Steam Input

Steam sees the virtual controller as a physical one, so its layout is applied *on top of* the
profile here. Remap in only one place: either use the **Steam Input (1:1)** profile and remap in
Steam, or keep Steam's default layout and use this app's profiles.

## Gyro, rumble, alerts and battery

- **Gyro (Motion Plus):** turning the Wiimote moves the camera. In "Aim" mode, pointing to a side
  keeps the camera turning; press **B + D-pad ↓** to recenter. It recalibrates by itself every
  time the Wiimote rests still for a second. If you calibrated the aiming pointer, it uses the axes
  found on your Wiimote; otherwise those of a "-TR" Wiimote.
- **Rumble:** games that rumble an Xbox controller rumble the Wiimote too (its motor is on/off
  only, so soft rumble feels choppy).
- **Alerts:** a sound plays on the PC on connect, disconnect, low battery, recenter, Nunchuk and
  mouse mode. In **Preferencias → Avisos** you choose each sound and whether it also shows a desktop
  notification (by default: connect with the battery level, disconnect, and battery below 20 %
  and 10 %). Add your own sounds to `~/.config/wii-gamepad/sonidos/`. Each Wiimote's battery
  shows in the sidebar and on its page.
- **Battery:** after 10 idle minutes the Wiimote is turned off (`wii-gamepad --idle 20` changes
  it, `--idle 0` disables it). The accelerometer is only enabled by profiles that use tilt.

## Wiimote speaker (experimental)

Alerts can play on the Wiimote as well as the PC. Turn it on in **Preferencias → Experimental**,
which also has the volume, a test button and the choice between its own melodies and the PC sounds
adapted to the speaker; each Wiimote's page has «Probar bocina» too. If you are
updating, run `install.sh` again: it installs the permission this needs.

The sound is rough, uses more battery and may cut rumble while it plays. In our tests, only one of two Wiimotes played sound.

For a deeper test with several formats, stop the bridge and run:

```bash
systemctl --user stop wii-gamepad
sudo python3 wii_speaker_test.py
```

## Roblox (Sober)

Sober ships with controllers turned off (`allow_gamepad_permission`), so it ignores the Wiimote.
The installer turns them on and gives Sober access to controllers (`flatpak override --device=input`).
If you install Sober later, opening Roblox shows a notification with **Activar mandos** (also in
the window's bell); then restart Roblox.

## FAQ

**A Steam game doesn't detect the controller.** In the game's *Properties → Controller*, enable Steam Input.

**The camera moves the wrong way when tilting.** Turn on **Invertir eje vertical** (invert the
vertical axis) in the profile.

**It no longer connects after using it on a Wii.** Pair it again with **Reemparejar**; see
[Pair the Wiimote](#pair-the-wiimote-first-time-only).

**Can I get the old window?** `WII_GAMEPAD_TK=1 wii-gamepad-config` opens the classic one (Tkinter),
used where libadwaita 1.5 isn't available.

## Interface glossary

| In the app | Meaning |
|---|---|
| Emparejar un Wiimote / Reemparejar | Pair a Wiimote / Pair again |
| Perfil, por defecto | Profile, default |
| Configurar con tu mando | Set up with your controller |
| Probar vibración / Probar bocina | Test rumble / Test speaker |
| Puente activo / detenido | Bridge running / stopped (the part that creates the virtual controller) |
| Iniciar / Detener | Start / Stop |
| Modo mouse → Combinaciones | Mouse mode → Button combinations |
| Apuntar con el Motion Plus → Calibrar | Aim with the Motion Plus → Calibrate |
| Cruceta | D-pad |
| Preferencias → Avisos | Preferences → Alerts |
| Apagar sin uso | Turn off when idle |
| Actualizar | Update |

## Tests

No Wiimote needed: they create a fake Wiimote, Nunchuk, Motion Plus and Classic Controller with
`uinput` and check what comes out of the virtual controller (buttons, sticks, gyro, rumble, live
profiles, mouse mode, disconnects, two Wiimotes at once and the Classic). `install-matrix.sh` installs the app on 7 distros using containers.

```sh
python3 tests/test_bridge.py   # requires having run install.sh
python3 tests/test_sober.py    # turning on controllers in Roblox (Sober)
python3 tests/test_pointer.py  # the Motion Plus aiming pointer
tests/install-matrix.sh        # requires podman or docker
python3 docs/escena.py         # regenerates the GIF and screenshots in this README
```

## Contributing

Bug reports are welcome in [Issues](https://github.com/AlexGameDev07/wii-gamepad/issues), in English
or Spanish. Include your distro, your Wiimote model (`RVL-CNT-01` or `-TR`) and what
`wii-gamepad` prints in a terminal.

## Support the project

Wii Gamepad is and will stay free. If it helps you and you want to buy me a coffee,
you can do it on [Ko-fi](https://ko-fi.com/alexdev07). Thanks!

## License and credits

Code under [GPL-3.0-or-later](LICENSE). Sounds: [Interface Sounds](https://kenney.nl/assets/interface-sounds)
by Kenney, public domain ([CC0](sonidos/LICENSE-Kenney.txt)). Icons: Adwaita, by the GNOME Project
([CC BY-SA 3.0](iconos/LICENSE-Adwaita-CC-BY-SA-3.0.txt)).

Not affiliated with or endorsed by Nintendo or Microsoft.
