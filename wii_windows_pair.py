#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AlexDev07
"""Empareja Wiimotes en Windows sin que el usuario escriba ningún PIN.

El PIN del Wiimote son 6 bytes binarios: una dirección Bluetooth al revés. Windows no
deja teclearlos, pero su API sí los acepta. Sigue los mismos pasos que Dolphin
(Source/Core/Core/HW/WiimoteReal/IOWin.cpp, GPL-2.0-or-later):

    python wii_windows_pair.py           # botón rojo SYNC: queda emparejado para siempre
    python wii_windows_pair.py --rapido  # 1+2: sin PIN, pero hay que repetirlo cada vez
    python wii_windows_pair.py --olvidar # quita los Wiimotes guardados en Windows
    python wii_windows_pair.py --estado  # cuáles conoce Windows, conectados y con PIN o no
    python wii_windows_pair.py --probar  # enciende el LED 1 y muestra los botones que pulsas
    python wii_windows_pair.py --xbox    # y además los manda a un mando de Xbox virtual
"""
import argparse
import ctypes
import re
import sys
import threading
import time

BLUETOOTH_SERVICE_ENABLE = 1
ERROR_SUCCESS = 0
ERROR_NO_MORE_ITEMS = 259
ERROR_MORE_DATA = 234
INQUIRY = 3  # en unidades de 1,28 s
RONDAS = 8  # unos 30 s: da tiempo a abrir la tapa y cubre el parpadeo de SYNC entero
RONDAS_MINIMAS = 3  # Windows rara vez lo consigue a la primera
# La forma Ex del PIN (por callback) está en pruebas: en la primera PC donde se probó se quedó
# colgada. Solo se usa con --pin-ex, y con un límite de tiempo.
USAR_PIN_EX = False
ESPERA_PIN_EX = 15  # s
PIN_COLGADO = False  # una autenticación quedó colgada: no se intenta otra (se conecta sin PIN)
INTENTOS_PIN = 3  # el PIN suele fallar la primera vez (error 31) y entrar en la siguiente
NOMBRES = ("Nintendo RVL-CNT", "Nintendo RVL-WBC")  # Wiimote y Balance Board
CLASES = (0x002504, 0x000508)  # RVL-CNT-01 y RVL-CNT-01-TR, por si Windows no resuelve el nombre


# Tipos de tamaño fijo y no los de wintypes: DWORD mide 8 bytes en Linux y las pruebas
# comprueban allí que estas estructuras miden lo mismo que en Windows.
class BluetoothAddress(ctypes.Union):
    _fields_ = [("ull", ctypes.c_uint64), ("rgBytes", ctypes.c_uint8 * 6)]


class SystemTime(ctypes.Structure):
    _fields_ = [("campos", ctypes.c_uint16 * 8)]


class FindRadioParams(ctypes.Structure):
    _fields_ = [("dwSize", ctypes.c_uint32)]


class RadioInfo(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("address", BluetoothAddress),
        ("szName", ctypes.c_uint16 * 248),
        ("ulClassofDevice", ctypes.c_uint32),
        ("lmpSubversion", ctypes.c_uint16),
        ("manufacturer", ctypes.c_uint16),
    ]


class DeviceSearchParams(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("fReturnAuthenticated", ctypes.c_int32),
        ("fReturnRemembered", ctypes.c_int32),
        ("fReturnUnknown", ctypes.c_int32),
        ("fReturnConnected", ctypes.c_int32),
        ("fIssueInquiry", ctypes.c_int32),
        ("cTimeoutMultiplier", ctypes.c_uint8),
        ("hRadio", ctypes.c_void_p),
    ]


class DeviceInfo(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("Address", BluetoothAddress),
        ("ulClassofDevice", ctypes.c_uint32),
        ("fConnected", ctypes.c_int32),
        ("fRemembered", ctypes.c_int32),
        ("fAuthenticated", ctypes.c_int32),
        ("stLastSeen", SystemTime),
        ("stLastUsed", SystemTime),
        ("szName", ctypes.c_uint16 * 248),
    ]


class Guid(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_uint8 * 8),
    ]


class AuthCallbackParams(ctypes.Structure):
    """BLUETOOTH_AUTHENTICATION_CALLBACK_PARAMS: lo que Windows pasa al pedir el PIN."""
    _fields_ = [
        ("deviceInfo", DeviceInfo),
        ("authenticationMethod", ctypes.c_uint32),
        ("ioCapability", ctypes.c_uint32),
        ("authenticationRequirements", ctypes.c_uint32),
        ("valor", ctypes.c_uint32),  # Numeric_Value / Passkey
    ]


class PinInfo(ctypes.Structure):
    _fields_ = [("pin", ctypes.c_uint8 * 16), ("pinLength", ctypes.c_uint8)]


class RespuestaDatos(ctypes.Union):
    _fields_ = [("pinInfo", PinInfo), ("oob", ctypes.c_uint8 * 32), ("numero", ctypes.c_uint32)]


class AuthResponse(ctypes.Structure):
    """BLUETOOTH_AUTHENTICATE_RESPONSE."""
    _fields_ = [
        ("bthAddressRemote", BluetoothAddress),
        ("authMethod", ctypes.c_uint32),
        ("datos", RespuestaDatos),
        ("negativeResponse", ctypes.c_uint8),
    ]


