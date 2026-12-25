"""Pide la clave del aire a la cuenta de SmartLife con un código QR, sin cuenta de desarrollador en Tuya."""
from contextlib import contextmanager, suppress
from urllib.parse import quote

import segno
from tuya_sharing import CustomerApi, LoginControl, UserRepository, logger
from tuya_sharing.customerapi import CustomerTokenInfo
from tuya_sharing.home import HomeRepository

from textos import decir

# El permiso público de Home Assistant: Tuya no ha dicho cómo pedir uno propio. Está explicado en docs/tuya.md.
PERMISO, ESQUEMA = "HA_3y9q4ak7g4ephrvke", "haauthorize"
AIRES = ("ydkt", "kt")  # cómo llama Tuya a los aires portátiles y a los demás

logger.disabled = True  # sus errores pueden traer el acceso a la cuenta


@contextmanager
def hablando():
    try:
        yield
    except Exception as e:  # solo el tipo: el mensaje trae la dirección completa, con el código de la persona
        raise ValueError(decir("tuya_falla", error=type(e).__name__)) from None


def pedir_qr(codigo):
    """El token de un QR nuevo, para el código de usuario de SmartLife."""
    if not codigo:
        raise ValueError(decir("falta_codigo"))
    with hablando():
        r = LoginControl().qr_code(PERMISO, ESQUEMA, quote(codigo))
    if r.get("code") == "USERCODE_INCORRECT":
        raise ValueError(decir("codigo_malo"))
    if not r.get("success"):
        raise ValueError(decir("sin_qr", codigo=r.get("code")))
    return r["result"]["qrcode"]


def dibujar(token):
    """El QR fila por fila: 1 es un cuadro oscuro."""
    return ["".join(map(str, fila)) for fila in segno.make(f"tuyaSmart--qrLogin?token={token}", micro=False).matrix]


def leer_cuenta(codigo, token):
    """Los aires de la cuenta, con su clave. None mientras la persona no escanee el QR y confirme."""
    with hablando():
        confirmado, sesion = LoginControl().login_result(token, PERMISO, quote(codigo))
        if not confirmado:
            return None
        api = CustomerApi(CustomerTokenInfo(sesion), PERMISO, codigo, sesion["endpoint"], None)
        try:
            equipos = [e for casa in HomeRepository(api).query_homes()
                       for e in api.get("/v1.0/m/life/ha/home/devices", {"homeId": casa.id})["result"] if e.get("local_key")]
        finally:
            with suppress(Exception):
                UserRepository(api).unload(sesion["terminal_id"])  # cierra la sesión: no queda acceso a la cuenta
        return [e for e in equipos if e["category"] in AIRES] or equipos
