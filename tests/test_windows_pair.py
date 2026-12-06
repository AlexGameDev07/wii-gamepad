#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Prueba el emparejamiento de Windows con una API de Bluetooth falsa, sin Wiimote.
No demuestra que Windows acepte el PIN: eso solo se ve con un Wiimote de verdad.

    python3 tests/test_windows_pair.py
"""
import contextlib
import ctypes
import io
import sys
import time
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import wii_windows_pair as wp  # noqa: E402

PC = (0x11, 0x22, 0x33, 0x44, 0x55, 0x66)  # en orden rgBytes: 66:55:44:33:22:11
MANDO = (0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6)


class Dispositivo:
    def __init__(self, nombre="Nintendo RVL-CNT-01", direccion=MANDO, **flags):
        self.nombre, self.direccion = nombre, direccion
        self.conectado = flags.get("conectado", False)
        self.recordado = flags.get("recordado", False)
        self.autenticado = flags.get("autenticado", False)
        self.clase = flags.get("clase", 0x002504)

    def rellenar(self, info):
        info.Address.rgBytes[:] = self.direccion
        info.ulClassofDevice = self.clase
        info.fConnected, info.fRemembered, info.fAuthenticated = self.conectado, self.recordado, self.autenticado
        for i, c in enumerate(self.nombre):
            info.szName[i] = ord(c)
        info.szName[len(self.nombre)] = 0


class ApiFalsa:
    """Se comporta como bthprops.cpl y exige el PIN del botón SYNC."""

    def __init__(self, *dispositivos, set_service=wp.ERROR_SUCCESS):
        self.dispositivos = list(dispositivos)
        self.set_service = set_service
        self.pines, self.habilitados, self.quitados, self.inquiries = [], [], [], []
        self.abiertos = 0
        self.pendientes = []
        self.fallos_pin = 0  # cuántas veces responde error 31 antes de aceptar el PIN
        self.callback = None
        self.respuestas = []
        self.con_ex = True  # False: un Windows sin la forma Ex

    def BluetoothFindFirstRadio(self, _params, radio):
        radio._obj.value = 1
        self.abiertos += 1
        return 100

    def BluetoothFindNextRadio(self, _busqueda, _radio):
        return 0

    def BluetoothFindRadioClose(self, _busqueda):
        self.abiertos -= 1
        return 1

    def BluetoothGetRadioInfo(self, _radio, info):
        info._obj.address.rgBytes[:] = PC
        return wp.ERROR_SUCCESS

    def BluetoothFindFirstDevice(self, params, dev):
        self.inquiries.append(params._obj.cTimeoutMultiplier if params._obj.fIssueInquiry else 0)
        self.pendientes = list(self.dispositivos)
        if not self.pendientes:
            return None
        self.abiertos += 1
        self.pendientes.pop(0).rellenar(dev._obj)
        return 200

    def BluetoothFindNextDevice(self, _busqueda, dev):
        if not self.pendientes:
            return 0
        self.pendientes.pop(0).rellenar(dev._obj)
        return 1

    def BluetoothFindDeviceClose(self, _busqueda):
        self.abiertos -= 1
        return 1

    def _buscar(self, direccion):
        return next(d for d in self.dispositivos if d.direccion == tuple(direccion.rgBytes))

    def BluetoothRemoveDevice(self, direccion):
        d = self._buscar(direccion._obj)
        self.quitados.append(d)
        self.dispositivos.remove(d)
        return wp.ERROR_SUCCESS

    def BluetoothAuthenticateDevice(self, _ventana, _radio, dev, pin, largo):
        self.pines.append(tuple(pin[:largo]))
        if self.fallos_pin:
            self.fallos_pin -= 1
            return 31
        if tuple(pin[:largo]) != PC:
            return 1244
        self._buscar(dev._obj.Address).autenticado = True
        return wp.ERROR_SUCCESS

    def __getattr__(self, nombre):
        if nombre.endswith("Ex") and not self.__dict__.get("con_ex", True):
            raise AttributeError(nombre)
        return object.__getattribute__(self, "_" + nombre)

    def _BluetoothRegisterForAuthenticationEx(self, dev, registro, callback, _param):
        self.callback = callback
        registro._obj.value = 300
        return wp.ERROR_SUCCESS

    def BluetoothUnregisterAuthentication(self, registro):
        self.callback = None
        return 1

    def _BluetoothAuthenticateDeviceEx(self, _ventana, _radio, dev, _oob, mitm):
        assert mitm == 0 and self.callback is not None
        params = wp.AuthCallbackParams(authenticationMethod=wp.AUTH_LEGACY)
        ctypes.memmove(ctypes.byref(params.deviceInfo), ctypes.byref(dev._obj), ctypes.sizeof(wp.DeviceInfo))
        self.callback(None, ctypes.pointer(params))
        r = self.respuestas[-1]
        pin = tuple(r.datos.pinInfo.pin[:r.datos.pinInfo.pinLength])
        self.pines.append(pin)
        if self.fallos_pin:
            self.fallos_pin -= 1
            return 31
        if pin != PC or r.authMethod != wp.AUTH_LEGACY or r.bthAddressRemote.ull != dev._obj.Address.ull:
            return 1244
        self._buscar(dev._obj.Address).autenticado = True
        return wp.ERROR_SUCCESS

    def _BluetoothSendAuthenticationResponseEx(self, _radio, respuesta):
        copia = wp.AuthResponse()
        ctypes.memmove(ctypes.byref(copia), ctypes.byref(respuesta._obj), ctypes.sizeof(copia))
        self.respuestas.append(copia)
        return wp.ERROR_SUCCESS

    def BluetoothEnumerateInstalledServices(self, _radio, _dev, servicios, _guids):
        servicios._obj.value = 1
        return wp.ERROR_SUCCESS

    def BluetoothSetServiceState(self, _radio, dev, servicio, estado):
        assert servicio._obj.Data1 == 0x1124 and estado == wp.BLUETOOTH_SERVICE_ENABLE
        self.habilitados.append(wp.mac(dev._obj.Address))
        if self.set_service == wp.ERROR_SUCCESS:
            self._buscar(dev._obj.Address).conectado = True
        return self.set_service


class Estructuras(unittest.TestCase):
    @unittest.skipUnless(ctypes.sizeof(ctypes.c_void_p) == 8, "tamaños de 64 bits")
    def test_miden_lo_mismo_que_en_windows(self):
        self.assertEqual(ctypes.sizeof(wp.RadioInfo), 520)
        self.assertEqual(ctypes.sizeof(wp.DeviceInfo), 560)
        self.assertEqual(ctypes.sizeof(wp.DeviceSearchParams), 40)
        self.assertEqual(ctypes.sizeof(wp.FindRadioParams), 4)
        self.assertEqual(ctypes.sizeof(wp.Guid), 16)
        self.assertEqual(ctypes.sizeof(wp.AuthResponse), 48)  # BLUETOOTH_AUTHENTICATE_RESPONSE
        self.assertEqual(ctypes.sizeof(wp.AuthCallbackParams), 576)
        self.assertEqual(wp.AuthResponse.datos.offset, 12)
        self.assertEqual(wp.AuthResponse.negativeResponse.offset, 44)


class Pin(unittest.TestCase):
    def test_ejemplo_de_wiibrew(self):
        # 11:22:33:44:55:66 da el PIN 66 55 44 33 22 11
        direccion = wp.BluetoothAddress()
        direccion.rgBytes[:] = (0x66, 0x55, 0x44, 0x33, 0x22, 0x11)
        self.assertEqual(wp.mac(direccion), "11:22:33:44:55:66")
        self.assertEqual(tuple(wp.clave(direccion)), (0x66, 0x55, 0x44, 0x33, 0x22, 0x11))

    def test_nombres(self):
        for nombre in ("Nintendo RVL-CNT-01", "Nintendo RVL-CNT-01-TR", "Nintendo RVL-WBC-01"):
            self.assertTrue(wp.es_wiimote(nombre))
        self.assertFalse(wp.es_wiimote("Xbox Wireless Controller"))

    def test_sin_nombre_se_reconoce_por_la_clase(self):
        self.assertTrue(wp.es_wiimote("", 0x002504))
        self.assertTrue(wp.es_wiimote("", 0x000508))
        self.assertFalse(wp.es_wiimote("", 0x240404))  # audífonos
        self.assertFalse(wp.es_wiimote("Mando genérico", 0x000508))

    def test_nombre_fuera_del_plano_basico(self):
        info = wp.DeviceInfo()
        info.szName[:3] = (0xD83C, 0xDFA7, 0x41)  # surrogados de 🎧 y una A
        self.assertEqual(wp.nombre_de(info), "🎧A")


class Emparejar(unittest.TestCase):
    def test_sync_usa_la_direccion_del_pc(self):
        api = ApiFalsa(Dispositivo())
        self.assertEqual(wp.emparejar(api), {"A6:A5:A4:A3:A2:A1"})
        self.assertEqual(api.pines, [PC])
        self.assertEqual(len(api.habilitados), 1)
        self.assertEqual(wp.conectados(api), ["A6:A5:A4:A3:A2:A1"])
        self.assertEqual(api.abiertos, 0)

    def test_1_2_no_usa_pin(self):
        api = ApiFalsa(Dispositivo())
        self.assertEqual(wp.emparejar(api, con_pin=False), {"A6:A5:A4:A3:A2:A1"})
        self.assertEqual(api.pines, [])

    def test_ignora_lo_que_no_es_wiimote(self):
        api = ApiFalsa(Dispositivo("Audífonos", (1, 2, 3, 4, 5, 6)))
        self.assertEqual(wp.emparejar(api), set())
        self.assertEqual(api.pines + api.habilitados, [])

    def test_no_toca_el_ya_conectado(self):
        api = ApiFalsa(Dispositivo(conectado=True, recordado=True, autenticado=True))
        self.assertEqual(wp.emparejar(api), set())
        self.assertEqual(api.habilitados, [])

    def test_ya_autenticado_no_repite_pin(self):
        api = ApiFalsa(Dispositivo(recordado=True, autenticado=True))
        self.assertEqual(wp.emparejar(api), {"A6:A5:A4:A3:A2:A1"})
        self.assertEqual(api.pines, [])

    def test_borra_el_recordado_sin_autenticar(self):
        api = ApiFalsa(Dispositivo(recordado=True))
        self.assertEqual(wp.emparejar(api), set())
        self.assertEqual(len(api.quitados), 1)

    def test_sin_wiimote_sigue_buscando_todas_las_rondas(self):
        api = ApiFalsa(Dispositivo(conectado=True))
        wp.emparejar(api)
        self.assertEqual(api.inquiries, [0] + [wp.INQUIRY] * wp.RONDAS)

    def test_al_emparejar_para_tras_las_rondas_minimas(self):
        api = ApiFalsa(Dispositivo(recordado=True, autenticado=True))
        wp.emparejar(api)
        self.assertEqual(api.inquiries, [0] + [wp.INQUIRY] * wp.RONDAS_MINIMAS)

    def test_empareja_el_que_llega_sin_nombre(self):
        api = ApiFalsa(Dispositivo(""))
        self.assertEqual(wp.emparejar(api), {"A6:A5:A4:A3:A2:A1"})
        self.assertEqual(api.pines, [PC])

    def test_no_toca_audifonos_sin_nombre(self):
        api = ApiFalsa(Dispositivo("", (1, 2, 3, 4, 5, 6), clase=0x240404))
        self.assertEqual(wp.emparejar(api), set())
        self.assertEqual(api.pines + api.habilitados, [])

    def test_si_falla_el_hid_no_lo_cuenta(self):
        api = ApiFalsa(Dispositivo(), set_service=87)
        self.assertEqual(wp.emparejar(api), set())
        self.assertEqual(len(api.habilitados), wp.RONDAS)

    def test_diagnostico_muestra_todo_y_no_empareja(self):
        api = ApiFalsa(Dispositivo(), Dispositivo("Audífonos", (1, 2, 3, 4, 5, 6)))
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            wp.diagnostico(api)
        self.assertIn("'Nintendo RVL-CNT-01'", salida.getvalue())
        self.assertIn("'Audífonos'", salida.getvalue())
        self.assertIn("wiimote=False", salida.getvalue())
        self.assertEqual(api.inquiries, [0] + [wp.INQUIRY] * wp.RONDAS)
        self.assertEqual(api.pines + api.habilitados, [])

    def test_reintenta_el_pin_antes_de_conectar(self):
        api = ApiFalsa(Dispositivo())
        api.fallos_pin = 1
        sin_pin = set()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(wp.emparejar(api, sin_pin=sin_pin), {"A6:A5:A4:A3:A2:A1"})
        self.assertEqual(len(api.pines), 2)
        self.assertEqual(len(api.habilitados), 1)  # no lo conectó sin PIN tras el primer fallo
        self.assertEqual(sin_pin, set())
        self.assertIn("emparejado con PIN", wp.estado(api)[0])

    def test_si_el_pin_nunca_entra_conecta_sin_pin_y_lo_dice(self):
        api = ApiFalsa(Dispositivo())
        api.fallos_pin = 99
        sin_pin = set()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(wp.emparejar(api, sin_pin=sin_pin), {"A6:A5:A4:A3:A2:A1"})
        self.assertEqual(len(api.pines), wp.INTENTOS_PIN)  # sin --pin-ex, solo la antigua
        self.assertEqual(sin_pin, {"A6:A5:A4:A3:A2:A1"})
        self.assertIn("sin PIN", err.getvalue())
        self.assertIn("conectado, sin PIN", wp.estado(api)[0])

    def con_ex(self):
        self.addCleanup(setattr, wp, "USAR_PIN_EX", False)
        self.addCleanup(setattr, wp, "PIN_COLGADO", False)
        wp.USAR_PIN_EX = True

    def test_sin_pin_ex_no_usa_la_forma_ex(self):
        api = ApiFalsa(Dispositivo())
        self.assertEqual(wp.emparejar(api), {"A6:A5:A4:A3:A2:A1"})
        self.assertEqual(api.respuestas, [])

    def test_forma_ex_colgada_no_cuelga_la_busqueda(self):
        self.con_ex()
        api = ApiFalsa(Dispositivo())
        api._BluetoothAuthenticateDeviceEx = lambda *a: time.sleep(5) or 0
        sin_pin = set()
        inicio = time.monotonic()
        with contextlib.redirect_stderr(io.StringIO()) as err, mock.patch.object(wp, "ESPERA_PIN_EX", 0.2):
            self.assertEqual(wp.emparejar(api, sin_pin=sin_pin), {"A6:A5:A4:A3:A2:A1"})
        self.assertLess(time.monotonic() - inicio, 3)
        self.assertIn("no respondió", err.getvalue())
        self.assertEqual(sin_pin, {"A6:A5:A4:A3:A2:A1"})  # se conectó sin PIN
        self.assertEqual(api.pines, [])  # y no probó la forma antigua tras el cuelgue

    def test_forma_ex_manda_el_pin_en_bytes(self):
        self.con_ex()
        api = ApiFalsa(Dispositivo())
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            self.assertEqual(wp.emparejar(api), {"A6:A5:A4:A3:A2:A1"})
        self.assertEqual(api.pines, [PC])  # solo la forma Ex: no hizo falta la antigua
        self.assertEqual(api.respuestas[0].datos.pinInfo.pinLength, 6)
        self.assertIn("PIN aceptado", salida.getvalue())

    def test_si_falla_ex_prueba_la_antigua(self):
        self.con_ex()
        api = ApiFalsa(Dispositivo())
        api.fallos_pin = 1  # falla la Ex, entra la antigua en el mismo intento
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(wp.emparejar(api), {"A6:A5:A4:A3:A2:A1"})
        self.assertEqual(len(api.pines), 2)

    def test_windows_sin_forma_ex(self):
        self.con_ex()
        api = ApiFalsa(Dispositivo())
        api.con_ex = False
        self.assertEqual(wp.emparejar(api), {"A6:A5:A4:A3:A2:A1"})
        self.assertEqual(api.respuestas, [])
        self.assertEqual(api.pines, [PC])

    def test_varios_wiimotes(self):
        otro = (0xB1, 0xB2, 0xB3, 0xB4, 0xB5, 0xB6)
        api = ApiFalsa(Dispositivo(), Dispositivo("Nintendo RVL-CNT-01-TR", otro))
        self.assertEqual(wp.emparejar(api), {"A6:A5:A4:A3:A2:A1", "B6:B5:B4:B3:B2:B1"})


class MandoFalso:
    """Se comporta como MandoHid: guarda lo escrito y entrega los reportes de la lista."""

    def __init__(self, *reportes, acepta=True):
        self.reportes, self.acepta, self.escritos = list(reportes), acepta, []

    def escribir(self, reporte):
        self.escritos.append(bytes(reporte))
        return "WriteFile" if self.acepta else None

    def leer(self, _ms):
        return self.reportes.pop(0) if self.reportes else None


class Hid(unittest.TestCase):
    @unittest.skipUnless(ctypes.sizeof(ctypes.c_void_p) == 8, "tamaños de 64 bits")
    def test_estructuras_miden_lo_mismo_que_en_windows(self):
        self.assertEqual(ctypes.sizeof(wp.SpDeviceInterfaceData), 32)
        self.assertEqual(ctypes.sizeof(wp.HiddAttributes), 12)
        self.assertEqual(ctypes.sizeof(wp.HidpCaps), 64)
        self.assertEqual(ctypes.sizeof(wp.Overlapped), 32)

    def test_botones(self):
        self.assertEqual(wp.botones(bytes((0x30, 0x00, 0x00))), [])
        self.assertEqual(wp.botones(bytes((0x30, 0x08, 0x08))), ["Arriba", "A"])
        self.assertEqual(wp.botones(bytes((0x31, 0x10, 0x93, 0, 0, 0))), ["1", "2", "+", "-", "Home"])
        self.assertIsNone(wp.botones(bytes((0x3D, 0xFF, 0xFF))))  # solo extensión
        self.assertIsNone(wp.botones(bytes((0x21,))))

    def test_pila(self):
        self.assertEqual(wp.pila(bytes((0x20, 0, 0, 0, 0, 0, 0xC8))), 100)
        self.assertEqual(wp.pila(bytes((0x20, 0, 0, 0, 0, 0, 0x64))), 50)
        self.assertIsNone(wp.pila(bytes((0x30, 0, 0))))

    def test_probar_enciende_el_led_y_muestra_cambios(self):
        mando = MandoFalso(bytes((0x20, 0, 0, 0, 0, 0, 0xC8)), bytes((0x30, 0, 0x08)),
                           bytes((0x30, 0, 0x08)), bytes((0x30, 0, 0)))
        salida = io.StringIO()
        self.assertTrue(wp.probar(mando, duracion=0.05, salida=salida))
        texto = salida.getvalue()
        self.assertEqual(mando.escritos[:3], [wp.LED_1, wp.MODO_BOTONES, wp.PEDIR_ESTADO])
        self.assertIn("Pila: 100 %", texto)
        self.assertEqual(texto.count("Botones: A"), 1)  # el repetido no se vuelve a mostrar
        self.assertIn("Botones: (ninguno)", texto)
        self.assertEqual(mando.escritos.count(wp.MODO_BOTONES), 2)  # repetido tras el estado

    def test_probar_avisa_si_no_responde(self):
        mando = MandoFalso(acepta=False)
        self.assertFalse(wp.probar(mando, duracion=0.05, salida=io.StringIO()))
        self.assertEqual(mando.escritos, [wp.LED_1])

    def test_xbox_pulsa_y_suelta(self):
        class PadFalso:
            def __init__(self): self.pulsados, self.updates = set(), 0
            def press_button(self, button): self.pulsados.add(button)
            def release_button(self, button): self.pulsados.discard(button)
            def update(self): self.updates += 1

        falso = PadFalso()
        pad = wp.PadXbox(falso, {x: x for x in wp.XBOX.values()})
        mando = MandoFalso(bytes((0x30, 0x08, 0x08)))
        wp.escuchar(mando, pad.aplicar, duracion=0.05, salida=io.StringIO())
        self.assertEqual(falso.pulsados, {"DPAD_UP", "A"})
        pad.soltar_todo()
        self.assertEqual(falso.pulsados, set())
        self.assertEqual(falso.updates, 2)

    def test_xbox_cubre_todos_los_botones(self):
        self.assertEqual(set(wp.XBOX), {n for _, _, n in wp.BOTONES})

    def test_escribir_rellena_y_recuerda_el_metodo_que_sirve(self):
        class Kernel:
            def CreateEventW(self, *_): return 1
            def WriteFile(self, *_): return 0  # falla sin IO_PENDING
            def CloseHandle(self, _): return 1

        class HidFalso:
            def __init__(self): self.enviados = []
            def HidD_SetOutputReport(self, _h, datos, largo):
                self.enviados.append(datos.raw[:largo])
                return 1

        hid = HidFalso()
        mando = wp.MandoHid(hid, Kernel(), 5, 22, 22)
        self.assertEqual(mando.escribir(wp.LED_1), "HidD_SetOutputReport")
        self.assertEqual(hid.enviados, [wp.LED_1 + bytes(20)])
        mando._write_file = lambda _d: self.fail("ya sabía que WriteFile no sirve")
        self.assertEqual(mando.escribir(wp.MODO_BOTONES), "HidD_SetOutputReport")


if __name__ == "__main__":
    unittest.main(buffer=True)