AUTH_LEGACY = 1  # BLUETOOTH_AUTHENTICATION_METHOD_LEGACY: PIN de toda la vida, el del Wiimote
METODOS = {1: "PIN", 2: "OOB", 3: "comparación numérica", 4: "aviso de clave", 5: "clave"}
# BOOL CALLBACK (LPVOID, PBLUETOOTH_AUTHENTICATION_CALLBACK_PARAMS); CFUNCTYPE fuera de Windows (pruebas)
AuthCallback = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(
    ctypes.c_int32, ctypes.c_void_p, ctypes.POINTER(AuthCallbackParams))


HID_SERVICE = Guid(0x00001124, 0x0000, 0x1000, (ctypes.c_uint8 * 8)(0x80, 0x00, 0x00, 0x80, 0x5F, 0x9B, 0x34, 0xFB))


def cargar_api():
    """bthprops.cpl con los tipos de cada función. Solo existe en Windows."""
    api = ctypes.WinDLL("bthprops.cpl", use_last_error=True)
    h = ctypes.c_void_p
    p = ctypes.c_void_p  # todo lo demás son punteros a las estructuras de arriba
    for nombre, res, args in (
        ("BluetoothFindFirstRadio", h, [p, p]),
        ("BluetoothFindNextRadio", ctypes.c_int32, [h, p]),
        ("BluetoothFindRadioClose", ctypes.c_int32, [h]),
        ("BluetoothGetRadioInfo", ctypes.c_uint32, [h, p]),
        ("BluetoothFindFirstDevice", h, [p, p]),
        ("BluetoothFindNextDevice", ctypes.c_int32, [h, p]),
        ("BluetoothFindDeviceClose", ctypes.c_int32, [h]),
        ("BluetoothRemoveDevice", ctypes.c_uint32, [p]),
        ("BluetoothAuthenticateDevice", ctypes.c_uint32, [h, h, p, p, ctypes.c_uint32]),
        ("BluetoothEnumerateInstalledServices", ctypes.c_uint32, [h, p, p, p]),
        ("BluetoothSetServiceState", ctypes.c_uint32, [h, p, p, ctypes.c_uint32]),
    ):
        fn = getattr(api, nombre)
        fn.restype, fn.argtypes = res, args
    # La forma «Ex»: Windows nos pide el PIN por un callback y le contestamos con bytes crudos.
    for nombre, res, args in (
        ("BluetoothRegisterForAuthenticationEx", ctypes.c_uint32, [p, p, AuthCallback, p]),
        ("BluetoothUnregisterAuthentication", ctypes.c_int32, [h]),
        ("BluetoothAuthenticateDeviceEx", ctypes.c_uint32, [h, h, p, p, ctypes.c_uint32]),
        ("BluetoothSendAuthenticationResponseEx", ctypes.c_uint32, [h, p]),
    ):
        try:
            fn = getattr(api, nombre)
        except AttributeError:
            continue  # Windows muy viejo: queda la forma antigua
        fn.restype, fn.argtypes = res, args
    return api


def ultimo_error():
    return getattr(ctypes, "get_last_error", lambda: 0)()


def cerrar_handle(handle):
    if sys.platform == "win32":
        ctypes.windll.kernel32.CloseHandle(handle)


def mac(direccion):
    """rgBytes guarda la dirección al revés de como se escribe."""
    return ":".join(f"{b:02X}" for b in reversed(direccion.rgBytes))


def nombre_de(info):
    return bytes(info.szName).decode("utf-16-le", "replace").split("\0")[0]


def es_wiimote(nombre, clase=0):
    return nombre.startswith(NOMBRES) or (not nombre and clase in CLASES)


def clave(direccion):
    """El PIN: los 6 bytes de la dirección, cada uno en su propio WCHAR.

    rgBytes ya va al revés, que es justo el orden que espera el Wiimote."""
    return (ctypes.c_uint16 * 6)(*direccion.rgBytes)


def radios(api):
    """Cada adaptador Bluetooth como (handle, RadioInfo)."""
    params = FindRadioParams(ctypes.sizeof(FindRadioParams))
    radio = ctypes.c_void_p()
    busqueda = api.BluetoothFindFirstRadio(ctypes.byref(params), ctypes.byref(radio))
    if not busqueda:
        return
    try:
        while True:
            info = RadioInfo(dwSize=ctypes.sizeof(RadioInfo))
            try:
                if api.BluetoothGetRadioInfo(radio, ctypes.byref(info)) == ERROR_SUCCESS:
                    yield radio, info
            finally:
                cerrar_handle(radio)
            if not api.BluetoothFindNextRadio(busqueda, ctypes.byref(radio)):
                break
    finally:
        api.BluetoothFindRadioClose(busqueda)


