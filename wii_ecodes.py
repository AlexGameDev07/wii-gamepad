#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Los códigos de evdev que usan wii_gamepad.py y wii_keyboard.py, para importarlos donde no hay
python-evdev (Windows). Valores de linux/input-event-codes.h; generado con el evdev de Linux."""
from collections import namedtuple

AbsInfo = namedtuple("AbsInfo", "value min max fuzz flat resolution")


class e:  # noqa: N801  (se usa como el módulo evdev.ecodes)
    ABS_HAT0X = 16
    ABS_HAT0Y = 17
    ABS_HAT1X = 18
    ABS_HAT1Y = 19
    ABS_HAT2X = 20
    ABS_HAT2Y = 21
    ABS_RX = 3
    ABS_RY = 4
    ABS_RZ = 5
    ABS_X = 0
    ABS_Y = 1
    ABS_Z = 2
    BTN_1 = 257
    BTN_2 = 258
    BTN_A = 304
    BTN_B = 305
    BTN_C = 306
    BTN_LEFT = 272
    BTN_MIDDLE = 274
    BTN_MODE = 316
    BTN_RIGHT = 273
    BTN_SELECT = 314
    BTN_START = 315
    BTN_THUMBL = 317
    BTN_THUMBR = 318
    BTN_TL = 310
    BTN_TL2 = 312
    BTN_TR = 311
    BTN_TR2 = 313
    BTN_X = 307
    BTN_Y = 308
    BTN_Z = 309
    BUS_USB = 3
    EV_ABS = 3
    EV_FF = 21
    EV_KEY = 1
    EV_REL = 2
    EV_SYN = 0
    EV_UINPUT = 257
    FF_RUMBLE = 80
    KEY_1 = 2
    KEY_102ND = 86
    KEY_A = 30
    KEY_BACKSPACE = 14
    KEY_C = 46
    KEY_DOWN = 108
    KEY_ENTER = 28
    KEY_ESC = 1
    KEY_F11 = 87
    KEY_F4 = 62
    KEY_F5 = 63
    KEY_LEFT = 105
    KEY_LEFTALT = 56
    KEY_LEFTCTRL = 29
    KEY_LEFTMETA = 125
    KEY_LEFTSHIFT = 42
    KEY_MICMUTE = 248
    KEY_MUTE = 113
    KEY_NEXT = 407
    KEY_PLAYPAUSE = 164
    KEY_PREVIOUS = 412
    KEY_RIGHT = 106
    KEY_RIGHTALT = 100
    KEY_SLASH = 53
    KEY_SPACE = 57
    KEY_SYSRQ = 99
    KEY_T = 20
    KEY_TAB = 15
    KEY_UP = 103
    KEY_V = 47
    KEY_VOLUMEDOWN = 114
    KEY_VOLUMEUP = 115
    KEY_W = 17
    KEY_X = 45
    KEY_Z = 44
    REL_WHEEL = 8
    REL_X = 0
    REL_Y = 1
    UI_FF_ERASE = 2
    UI_FF_UPLOAD = 1