def dispositivos(api, inquiry):
    """Cada dispositivo como (radio, RadioInfo, DeviceInfo). inquiry=0 da solo los conocidos."""
    for radio, radio_info in radios(api):
        params = DeviceSearchParams(
            dwSize=ctypes.sizeof(DeviceSearchParams),
            fReturnAuthenticated=True, fReturnRemembered=True, fReturnUnknown=True, fReturnConnected=True,
            fIssueInquiry=inquiry > 0, cTimeoutMultiplier=inquiry, hRadio=radio,
        )
        dev = DeviceInfo(dwSize=ctypes.sizeof(DeviceInfo))
        busqueda = api.BluetoothFindFirstDevice(ctypes.byref(params), ctypes.byref(dev))
        if not busqueda:
            error = ultimo_error()
            if error != ERROR_NO_MORE_ITEMS:
                print(f"No se pudo buscar dispositivos (error {error})", file=sys.stderr)
            continue
        try:
            while True:
                yield radio, radio_info, dev
                if not api.BluetoothFindNextDevice(busqueda, ctypes.byref(dev)):
                    break
        finally:
            api.BluetoothFindDeviceClose(busqueda)


def wiimotes(api, inquiry):
    return (d for d in dispositivos(api, inquiry) if es_wiimote(nombre_de(d[2]), d[2].ulClassofDevice))


def diagnostico(api, rondas=RONDAS):
    """Muestra todo lo que devuelve Windows, sin emparejar nada."""
    for radio, info in radios(api):
        print(f"Adaptador: {nombre_de(info)!r} {mac(info.address)} "
              f"fabricante={info.manufacturer} lmp=0x{info.lmpSubversion:04X}")
    for ronda in range(rondas + 1):
        inquiry = INQUIRY if ronda else 0
        print(f"--- {'búsqueda ' + str(ronda) if ronda else 'ya conocidos'}")
        inicio = time.monotonic()
        total = 0
        for _, _, dev in dispositivos(api, inquiry):
            total += 1
            print(f"{mac(dev.Address)} {nombre_de(dev)!r} clase=0x{dev.ulClassofDevice:06X} "
                  f"conectado={bool(dev.fConnected)} recordado={bool(dev.fRemembered)} "
                  f"autenticado={bool(dev.fAuthenticated)} "
                  f"wiimote={es_wiimote(nombre_de(dev), dev.ulClassofDevice)}")
        print(f"{total} dispositivos en {time.monotonic() - inicio:.1f} s")


def quitar(api, condicion):
    """Borra de Windows los Wiimotes que cumplan condicion(dev). Devuelve cuántos."""
    quitados = 0
    for _, _, dev in wiimotes(api, 0):
        if condicion(dev):
            quitados += api.BluetoothRemoveDevice(ctypes.byref(dev.Address)) == ERROR_SUCCESS
    return quitados


def quitar_inservibles(api):
    """Un Wiimote recordado pero sin autenticar no se puede reconectar: hay que borrarlo."""
    return quitar(api, lambda d: d.fRemembered and not d.fConnected and not d.fAuthenticated)


def autenticar_ex(api, radio, radio_info, dev):
    """Empareja respondiendo nosotros a la petición de PIN, con los 6 bytes tal cual.

    BluetoothAuthenticateDevice recibe el PIN como texto (WCHAR) y en algunas PCs falla
    siempre con el error 31; aquí el PIN va como bytes en BLUETOOTH_PIN_INFO.
    Devuelve (resultado, texto para el diagnóstico)."""
    if not hasattr(api, "BluetoothAuthenticateDeviceEx"):
        return None, "sin forma Ex"
    pin = bytes(radio_info.address.rgBytes)
    visto = {}

    def responder(_param, params):
        p = params.contents
        visto["metodo"] = p.authenticationMethod
        r = AuthResponse()
        r.bthAddressRemote.ull = p.deviceInfo.Address.ull
        r.authMethod = p.authenticationMethod
        if p.authenticationMethod == AUTH_LEGACY:
            r.datos.pinInfo.pin[:len(pin)] = pin
            r.datos.pinInfo.pinLength = len(pin)
        else:  # no debería pasar con un Wiimote; se acepta lo que proponga Windows
            r.datos.numero = p.valor
        visto["respuesta"] = api.BluetoothSendAuthenticationResponseEx(radio, ctypes.byref(r))
        return 1

    callback = AuthCallback(responder)  # hay que guardarlo vivo mientras dure
    registro = ctypes.c_void_p()
    res = api.BluetoothRegisterForAuthenticationEx(ctypes.byref(dev), ctypes.byref(registro), callback, None)
    if res != ERROR_SUCCESS:
        return res, f"no se pudo registrar (error {res})"
    try:
        res = api.BluetoothAuthenticateDeviceEx(None, radio, ctypes.byref(dev), None, 0)  # sin MITM
    finally:
        api.BluetoothUnregisterAuthentication(registro)
    if "metodo" not in visto:
        detalle = "Windows no pidió el PIN"
    else:
        detalle = (f"pidió {METODOS.get(visto['metodo'], visto['metodo'])}, "
                   f"respuesta {visto.get('respuesta')}")
    return res, detalle


def autenticar_ex_con_limite(api, radio, radio_info, dev, espera=None):
    """autenticar_ex en otro hilo, para que no cuelgue la búsqueda si Windows nunca responde.
    Si se pasa del tiempo, la forma Ex queda desactivada el resto de la sesión."""
    global USAR_PIN_EX, PIN_COLGADO
    resultado = []
    hilo = threading.Thread(target=lambda: resultado.append(autenticar_ex(api, radio, radio_info, dev)),
                            daemon=True)
    hilo.start()
    hilo.join(ESPERA_PIN_EX if espera is None else espera)
    if hilo.is_alive():
        USAR_PIN_EX, PIN_COLGADO = False, True
        return None, f"Windows no respondió en {ESPERA_PIN_EX} s; ya no se usa la forma Ex"
    return resultado[0]


def autenticar(api, radio, radio_info, dev):
    """Con el botón SYNC el Wiimote espera la dirección del PC como PIN. Con --pin-ex, primero
    la forma Ex (PIN en bytes); si no, o si falla, la antigua (la de Dolphin)."""
    if PIN_COLGADO:
        return False
    res_ex, detalle = (autenticar_ex_con_limite(api, radio, radio_info, dev) if USAR_PIN_EX
                       else (None, "sin probar"))
    if res_ex is None and "no respondió" in detalle:
        print(f"{mac(dev.Address)}: {detalle}", file=sys.stderr)
        return False  # con una autenticación colgada, otra también podría colgarse
    if res_ex == ERROR_SUCCESS:
        res = ERROR_SUCCESS
    else:
        pin = clave(radio_info.address)
        res = api.BluetoothAuthenticateDevice(None, radio, ctypes.byref(dev), pin, len(pin))
    if res != ERROR_SUCCESS:
        print(f"{mac(dev.Address)}: no aceptó el PIN (error {res}"
              + (f"; Ex: error {res_ex}, {detalle})" if USAR_PIN_EX else ")"), file=sys.stderr)
        return False
    if res_ex == ERROR_SUCCESS:
        print(f"{mac(dev.Address)}: PIN aceptado ({detalle})")
    # Sin esto el Wiimote no recuerda el emparejamiento.
    servicios = ctypes.c_uint32()
    api.BluetoothEnumerateInstalledServices(radio, ctypes.byref(dev), ctypes.byref(servicios), None)
    return True


def emparejar(api, con_pin=True, rondas=RONDAS, sin_pin=None):
    """Busca Wiimotes y activa su servicio HID. Devuelve las MAC emparejadas.

    Con 1+2 no hay PIN: basta con activar el servicio. Usar el método equivocado hace
    que Windows lo desconecte al instante. Con SYNC, si el PIN falla se reintenta en las
    rondas siguientes; si no entra en INTENTOS_PIN, se conecta sin PIN (funciona, pero
    Windows no lo recuerda) y su MAC se añade a sin_pin."""
    quitar_inservibles(api)
    emparejados = set()
    fallos = {}
    sin_pin = set() if sin_pin is None else sin_pin
    for ronda in range(rondas):
        print(f"Buscando... ({ronda + 1}/{rondas})", flush=True)
        for radio, radio_info, dev in wiimotes(api, INQUIRY):
            direccion = mac(dev.Address)
            if dev.fConnected or direccion in emparejados:
                continue
            if con_pin and not dev.fAuthenticated and not autenticar(api, radio, radio_info, dev):
                fallos[direccion] = fallos.get(direccion, 0) + 1
                if fallos[direccion] < INTENTOS_PIN and ronda + 1 < rondas:
                    continue  # que lo reintente mientras sigue parpadeando
                print(f"{direccion}: se conecta sin PIN; Windows no lo recordará", file=sys.stderr)
                sin_pin.add(direccion)
            res = api.BluetoothSetServiceState(
                radio, ctypes.byref(dev), ctypes.byref(HID_SERVICE), BLUETOOTH_SERVICE_ENABLE)
            if res == ERROR_SUCCESS:
                emparejados.add(direccion)
            else:
                sin_pin.discard(direccion)
                print(f"{direccion}: no se pudo activar el HID (error {res})", file=sys.stderr)
        pendientes = set(fallos) - emparejados
        if emparejados and not pendientes and ronda + 1 >= RONDAS_MINIMAS:
            break
    return emparejados


def estado(api):
    """Una línea por cada Wiimote que Windows conoce: si está conectado y si quedó con PIN."""
    return [f"  {mac(d.Address)} {nombre_de(d) or '(sin nombre)'}: "
            f"{'conectado' if d.fConnected else 'desconectado'}, "
            f"{'emparejado con PIN' if d.fAuthenticated else 'sin PIN'}"
            for _, _, d in wiimotes(api, 0)]


def conectados(api):
    return sorted(mac(dev.Address) for _, _, dev in wiimotes(api, 0) if dev.fConnected)


# --- Apagar un Wiimote (como DS4Windows): cortarle el Bluetooth, y al perderlo se apaga ---

IOCTL_BTH_DISCONNECT_DEVICE = 0x41000C
CR_SUCCESS = 0


class DevPropKey(ctypes.Structure):
    _fields_ = [("fmtid", Guid), ("pid", ctypes.c_uint32)]


# DEVPKEY_Device_InstanceId: {78c34fc8-104a-4aca-9ea4-524d52996e57}, 256
INSTANCE_ID = DevPropKey(Guid(0x78C34FC8, 0x104A, 0x4ACA, (ctypes.c_uint8 * 8)(0x9E, 0xA4, 0x52, 0x4D, 0x52, 0x99,
                                                                                 0x6E, 0x57)), 256)


def mac_de_id(id_dispositivo):
    r"""La MAC del id de un dispositivo Bluetooth de Windows, que la lleva al final:
    BTHENUM\{00001124-...}_VID&0002057E_PID&0306\8&2A6A21A3&0&B8AE6E23280B_C00000000."""
    m = re.search(r"[&\\]([0-9A-F]{12})_C[0-9A-F]*$", id_dispositivo.upper())
    return ":".join(m.group(1)[i:i + 2] for i in range(0, 12, 2)) if m else None


def mac_de_ruta(ruta):
    """La MAC del Wiimote de una ruta HID: la del dispositivo Bluetooth del que cuelga. None si no se sabe."""
    cm = ctypes.WinDLL("cfgmgr32")
    tipo, largo = ctypes.c_uint32(), ctypes.c_uint32(0)
    cm.CM_Get_Device_Interface_PropertyW(ruta, ctypes.byref(INSTANCE_ID), ctypes.byref(tipo), None,
                                         ctypes.byref(largo), 0)
    if not largo.value:
        return None
    buf = ctypes.create_string_buffer(largo.value)
    if cm.CM_Get_Device_Interface_PropertyW(ruta, ctypes.byref(INSTANCE_ID), ctypes.byref(tipo), buf,
                                            ctypes.byref(largo), 0) != CR_SUCCESS:
        return None
    instancia = buf.raw.decode("utf-16-le").split("\0")[0]
    nodo = ctypes.c_uint32()
    if cm.CM_Locate_DevNodeW(ctypes.byref(nodo), instancia, 0) != CR_SUCCESS:
        return None
    padre = ctypes.c_uint32()
    for _ in range(3):  # el HID cuelga del dispositivo Bluetooth (a veces con un nivel de por medio)
        if cm.CM_Get_Parent(ctypes.byref(padre), nodo, 0) != CR_SUCCESS:
            return None
        texto = ctypes.create_unicode_buffer(512)
        if cm.CM_Get_Device_IDW(padre, texto, len(texto), 0) != CR_SUCCESS:
            return None
        if direccion := mac_de_id(texto.value):
            return direccion
        nodo = ctypes.c_uint32(padre.value)
    return None


def desconectar(api, direccion):
    """Corta la conexión Bluetooth del Wiimote (que entonces se apaga). True si algún adaptador lo hizo."""
    numero = ctypes.c_uint64(int(direccion.replace(":", ""), 16))
    devuelto = ctypes.c_uint32()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    p = ctypes.c_void_p
    kernel32.DeviceIoControl.restype = ctypes.c_int32
    kernel32.DeviceIoControl.argtypes = [p, ctypes.c_uint32, p, ctypes.c_uint32, p, ctypes.c_uint32, p, p]
    hecho = False
    for radio, _ in radios(api):
        if kernel32.DeviceIoControl(radio, IOCTL_BTH_DISCONNECT_DEVICE, ctypes.byref(numero), 8, None, 0,
                                    ctypes.byref(devuelto), None):
            hecho = True
    return hecho


# --- Leer el Wiimote ya emparejado, por HID (como Dolphin en IOWin.cpp) ---

NINTENDO = 0x057E
PRODUCTOS = (0x0306, 0x0330)  # RVL-CNT-01 y RVL-CNT-01-TR
LARGO_REPORTE = 22  # lo que Windows suele pedir para el Wiimote si HidP_GetCaps no responde
# Bits de los dos bytes de botones que traen los reportes 0x20-0x3F (salvo 0x3D)
BOTONES = (
    (0, 0x08, "Arriba"), (0, 0x04, "Abajo"), (0, 0x01, "Izquierda"), (0, 0x02, "Derecha"),
    (1, 0x08, "A"), (1, 0x04, "B"), (1, 0x02, "1"), (1, 0x01, "2"),
    (0, 0x10, "+"), (1, 0x10, "-"), (1, 0x80, "Home"),
)
LED_1 = bytes((0x11, 0x10))
MODO_BOTONES = bytes((0x12, 0x00, 0x30))  # solo botones, sin acelerómetro: gasta menos pila
PEDIR_ESTADO = bytes((0x15, 0x00))
PILA_LLENA = 0xC8


def botones(reporte):
    """Nombres de los botones pulsados, o None si el reporte no trae botones."""
    if len(reporte) < 3 or not 0x20 <= reporte[0] <= 0x3F or reporte[0] == 0x3D:
        return None
    return [nombre for byte, bit, nombre in BOTONES if reporte[1 + byte] & bit]


def pila(reporte):
    """Porcentaje de pila de un reporte de estado (0x20), o None."""
    if len(reporte) < 7 or reporte[0] != 0x20:
        return None
    return min(100, reporte[6] * 100 // PILA_LLENA)


def escuchar(mando, al_cambiar, duracion=None, salida=sys.stdout):
    """Enciende el LED 1 y llama a al_cambiar(pulsados) cada vez que cambian los botones,
    hasta Ctrl+C. Devuelve False si el mando no responde."""
    metodo = mando.escribir(LED_1)
    if not metodo:
        return False
    print(f"LED 1 encendido (escritura con {metodo}). Pulsa botones; Ctrl+C para salir.", file=salida, flush=True)
    mando.escribir(MODO_BOTONES)
    mando.escribir(PEDIR_ESTADO)
    anteriores = None
    fin = None if duracion is None else time.monotonic() + duracion
    try:
        while fin is None or time.monotonic() < fin:
            reporte = mando.leer(100)
            if not reporte:
                continue
            if (nivel := pila(reporte)) is not None:
                print(f"Pila: {nivel} %", file=salida, flush=True)
                mando.escribir(MODO_BOTONES)  # tras un reporte de estado hay que repetir el modo
            pulsados = botones(reporte)
            if pulsados is not None and pulsados != anteriores:
                print("Botones: " + (" ".join(pulsados) or "(ninguno)"), file=salida, flush=True)
                al_cambiar(pulsados)
                anteriores = pulsados
    except KeyboardInterrupt:
        pass
    return True


def probar(mando, duracion=None, salida=sys.stdout):
    """Solo muestra los botones."""
    return escuchar(mando, lambda _p: None, duracion, salida)


# Mapeo fijo de la prueba: Wiimote en vertical. Los valores son los nombres de
# vgamepad.XUSB_BUTTON sin el prefijo XUSB_GAMEPAD_.
XBOX = {
    "A": "A", "B": "B", "1": "X", "2": "Y",
    "Arriba": "DPAD_UP", "Abajo": "DPAD_DOWN", "Izquierda": "DPAD_LEFT", "Derecha": "DPAD_RIGHT",
    "+": "START", "-": "BACK", "Home": "GUIDE",
}


class PadXbox:
    """Lleva los botones del Wiimote al mando virtual de vgamepad (o a uno falso en las pruebas)."""

    def __init__(self, pad, constantes):
        self.pad, self.constantes = pad, constantes

    def aplicar(self, pulsados):
        for wii, xbox in XBOX.items():
            boton = self.constantes[xbox]
            if wii in pulsados:
                self.pad.press_button(button=boton)
            else:
                self.pad.release_button(button=boton)
        self.pad.update()

    def soltar_todo(self):
        self.aplicar([])


def crear_pad_xbox(parser):
    """El mando de Xbox virtual de ViGEmBus, o sale explicando qué falta instalar."""
    try:
        import vgamepad
    except ImportError:
        parser.exit(1, "Falta vgamepad. Instálalo con:  python -m pip install vgamepad\n"
                       "Si te ofrece instalar ViGEmBus, acepta.\n")
    try:
        pad = vgamepad.VX360Gamepad()
    except Exception as e:  # vgamepad lanza AssertionError u OSError según la versión
        parser.exit(1, f"No se pudo crear el mando virtual ({e}).\n"
                       "Instala ViGEmBus: https://github.com/nefarius/ViGEmBus/releases y reinicia.\n")
    constantes = {x: getattr(vgamepad.XUSB_BUTTON, "XUSB_GAMEPAD_" + x) for x in XBOX.values()}
    return PadXbox(pad, constantes)


class SpDeviceInterfaceData(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("InterfaceClassGuid", Guid),
                ("Flags", ctypes.c_uint32), ("Reserved", ctypes.c_size_t)]


class HiddAttributes(ctypes.Structure):
    _fields_ = [("Size", ctypes.c_uint32), ("VendorID", ctypes.c_uint16),
                ("ProductID", ctypes.c_uint16), ("VersionNumber", ctypes.c_uint16)]


class HidpCaps(ctypes.Structure):
    _fields_ = [("Usage", ctypes.c_uint16), ("UsagePage", ctypes.c_uint16),
                ("InputReportByteLength", ctypes.c_uint16), ("OutputReportByteLength", ctypes.c_uint16),
                ("FeatureReportByteLength", ctypes.c_uint16), ("resto", ctypes.c_uint16 * 27)]


class Overlapped(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
                ("Offset", ctypes.c_uint32), ("OffsetHigh", ctypes.c_uint32), ("hEvent", ctypes.c_void_p)]


INVALID_HANDLE = ctypes.c_void_p(-1).value
ERROR_IO_PENDING = 997
WAIT_OBJECT_0 = 0
HIDP_STATUS_SUCCESS = 0x00110000


def cargar_hid():
    """hid.dll, setupapi.dll y kernel32.dll con sus tipos. Solo existe en Windows."""
    h, p, b, d = ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int32, ctypes.c_uint32
    dlls = {n: ctypes.WinDLL(n, use_last_error=True) for n in ("hid", "setupapi", "kernel32")}
    for dll, nombre, res, args in (
        ("hid", "HidD_GetHidGuid", None, [p]),
        ("hid", "HidD_GetAttributes", ctypes.c_ubyte, [h, p]),
        ("hid", "HidD_GetPreparsedData", ctypes.c_ubyte, [h, p]),
        ("hid", "HidD_FreePreparsedData", ctypes.c_ubyte, [p]),
        ("hid", "HidP_GetCaps", ctypes.c_int32, [p, p]),
        ("hid", "HidD_SetOutputReport", ctypes.c_ubyte, [h, p, d]),
        ("setupapi", "SetupDiGetClassDevsW", h, [p, ctypes.c_wchar_p, h, d]),
        ("setupapi", "SetupDiEnumDeviceInterfaces", b, [h, p, p, d, p]),
        ("setupapi", "SetupDiGetDeviceInterfaceDetailW", b, [h, p, p, d, p, p]),
        ("setupapi", "SetupDiDestroyDeviceInfoList", b, [h]),
        ("kernel32", "CreateFileW", h, [ctypes.c_wchar_p, d, d, p, d, d, h]),
        ("kernel32", "CreateEventW", h, [p, b, b, ctypes.c_wchar_p]),
        ("kernel32", "ReadFile", b, [h, p, d, p, p]),
        ("kernel32", "WriteFile", b, [h, p, d, p, p]),
        ("kernel32", "GetOverlappedResult", b, [h, p, p, b]),
        ("kernel32", "WaitForSingleObject", d, [h, d]),
        ("kernel32", "WaitForMultipleObjects", d, [d, p, b, d]),
        ("kernel32", "CancelIo", b, [h]),
        ("kernel32", "CloseHandle", b, [h]),
    ):
        fn = getattr(dlls[dll], nombre)
        fn.restype, fn.argtypes = res, args
    return dlls["hid"], dlls["setupapi"], dlls["kernel32"]


def rutas_hid(hid, setupapi):
    """Ruta de cada dispositivo HID presente."""
    guid = Guid()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    lista = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x02 | 0x10)  # PRESENT | INTERFACE
    if lista in (None, INVALID_HANDLE):
        return
    try:
        indice = 0
        while True:
            datos = SpDeviceInterfaceData(cbSize=ctypes.sizeof(SpDeviceInterfaceData))
            if not setupapi.SetupDiEnumDeviceInterfaces(lista, None, ctypes.byref(guid), indice, ctypes.byref(datos)):
                break
            indice += 1
            largo = ctypes.c_uint32()
            setupapi.SetupDiGetDeviceInterfaceDetailW(lista, ctypes.byref(datos), None, 0, ctypes.byref(largo), None)
            detalle = ctypes.create_string_buffer(largo.value + 2)
            # cbSize es el de la estructura con un solo WCHAR: 8 en 64 bits, 6 en 32
            ctypes.c_uint32.from_buffer(detalle).value = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if setupapi.SetupDiGetDeviceInterfaceDetailW(
                    lista, ctypes.byref(datos), detalle, largo, None, None):
                yield ctypes.wstring_at(ctypes.addressof(detalle) + 4)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(lista)


class MandoHid:
    """Un Wiimote abierto por HID con E/S superpuesta, para poder salir con Ctrl+C."""

    def __init__(self, hid, kernel32, handle, largo_salida, largo_entrada):
        self.hid, self.k, self.handle = hid, kernel32, handle
        self.largo_salida = largo_salida or LARGO_REPORTE
        self.largo_entrada = largo_entrada or LARGO_REPORTE
        self.metodo = None
        self.lectura = Overlapped(hEvent=kernel32.CreateEventW(None, True, False, None))
        self.buffer = ctypes.create_string_buffer(self.largo_entrada)
        self.pendiente = False

    def _esperar(self, ov, ms):
        """True si la operación terminó; deja en ov.InternalHigh los bytes transferidos."""
        if self.k.WaitForSingleObject(ov.hEvent, ms) != WAIT_OBJECT_0:
            return False
        hechos = ctypes.c_uint32()
        return bool(self.k.GetOverlappedResult(self.handle, ctypes.byref(ov), ctypes.byref(hechos), False))

    def _write_file(self, datos):
        ov = Overlapped(hEvent=self.k.CreateEventW(None, True, False, None))
        try:
            if self.k.WriteFile(self.handle, datos, len(datos), None, ctypes.byref(ov)):
                return True
            if ultimo_error() != ERROR_IO_PENDING:
                return False
            if self._esperar(ov, 1000):
                return True
            self.k.CancelIo(self.handle)
            self.k.WaitForSingleObject(ov.hEvent, 1000)
            return False
        finally:
            self.k.CloseHandle(ov.hEvent)

    def _set_output_report(self, datos):
        return bool(self.hid.HidD_SetOutputReport(self.handle, datos, len(datos)))

    def escribir(self, reporte):
        """Devuelve el nombre del método que funcionó, o None. Recuerda el primero que sirvió."""
        datos = ctypes.create_string_buffer(bytes(reporte).ljust(self.largo_salida, b"\0"), self.largo_salida)
        metodos = {"WriteFile": self._write_file, "HidD_SetOutputReport": self._set_output_report}
        orden = [self.metodo] if self.metodo else list(metodos)
        for nombre in orden:
            if metodos[nombre](datos):
                self.metodo = nombre
                return nombre
        return None

    def leer(self, ms):
        """Un reporte de entrada (con su ID delante), o None si no llegó nada a tiempo."""
        if not self.pendiente:
            if self.k.ReadFile(self.handle, self.buffer, self.largo_entrada, None, ctypes.byref(self.lectura)):
                return self.buffer.raw[:self.lectura.InternalHigh]
            error = ultimo_error()
            if error != ERROR_IO_PENDING:
                raise OSError(error, f"el Wiimote dejó de responder (error {error})")
            self.pendiente = True
        if not self._esperar(self.lectura, ms):
            return None
        self.pendiente = False
        return self.buffer.raw[:self.lectura.InternalHigh]

    def cerrar(self):
        if self.pendiente:
            self.k.CancelIo(self.handle)
            self.k.WaitForSingleObject(self.lectura.hEvent, 1000)
        self.k.CloseHandle(self.lectura.hEvent)
        self.k.CloseHandle(self.handle)


def abrir_wiimote(hid, kernel32, ruta):
    """El dispositivo HID de esa ruta abierto como MandoHid, o None si no es un Wiimote."""
    handle = kernel32.CreateFileW(ruta, 0xC0000000, 0x3, None, 3, 0x40000000, None)  # R/W, compartido, OVERLAPPED
    if handle in (None, INVALID_HANDLE):
        return None
    attrs = HiddAttributes(Size=ctypes.sizeof(HiddAttributes))
    if not hid.HidD_GetAttributes(handle, ctypes.byref(attrs)) or \
            attrs.VendorID != NINTENDO or attrs.ProductID not in PRODUCTOS:
        kernel32.CloseHandle(handle)
        return None
    caps = HidpCaps()
    datos = ctypes.c_void_p()
    if hid.HidD_GetPreparsedData(handle, ctypes.byref(datos)):
        if hid.HidP_GetCaps(datos, ctypes.byref(caps)) != HIDP_STATUS_SUCCESS:
            caps = HidpCaps()
        hid.HidD_FreePreparsedData(datos)
    return MandoHid(hid, kernel32, handle, caps.OutputReportByteLength, caps.InputReportByteLength)


def abrir_wiimotes(hid, setupapi, kernel32):
    """Cada Wiimote que Windows tiene como HID, ya abierto, como (ruta, MandoHid)."""
    for ruta in rutas_hid(hid, setupapi):
        if mando := abrir_wiimote(hid, kernel32, ruta):
            yield ruta, mando


def probar_en_windows(parser, xbox=False):
    pad = crear_pad_xbox(parser) if xbox else None
    if pad:
        print("Mando de Xbox virtual creado.")
    hid, setupapi, kernel32 = cargar_hid()
    vistos = 0
    for ruta, mando in abrir_wiimotes(hid, setupapi, kernel32):
        vistos += 1
        print(f"Wiimote HID: {ruta}")
        try:
            if escuchar(mando, pad.aplicar if pad else lambda _p: None):
                return
            print("No acepta reportes: probablemente está dormido.", file=sys.stderr)
        except OSError as e:
            parser.exit(1, f"{e}\n")
        finally:
            if pad:
                pad.soltar_todo()
            mando.cerrar()
    if vistos:
        parser.exit(1, "Pulsa cualquier botón del Wiimote para que se conecte y reinténtalo.\n")
    parser.exit(1, "Windows no tiene ningún Wiimote conectado. Empareja primero y pulsa un botón.\n")


def main():
    parser = argparse.ArgumentParser(description="Empareja Wiimotes en Windows sin escribir ningún PIN")
    parser.add_argument("--rapido", action="store_true", help="usar 1+2 en vez del botón rojo SYNC")
    parser.add_argument("--olvidar", action="store_true", help="quitar de Windows los Wiimotes guardados")
    parser.add_argument("--pin-ex", action="store_true", help="probar la forma Ex del PIN (en pruebas)")
    parser.add_argument("--estado", action="store_true", help="mostrar los Wiimotes que conoce Windows y salir")
    parser.add_argument("--diagnostico", action="store_true", help="mostrar lo que ve Windows, sin emparejar")
    parser.add_argument("--probar", action="store_true",
                        help="encender el LED 1 y mostrar los botones del Wiimote ya emparejado")
    parser.add_argument("--xbox", action="store_true",
                        help="como --probar, y además manejar un mando de Xbox virtual (ViGEmBus)")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.exit(1, "Esto solo funciona en Windows.\n")
    global USAR_PIN_EX
    USAR_PIN_EX = args.pin_ex
    if args.probar or args.xbox:
        probar_en_windows(parser, xbox=args.xbox)
        return

    api = cargar_api()
    if not next(radios(api), None):
        parser.exit(1, "No hay ningún adaptador Bluetooth encendido.\n")
    if args.olvidar:
        print(f"Wiimotes olvidados: {quitar(api, lambda d: d.fRemembered)}")
        return
    if args.estado:
        print("\n".join(estado(api)) or "Windows no conoce ningún Wiimote")
        return
    if args.diagnostico:
        print("Pulsa el botón rojo SYNC ahora...")
        diagnostico(api)
        return

    for _, info in radios(api):
        altos = sum(b > 0x7F for b in info.address.rgBytes)
        print(f"Adaptador {mac(info.address)} ({altos} bytes > 0x7F en el PIN)")
    print("Pulsa 1+2 en el Wiimote..." if args.rapido
          else "Pulsa el botón rojo SYNC, bajo la tapa de las pilas...")
    sin_pin = set()
    emparejados = emparejar(api, con_pin=not args.rapido, sin_pin=sin_pin)
    if not emparejados:
        if ya := conectados(api):
            parser.exit(1, f"Windows ya lo da por conectado: {', '.join(ya)}. Prueba --olvidar y reinténtalo.\n")
        parser.exit(1, "No apareció ningún Wiimote. Mantén sus LEDs parpadeando y reinténtalo.\n")

    time.sleep(2)  # Windows tarda un poco en instalar el dispositivo HID
    activos = conectados(api)
    for direccion in sorted(emparejados):
        print(f"{direccion}: {'conectado' if direccion in activos else 'emparejado, aún sin conectar'}"
              f"{' (sin PIN: la próxima vez habrá que repetir SYNC)' if direccion in sin_pin else ''}")
    if not args.rapido and emparejados - sin_pin:
        print("Con PIN, la próxima vez basta con pulsar cualquier botón.")
    print("Wiimotes que conoce Windows:")
    print("\n".join(estado(api)) or "  ninguno")


if __name__ == "__main__":
    main()
