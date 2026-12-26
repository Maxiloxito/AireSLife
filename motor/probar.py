"""Prueba el motor con un aire simulado y noches que pasan en un instante. No toca el aire real.

probar.py                corre todas las pruebas
probar.py demo           deja andando un motor con el aire simulado, para mirar o probar la app
probar.py celular        se vincula con ese motor, como lo haría un celular
probar.py aire           deja solo el aire simulado, en la red de este PC: así se puede apagar el motor y seguir usándolo
probar.py demo CARPETA   un motor que usa ese aire de la red. Guarda todo en la carpeta, para volver a partir igual
"""
import hmac
import http.client
import json
import os
import re
import socket
import socketserver
import sqlite3
import ssl
import sys
import tempfile
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import suppress
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tinytuya.core import crypto_helper, message_helper

import celulares
import conexion
import motor
import smartlife
from horario import consejo, local
from mando import PUERTO, describir
from motor import CADA, Motor, Pedido, Servidor
from textos import IDIOMA, TEXTOS, decir

APAGAR = {"encendido": False}
CLAVE = "0123456789abcdef"
EN_RED = 6669  # donde escucha el aire simulado: la 6668 es la de los equipos de Tuya de verdad
celulares.ESCUCHA = ("127.0.0.1", 0)  # en las pruebas no sale a la red, ni Windows pregunta por el firewall


class Reloj:
    def __init__(self, hora):
        self.t = datetime.fromisoformat(hora).timestamp()

    def time(self):
        return self.t

    monotonic = time

    def sleep(self, segundos):
        self.t += segundos


class Falso:
    """Se hace pasar por la conexión de tinytuya, con las mañas que mostró el aire real. Parte encendido, en frío."""
    address = "192.168.0.2"

    def __init__(self, reloj):
        self.reloj, self.responde, self.obedece = reloj, True, True
        self.dps = {"1": True, "2": 30, "5": 21, "7": "cool", "9": "low", "12": False, "15": 0}
        self.grados = {"cool": 21, "heat": 23, "dry": 24}  # recuerda una temperatura para cada modo
        self.ordenes, self.perdidas, self.cola, self.raw_recv = 0, 0, [], []
        self.socket, self.otro = socket.socketpair()

    @property
    def encendido(self):
        return self.dps["1"]

    @encendido.setter
    def encendido(self, valor):
        self.dps["1"] = valor

    def llega(self, tipo, dps):
        self.cola.append((tipo, dps))
        self.otro.send(b"x")  # así el motor ve que hay algo sin leer

    def receive(self):
        if self.cola:
            self.socket.recv(1)
            tipo, dps = self.cola.pop(0)
            self.raw_recv = [SimpleNamespace(cmd=tipo)]
            return {"dps": dps}

    def status(self):
        if not self.responde:
            self.reloj.sleep(4)
            return {"Err": "905"}
        self.llega(8, {"1": self.encendido})  # un aviso suelto se adelanta a la respuesta
        self.llega(16, dict(self.dps))
        return self.receive()

    def set_multiple_values(self, cambios):
        self.ordenes += 1
        if self.ordenes <= self.perdidas:
            return
        for dp, valor in cambios.items() if self.responde and self.obedece else ():
            modo = self.dps["7"]
            if (dp, modo) in (("5", "fan"), ("12", "fan"), ("9", "dry")) and valor not in (False, "low"):
                continue  # en esos modos el aire no hace caso
            self.dps[dp] = valor
            if dp == "7":
                self.dps["5"] = self.grados.get(valor, self.dps["5"])
            elif dp == "5":
                self.grados[modo] = valor
            elif dp == "12" and valor:
                self.dps["9"] = "low"
            elif dp == "9" and valor == "high":
                self.dps["12"] = False

    def close(self):
        while self.cola:
            self.receive()


class EnRed(socketserver.BaseRequestHandler):
    """Una conexión por la red con el aire simulado, con el protocolo 3.5 de Tuya. Como el de verdad, acepta tres a la vez."""
    cupos = threading.BoundedSemaphore(3)

    def handle(self):
        if self.cupos.acquire(blocking=False):
            with suppress(OSError):
                self.conversar(self.server.falso, self.request.makefile("rb"))
            self.cupos.release()

    def conversar(self, falso, llega):
        clave = self.llave = CLAVE.encode()
        while len(cabeza := llega.read(18)) == 18:
            m = message_helper.unpack_message(cabeza + llega.read(message_helper.parse_header(cabeza).total_length - 18), self.llave, no_retcode=True)
            if not m.crc_good:
                return  # quien habla no tiene su clave
            if not falso.responde:
                continue
            if m.cmd == 3:  # acuerdan una llave para esta conversación
                suyo, mio = m.payload, os.urandom(16)
                self.mandar(4, mio + hmac.digest(clave, suyo, "sha256"))
            elif m.cmd == 5:
                assert m.payload == hmac.digest(clave, mio, "sha256")
                mezcla = bytes(a ^ b for a, b in zip(suyo, mio))
                self.llave = crypto_helper.AESCipher(clave).encrypt(mezcla, use_base64=False, pad=False, iv=suyo[:12])[12:28]
            elif m.cmd == 13:
                assert m.payload[:15] == b"3.5" + bytes(12)
                falso.set_multiple_values(json.loads(m.payload[15:])["data"]["dps"])
                self.mandar(13, b"")
            elif m.cmd == 16:
                self.mandar(8, b"3.5" + os.urandom(12) + json.dumps({"protocol": 4, "data": {"dps": {"1": falso.encendido}}}).encode())
                self.mandar(16, json.dumps({"dps": falso.dps}).encode())

    def mandar(self, tipo, texto):
        self.request.sendall(message_helper.pack_message(message_helper.TuyaMessage(1, tipo, 0, texto, None, True, 0x6699, None), self.llave))


class Red(socketserver.ThreadingTCPServer):
    allow_reuse_address, daemon_threads = False, True

    def __init__(self, falso, puerto=0):
        super().__init__(("127.0.0.1", puerto), EnRed)
        self.falso, conexion.PUERTO = falso, self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()


def aire_falso(reloj):
    aire = conexion.Aire({"id": "aire1", "ip": "192.168.0.2", "clave": CLAVE, "version": 3.5})
    aire.d, aire.buscar = Falso(reloj), lambda: None
    return aire


class Cuenta:
    """Se hace pasar por Tuya, con la cuenta de SmartLife de alguien. `aire` es el que hay en la red de la casa."""
    token_info = SimpleNamespace(access_token="acceso")
    codigo, confirmado, aires, en_red, falla, abiertas = "Cl4567", False, 1, True, False, 0

    def __init__(self, aire):
        smartlife.LoginControl, smartlife.CustomerApi = lambda: self, lambda *_: self
        motor.PRIVADO = Path(tempfile.mkdtemp()) / "aire.json"
        motor.encontrar = lambda datos: aire if self.en_red and datos["clave"] == CLAVE else None

    def qr_code(self, permiso, esquema, codigo):
        assert "&" not in codigo, "lo que escribe la persona no debe cambiar la dirección que se consulta"
        bien = codigo == self.codigo
        return {"success": True, "result": {"qrcode": "token-de-prueba"}} if bien else {"success": False, "code": "USERCODE_INCORRECT"}

    def login_result(self, token, permiso, codigo):
        assert (token, codigo) == ("token-de-prueba", self.codigo)
        self.abiertas += self.confirmado
        return self.confirmado, {"endpoint": "https://tuya", "terminal_id": "este-pc", "access_token": "acceso"}

    def get(self, ruta, datos=None):
        if self.falla:
            raise ConnectionError("https://tuya/acceso")
        if ruta.endswith("homes"):
            return {"success": True, "result": [{"ownerId": 1, "name": "Casa"}, {"ownerId": 2, "name": "Playa"}]}
        equipos = [{"id": f"aire{n}", "name": nombre, "category": "ydkt", "local_key": CLAVE} for n, nombre in ((1, "Aire portátil"), (2, "Aire del living"))]
        enchufe = {"id": "enchufe", "name": "Enchufe", "category": "cz", "local_key": "f" * 16}
        return {"result": equipos[:self.aires] if datos["homeId"] == "1" else [enchufe]}

    def post(self, ruta, _, datos):
        assert datos == {"accessToken": "acceso", "terminalId": "este-pc"}
        self.abiertas -= 1

    def refresh_access_token_if_need(self):
        pass


def rechaza(texto, pedir, *datos):
    """Comprueba que se niegue, y que el motivo diga ese texto."""
    try:
        pedir(*datos)
    except ValueError as e:
        assert texto in str(e), e
    else:
        raise AssertionError(f"no lo rechazó: {datos}")


class Noche:
    """Un motor con «apagar a las 01:00» desde las 22:00 del jueves 24-12-2026, y el aire encendido."""

    def __init__(self, dias="0123456", cambios=APAGAR):
        self.reloj = conexion.time = Reloj("2026-12-24 22:00")
        self.aire = aire_falso(self.reloj)
        self.d = self.aire.d
        self.base = Path(tempfile.mkdtemp()) / "motor.db"
        self.reiniciar()
        self.id = self.motor.programar(cambios, "1:00", dias)["id"]

    def reiniciar(self):
        self.motor = Motor(self.aire, self.base, self.reloj.time)

    def hasta(self, hora):
        """Deja correr el motor hasta esa hora."""
        fin = datetime.fromisoformat(f"2026-12-{hora}").timestamp()
        while self.reloj.t < fin:
            self.motor.ciclo()
            self.reloj.sleep(CADA if local(self.reloj.t).hour < 4 else 60)  # de día no pasa nada: va de a minuto

    def saltar(self, hora):
        """El motor está apagado hasta esa hora, y vuelve a partir."""
        self.reloj.t = datetime.fromisoformat(f"2026-12-{hora}").timestamp()
        self.reiniciar()

    def filas(self, tipo="horario"):
        return [h for h in reversed(self.motor.ultimos()) if h["tipo"] == tipo]

    def avisos(self):
        return [h["texto"] for h in self.filas("aviso")]


def prueba_normal():
    n = Noche()
    n.hasta("25 00:59:50")
    assert n.d.encendido and n.d.ordenes == 0, "no debe tocarlo antes de la hora"
    assert n.motor.estado["modo"] == "cool", "un aviso suelto no es el estado completo"
    n.hasta("25 01:01")
    fila, = n.filas()
    assert not n.d.encendido and fila["intentos"] == 1 and not n.avisos()
    assert fila["texto"].startswith("Apagar: cumplido a las 01:00:0"), fila["texto"]
    n.hasta("26 01:01")
    assert len(n.filas()) == 2 and "ya estaba así" in n.filas()[1]["texto"] and n.d.ordenes == 1


def prueba_corte_corto():
    n = Noche()
    n.hasta("25 00:55")
    n.d.responde = False
    n.hasta("25 01:03")
    assert n.d.encendido and len(n.avisos()) == 1 and "no responde y toca apagar a las 01:00" in n.avisos()[0]
    n.d.responde = True
    n.hasta("25 01:04")
    assert not n.d.encendido and n.filas()[0]["intentos"] > 1 and len(n.avisos()) == 1


def prueba_corte_largo():
    n = Noche()
    n.hasta("25 00:30")
    n.d.responde = False
    n.hasta("25 01:20")
    assert len(n.avisos()) == 2 and "No he podido apagar" in n.avisos()[1] and "hasta las 03:00" in n.avisos()[1]
    n.d.responde = True
    n.hasta("25 01:21")
    assert not n.d.encendido and len(n.avisos()) == 3 and n.avisos()[2].startswith("Resuelto: a las 01:20:")


def prueba_no_obedece():
    n = Noche()
    n.d.obedece = False
    n.hasta("25 04:00")
    fila, = n.filas()
    assert n.d.encendido and fila["texto"].startswith("Apagar: NO se cumplió: el aire no obedeció en "), fila["texto"]
    assert len(n.avisos()) == 2 and all("El aire está encendido." in a for a in n.avisos()), n.avisos()


def prueba_orden_perdida():
    n = Noche()
    n.d.perdidas = 2  # le pasó al aire real: la orden no llega, pero sigue contestando
    n.hasta("25 01:01")
    fila, = n.filas()
    assert not n.d.encendido and n.d.ordenes == 3 and fila["intentos"] == 1, "debe repetirla sin esperar al otro intento"


def prueba_motor_apagado():
    n = Noche()
    n.saltar("25 01:25")
    n.hasta("25 01:26")
    assert not n.d.encendido and "a las 01:25:0" in n.filas()[0]["texto"]
    n = Noche()
    n.saltar("25 07:00")
    n.hasta("25 07:01")
    assert n.d.encendido and n.d.ordenes == 0, "con 6 horas de atraso ya no debe tocarlo"
    assert "el motor no estaba funcionando" in n.filas()[0]["texto"] and "El aire está encendido." in n.avisos()[0]
    n = Noche(cambios={"encendido": True})
    n.d.encendido = False
    n.saltar("25 01:25")
    n.hasta("25 01:26")
    assert not n.d.encendido, "encender con atraso no debe hacerse"


def prueba_reinicio_en_medio():
    n = Noche()
    n.hasta("25 00:59")
    n.d.responde = False
    n.hasta("25 01:02")
    n.reiniciar()
    n.d.responde = True
    n.hasta("25 01:03")
    assert not n.d.encendido and len(n.filas()) == 1 and "cumplido" in n.filas()[0]["texto"]
    n.d.encendido = True  # la persona lo vuelve a encender con el control remoto
    n.hasta("25 01:10")
    n.reiniciar()
    n.hasta("25 01:20")
    assert n.d.encendido and len(n.filas()) == 1, "una vez cumplido, no debe pelear con la persona"
    assert "está encendido. El motor no lo pidió" in n.filas("cambio")[0]["texto"]


def prueba_una_sola_vez():
    n = Noche(dias="")
    n.hasta("25 00:59:58")  # queda justo en la 01:00, antes de que el motor la tome
    assert "intentándolo ahora" in describir(n.motor.resumen()["automatizaciones"][0])
    n.hasta("25 01:01")
    assert not n.d.encendido and not n.motor.automatizaciones(), "al cumplirse debe salir de la lista"
    n.d.encendido = True
    n.hasta("26 02:00")
    assert n.d.encendido and len(n.filas()) == 1


def prueba_dias_elegidos():
    n = Noche(dias="5")  # sábado
    n.hasta("25 02:00")
    assert n.d.encendido and not n.filas()
    n.hasta("26 02:00")
    assert not n.d.encendido and len(n.filas()) == 1


def prueba_cancelar_en_curso():
    n = Noche()
    n.d.obedece = False
    n.hasta("25 01:02")
    assert n.motor.resumen()["automatizaciones"][0]["en_curso"]
    n.motor.borrar(n.id)
    n.d.obedece = True
    n.hasta("25 01:10")
    assert n.d.encendido and n.filas()[0]["texto"] == "Apagar: cancelado, borraste el horario."


def prueba_estado_viejo():
    n = Noche()
    n.hasta("25 00:59:58")
    for _ in range(3):
        n.d.llega(16, n.d.dps | {"1": False})  # respuestas atrasadas: dicen «apagado», pero está encendido
    n.hasta("25 01:00:30")
    assert not n.d.encendido and n.d.ordenes == 1 and "cumplido" in n.filas()[0]["texto"]


def prueba_error_interno():
    n = Noche()
    n.hasta("25 00:59")
    bueno, n.d.status = n.d.status, lambda: 1 / 0
    n.hasta("25 01:01")
    n.d.status = bueno
    n.hasta("25 01:02")
    assert not n.d.encendido and "ZeroDivisionError" in n.avisos()[0], "un error no debe detener al motor"


def prueba_ajustes():
    n = Noche(cambios={"encendido": True, "modo": "heat", "deseada": 20, "ventilador": "high"})
    n.d.encendido = False
    n.hasta("25 01:01")
    assert (n.d.dps["1"], n.d.dps["7"], n.d.dps["5"], n.d.dps["9"]) == (True, "heat", 20, "high") and n.d.ordenes == 1
    assert n.filas()[0]["texto"].startswith("Encender en calor a 20 °C con ventilador alto: cumplido a las 01:00:0")
    r = n.motor.orden({"deseada": 24})
    assert r == {"cumplida": True, "texto": "El aire quedó a 24 °C, por orden tuya."} and n.d.dps["5"] == 24
    assert n.motor.orden({"modo": "fan"})["cumplida"]
    r = n.motor.orden({"deseada": 25})  # la acepta el motor, pero en ventilación el aire no hace caso
    assert not r["cumplida"] and "NO confirmó tu orden: poner a 25 °C" in r["texto"]
    assert n.motor.resumen()["responde"] and n.motor.estado["deseada"] == 24, "no obedecer no es lo mismo que no responder"
    n.motor.ciclo()
    assert not n.filas("cambio"), "lo que cambió por una orden no es un cambio ajeno"


def prueba_imposibles():
    n = Noche()
    for malo in ({}, [1], {"deseada": 15}, {"deseada": 32}, {"deseada": True}, {"encendido": 1}, {"modo": "auto"}, {"ventilador": "middle"},
                 {"oscilacion": True}, {"encendido": False, "deseada": 20}, {"modo": "fan", "deseada": 20}, {"modo": "fan", "dormir": True},
                 {"dormir": True, "ventilador": "high"}, {"modo": "dry", "ventilador": "high"}):
        rechaza("", n.motor.orden, malo)
        rechaza("", n.motor.programar, malo, "02:00", "")
    assert n.d.ordenes == 0 and len(n.motor.automatizaciones()) == 1


def prueba_pausar_y_cambiar():
    n = Noche()
    n.motor.activar(n.id, False)
    n.hasta("25 01:30")
    assert n.d.encendido and not n.filas() and "en pausa" in describir(n.motor.resumen()["automatizaciones"][0])
    n.motor.activar(n.id, True)
    n.reiniciar()  # al partir, el motor busca lo que quedó sin hacer
    n.hasta("25 03:30")
    assert n.d.encendido and not n.filas(), "al activarla no debe cumplir lo que pasó durante la pausa"
    n.motor.programar({"deseada": 25}, "03:40", "0123456", n.id)
    n.hasta("25 03:41")
    assert n.d.encendido and n.d.dps["5"] == 25 and len(n.motor.automatizaciones()) == 1
    n.motor.programar(APAGAR, "03:45", "", n.id)
    n.d.obedece = False
    n.hasta("25 03:46")
    n.motor.programar(APAGAR, "03:50", "", n.id)  # la cambia mientras se está intentando
    n.d.obedece = True
    n.hasta("25 03:49")
    assert n.d.encendido and n.filas()[-1]["texto"] == "Apagar: cancelado, cambiaste el horario."
    n.hasta("25 03:51")
    assert not n.d.encendido and not n.motor.automatizaciones()


def prueba_cambiar_mientras_se_cumple():
    n = Noche(dias="")
    n.hasta("25 00:59:58")
    ordenar = n.aire.ordenar

    def ordenar_y_cambiar(cambios):
        n.motor.programar(APAGAR, "02:00", "", n.id)  # justo cuando la orden va en camino
        return ordenar(cambios)

    n.aire.ordenar = ordenar_y_cambiar
    n.motor.ciclo()
    n.aire.ordenar = ordenar
    assert [a["hora"] for a in n.motor.automatizaciones()] == ["02:00"], "no debe borrar el horario recién cambiado"
    assert "cambiaste el horario" in n.filas()[0]["texto"]


def prueba_falla():
    n = Noche()
    n.d.dps["15"] = 2
    n.hasta("24 22:30")
    assert len(n.avisos()) == 1 and "marca una falla" in n.avisos()[0], "un solo aviso por la misma falla"


def prueba_cerrar_un_aviso():
    n = Noche()
    n.motor.anotar("aviso", "aviso_falla")
    a_la_vista, = n.motor.resumen()["avisos"]
    n.motor.anotar("aviso", "aviso_falla")  # llega justo cuando la persona cierra el otro
    n.motor.cerrar_aviso(a_la_vista["id"])
    n.reiniciar()
    nuevo, = n.motor.resumen()["avisos"]
    assert nuevo["id"] > a_la_vista["id"], "el cerrado no vuelve al partir de nuevo, y el que no alcanzó a ver sigue ahí"
    assert len(n.avisos()) == 2, "en el historial quedan los dos"


def prueba_historial_viejo():
    n = Noche()
    n.hasta("25 01:01")
    n.motor.db.execute("UPDATE historial SET momento = momento - ? WHERE tipo = 'horario'", (motor.GUARDAR - 60,))
    n.motor.anotar("motor", "motor_empezo")
    n.motor.ciclo()
    assert len(n.filas()) == 1, "todavía no cumple el mes"
    n.hasta("25 01:03")
    assert not n.filas() and n.filas("motor"), "pasado un mes se borra, y lo demás queda"
    n.reiniciar()
    n.motor.ciclo()
    assert not n.avisos(), "y no vuelve a anotarlo como si faltara"


def prueba_pedidos():
    n = Noche()
    n.motor.ciclo()
    servidor = Servidor(("127.0.0.1", 0), Pedido)
    servidor.motor, servidor.permiso = n.motor, "la-interna"
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    puerto = servidor.server_port

    def pedir(metodo, ruta, cuerpo=(), **cabeceras):
        c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=5)
        c.request(metodo, ruta, json.dumps(cuerpo or {}), {"Content-Type": "application/json", "Authorization": "Bearer la-interna"} | cabeceras)
        r = c.getresponse()
        return r.status, json.loads(r.read())

    assert pedir("GET", "/estado")[1]["aire"]["encendido"] is True
    for ajena in "", "Bearer ", "Bearer otra", "la-interna", "Bearer ñ":  # otro programa, otra cuenta de Windows o una página web
        assert all(pedir(*que, Authorization=ajena)[0] in (400, 403) for que in motor.RUTAS), f"no debe obedecer con «{ajena}»"
    assert pedir("POST", "/orden", {"cambios": APAGAR})[1]["cumplida"] and not n.d.encendido
    assert pedir("POST", "/programar", {"cambios": APAGAR, "hora": "23:00", "dias": ""})[0] == 200
    assert [a["hora"] for a in pedir("GET", "/estado")[1]["automatizaciones"]] == ["23:00", "01:00"], "primero lo más próximo"
    for malo in ({"cambios": "explotar", "hora": "01:00", "dias": ""}, {"cambios": APAGAR, "hora": "25:00", "dias": ""},
                 {"cambios": APAGAR, "hora": "01:00", "dias": "9"}, {"cambios": APAGAR}, [1]):
        assert pedir("POST", "/programar", malo)[0] == 400, malo
    assert pedir("POST", "/activar", {"id": n.id, "activa": False})[0] == 200
    assert pedir("GET", "/estado")[1]["automatizaciones"][1]["activa"] == 0, "las pausadas, al final"
    assert pedir("POST", "/activar", {"id": 99, "activa": True})[0] == 400
    assert pedir("POST", "/borrar", {"id": 99})[0] == 400 and pedir("GET", "/otra")[0] == 404 and pedir("GET", "/aire")[0] == 404
    assert pedir("POST", "/borrar", {"id": 99}, **{"Accept-Language": "en"})[1]["error"] == "There is no schedule 99."
    assert pedir("POST", "/orden", {"cambios": {"encendido": True}}, **{"Content-Type": "text/plain"})[0] == 403 and not n.d.encendido
    try:
        Servidor(("127.0.0.1", puerto), Pedido)
        raise AssertionError("dos motores a la vez")
    except OSError:
        pass
    assert pedir("POST", "/detener")[0] == 200 and n.motor.fin.is_set()


def prueba_conectar():
    aire = aire_falso(Reloj("2026-12-24 22:00"))
    cuenta, m = Cuenta(aire), Motor(None, ":memory:")
    m.ciclo()
    assert not m.resumen()["conectado"] and not m.resumen()["avisos"], "sin aire no hay nada que avisar"
    rechaza("Falta conectar", m.orden, APAGAR)
    rechaza("no reconoce ese código", m.mostrar_qr, "cl4567&schema=otro")
    qr = m.mostrar_qr("Cl4567")["qr"]
    assert all(len(fila) == len(qr) and set(fila) == {"0", "1"} for fila in qr) and qr[0].startswith("11111110"), "es cuadrado"
    assert m.esperar() == {"aires": None}, "todavía no confirma en el celular"
    cuenta.confirmado, cuenta.falla = True, True
    rechaza("(ConnectionError). Revisa internet", m.esperar)
    cuenta.falla, cuenta.aires = False, 0
    assert [a["nombre"] for a in m.esperar()["aires"]] == ["Enchufe"], "si no reconoce ningún aire, que elija la persona"
    cuenta.aires = 1
    assert m.esperar() == {"aires": [{"id": "aire1", "nombre": "Aire portátil"}]}, "solo el aire, y sin su clave"
    assert cuenta.abiertas == 0, "siempre cierra la sesión, también si algo falla"

    rechaza("16 caracteres", m.conectar, "aire1", "corta")
    cuenta.en_red = False
    rechaza("enchufado", m.conectar, "aire1")
    cuenta.en_red, aire.d.dps["9"] = True, 3
    rechaza("no conoce", m.conectar, "aire1")
    assert not m.aire and not motor.PRIVADO.exists() and not aire.d.ordenes, "nada a medias, ni una orden a un aire desconocido"
    aire.d.dps["9"] = "low"
    m.conectar("aire1")
    assert m.resumen()["conectado"] and m.resumen()["responde"] and m.orden(APAGAR)["cumplida"]
    assert json.loads(motor.PRIVADO.read_text())["clave"] == CLAVE
    rechaza("Revisa también el ID y la clave", m.conectar, "aire1", "f" * 16)
    assert m.resumen()["responde"], "si el nuevo no resulta, sigue con el que tenía"
    m.conectar("aire1", CLAVE)  # a mano, sin pasar por SmartLife


class Celular:
    """Hace la parte del celular, como la app de Android."""

    def __init__(self, direccion):
        self.direccion, self.llave, self.copia, self.conexiones = direccion, None, "", []

    def pedir(self, metodo, ruta, **cuerpo):
        c = http.client.HTTPSConnection(*self.direccion, timeout=5, context=ssl._create_unverified_context())
        self.conexiones.append(c)  # como la app, usa otra en cada pedido y no la cierra
        c.request(metodo, ruta, json.dumps(cuerpo), {"Content-Type": "application/json", "Authorization": f"Bearer {self.llave}", "Copia": self.copia})
        self.huella = celulares.hashlib.sha256(c.sock.getpeercert(binary_form=True)).digest()
        r = c.getresponse()
        return r.status, json.loads(r.read())

    def presentarse(self, azar=bytes(16)):
        """Pide vincularse y devuelve el número que mostraría en su pantalla."""
        self.id, sello = self.pedir("POST", "/vincular", nombre="Un celular")[1].values()
        suyo = bytes.fromhex(self.pedir("POST", "/comparar", id=self.id, azar=azar.hex())[1]["azar"])
        assert celulares.sellar(suyo) == sello, "el PC no puede cambiar su parte después de ver la del celular"
        return celulares.numero(self.huella, suyo, azar)


def prueba_celular():
    n = Noche()
    n.motor.ciclo()
    m = n.motor.celulares
    assert not m.puerta, "sin celulares, el motor no escucha en la red"
    m.ver()  # la persona abre esa página en el PC
    puerta, c = m.puerta, Celular(m.puerta.server_address)
    assert c.pedir("GET", "/estado")[0] == 403 and c.pedir("POST", "/orden", cambios=APAGAR)[0] == 403 and n.d.encendido

    numero = c.presentarse()
    assert m.ver()["pide"] == {"nombre": "Un celular", "numero": numero}, "los dos lados muestran el mismo número"
    assert "ya se mostró" in c.pedir("POST", "/comparar", id=c.id, azar="ff" * 16)[1]["error"], "no puede probar hasta que calce"
    assert "otro celular" in c.pedir("POST", "/vincular", nombre="Otro")[1]["error"]
    assert c.pedir("POST", "/esperar", id=c.id) == (200, {"llave": None}), "sin la persona, no hay llave"
    rechaza("ya no está esperando", m.aceptar, "000 000")
    m.rechazar()
    assert c.pedir("POST", "/esperar", id=c.id)[0] == 400
    m.aceptar(c.presentarse())
    c.llave = c.pedir("POST", "/esperar", id=c.id)[1]["llave"]
    assert not m.ver()["pide"] and m.ver()["celulares"][0]["nombre"] == "Un celular"
    assert c.llave not in "".join(n.motor.db.iterdump()), "la base no guarda la llave, solo su sello"

    n.reloj.t += celulares.ESPERA + 1  # la persona cierra la página: el vinculado sigue, y no entra nadie más
    m.revisar()
    assert c.pedir("GET", "/estado")[1]["aire"]["encendido"] and c.pedir("POST", "/orden", cambios=APAGAR)[1]["cumplida"]
    assert not n.d.encendido and c.pedir("GET", "/historial")[1][0]["texto"].startswith("El aire quedó apagado")
    n.motor.anotar("aviso", "aviso_falla")
    aviso, = c.pedir("GET", "/estado")[1]["avisos"]
    assert c.pedir("POST", "/visto", id=aviso["id"])[0] == 200 and not n.motor.resumen()["avisos"], "cerrado en el celular, tampoco sale en el PC"
    assert c.pedir("GET", "/aire")[1] == n.aire.datos, "con esto sigue usándolo si el PC se apaga"
    c.copia = c.pedir("GET", "/estado")[1]["copia"]
    assert c.pedir("GET", "/estado")[1]["atrasados"] == [], "el PC sabe que el celular ya guardó los horarios"
    assert c.pedir("POST", "/sincronizar", horarios=[{"id": n.id, "desde": n.reloj.t, "borrada": True}], historial=[])[0] == 200
    assert not n.motor.automatizaciones() and c.pedir("POST", "/sincronizar", horarios=[{}], historial=[])[0] == 400
    assert "Usar desde el celular" in c.pedir("POST", "/vincular", nombre="Otro")[1]["error"]
    c.llave, bien = "otra", c.llave
    assert c.pedir("GET", "/aire")[0] == 403 and c.pedir("POST", "/sincronizar", horarios=[], historial=[])[0] == 403, "la clave del aire, a nadie más"
    c.llave = bien
    for ajena in "/detener", "/qr", "/aires", "/conectar", "/celulares", "/aceptar", "/rechazar", "/quitar":
        assert c.pedir("POST", ajena)[0] == 404, f"{ajena} es solo para el PC"
    huella = c.huella
    puerta.shutdown()
    puerta.server_close()
    n.reiniciar()
    n.motor.ciclo()
    c.direccion = n.motor.celulares.puerta.server_address
    assert c.pedir("GET", "/estado")[0] == 200, "sigue vinculado después de reiniciar el PC"
    assert c.huella == huella, "y el celular reconoce al mismo motor"

    m = n.motor.celulares
    mudas = [socket.create_connection(m.puerta.server_address, 5, ("127.0.0.2", 0)) for _ in range(50)]  # otro equipo se conecta y no dice nada
    inicio = time.monotonic()
    assert c.pedir("GET", "/estado")[0] == 200 and time.monotonic() - inicio < 2, "no hace esperar a los demás"
    assert all(c.pedir("GET", "/estado")[0] == 200 for _ in range(30)), "y las que deja el celular no lo dejan afuera"
    for muda in mudas:
        muda.close()
    assert not m.puerta.verify_request(None, ("8.8.8.8", 1)), "nadie de fuera de la casa"
    for enorme in b"Content-Length: -1\r\n\r\n", b"Content-Length: 100001\r\n\r\n", b"X: " + b"x" * 20_000:  # quiere llenar la memoria, y no está vinculado
        s = ssl._create_unverified_context().wrap_socket(socket.create_connection(m.puerta.server_address, 5))
        s.sendall(b"POST /orden HTTP/1.1\r\n" + enorme)
        assert int(s.recv(12)[-3:]) in (400, 431), "lo rechaza sin esperar a que mande todo"
        with suppress(ConnectionError):
            while s.recv(9999):
                pass  # y le corta
        s.close()
    m.quitar(1)
    n.reloj.t += celulares.MES - 1
    m.revisar()
    assert m.puerta, "espera al que quitaron, que todavía tiene la clave del aire"
    assert c.pedir("GET", "/estado")[0] == 403, "así se entera, y la borra"
    m.revisar()
    assert m.puerta, "un poco más, por si no le llegó"
    n.reloj.t += 61
    m.revisar()
    assert not m.puerta, "cuando el último ya lo sabe, la puerta se cierra"
    m.db.execute("INSERT INTO celulares (nombre, sello, desde) VALUES ('Perdido', '', 0)")
    m.quitar(2)
    m.revisar()
    assert m.puerta
    n.reloj.t += celulares.MES
    m.revisar()
    assert not m.puerta, "si no vuelve, lo espera un mes"


def prueba_intruso():
    """Alguien en la red se pone entre el celular y el PC, y le muestra a cada uno su propio certificado."""
    n = Noche()
    m = n.motor.celulares
    m.ver()
    c = Celular(m.puerta.server_address)
    c.presentarse()
    del_pc = m.ver()["pide"]["numero"]
    c.huella = bytes(32)  # el celular ve el certificado del intruso
    assert celulares.numero(c.huella, m.pide["azar"], bytes(16)) != del_pc, "los números no son iguales, y la persona lo nota"
    # El mismo ejemplo está en las pruebas de la app de Android: los dos lados tienen que sacar igual la cuenta.
    assert celulares.numero(bytes(32), b"\1" * 16, b"\2" * 16) == "404 936"


def prueba_turnos():
    """Una hora encendido y tres apagado, dos veces en la noche."""
    n = Noche(cambios={"encendido": True, "modo": "cool", "deseada": 22})
    n.d.encendido = False
    for hora, enciende in ("02:00", False), ("05:00", True), ("06:00", False):
        n.motor.programar({"encendido": enciende}, hora, "0123456")
    assert not n.motor.resumen()["consejo"], "ese ciclo no es para preocuparse"
    como = []
    for hora in "00:59", "01:01", "01:59", "02:01", "04:59", "05:02", "05:59", "06:02":
        n.hasta(f"25 {hora}")
        como.append(n.d.encendido)
    assert como == [False, True, True, False, False, True, True, False]
    assert all("cumplido a las" in f["texto"] and f["intentos"] == 1 for f in n.filas()) and len(n.filas()) == 4 and not n.avisos()


def prueba_consejo():
    ahora = datetime.fromisoformat("2026-12-24 22:00").timestamp()

    def segun(*horas, dias="0123456", activa=True):
        """Enciende a la primera hora, apaga a la segunda, y así."""
        r = consejo([{"cambios": {"encendido": n % 2 == 0}, "hora": hora, "dias": dias, "fecha": None, "activa": activa}
                     for n, hora in enumerate(horas)] + [{"cambios": {"deseada": 24}, "hora": "01:00", "dias": dias, "fecha": None, "activa": True}], ahora)
        return r and decir(r[0], **r[1])

    assert segun() is None and segun("01:00", "01:10", "01:20", "06:00") is None, "con 10 minutos alcanza"
    assert "A las 01:09 vuelve a encenderse sin descansar" in segun("00:00", "01:00", "01:09", "06:00")
    assert "A las 01:05 se apaga sin alcanzar" in segun("01:00", "01:05")
    assert "A las 00:05 vuelve a encenderse" in segun("00:05", "23:58"), "también de un día para otro"
    assert segun("01:00", "01:05", activa=False) is None, "en pausa no cuentan"
    turnos = [f"{h:02}:{m}" for h in range(0, 12, 2) for m in ("00", "45")]
    assert "Se enciende 6 veces en un día" in segun(*turnos) and segun(*turnos[2:]) is None


def prueba_idiomas():
    def huecos(texto):
        return sorted(re.findall(r"{(\w+)}", texto.lower()))

    es, en = TEXTOS["es"], TEXTOS["en"]
    assert es.keys() == en.keys() and all(huecos(es[c]) == huecos(en[c]) for c in es), "cada texto está en los dos, con los mismos datos"
    n = Noche(cambios={"encendido": True, "modo": "heat", "deseada": 20, "ventilador": "high"})
    n.d.responde = False
    n.hasta("25 01:10")
    n.motor.db.execute("INSERT INTO historial (momento, tipo, texto) VALUES (0, 'orden', 'Escrito por una versión anterior.')")
    IDIOMA.set("en")
    assert n.avisos()[0] == ("The AC is not responding, and it has to turn on in heat mode at 20 °C with high fan at 01:00."
                             " Check that it is plugged in and on Wi-Fi.")
    assert "scheduled for today at 01:00. The AC is not responding. I will keep trying until 01:10." in n.avisos()[1]
    assert n.motor.resumen()["automatizaciones"][0]["cuando"] == "tomorrow at 01:00"
    assert n.motor.ultimos()[-1]["texto"] == "Escrito por una versión anterior."
    rechaza("The AC does not accept deseada = 99.", n.motor.orden, {"deseada": 99})
    IDIOMA.set("es")
    assert "programado para hoy a las 01:00. El aire no responde. Sigo intentando hasta las 01:10." in n.avisos()[1], "lo mismo, en español"


def prueba_a_la_vez():
    """La app, los celulares y el propio motor leen la misma base al mismo tiempo."""
    n, malas = Noche(), []
    n.motor.programar(APAGAR, "05:00", "0123456")

    def leer():
        for _ in range(500):
            try:
                assert [a["hora"] for a in n.motor.automatizaciones()] == ["01:00", "05:00"]
            except Exception as e:
                malas.append(repr(e))

    hilos = [threading.Thread(target=leer) for _ in range(3)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert not malas, f"{len(malas)} lecturas mezcladas: {malas[:3]}"


def prueba_base_de_antes():
    """Las que dejaron las versiones anteriores: sin las columnas nuevas, y la primera, con las frases ya escritas."""
    for datos in "", "datos TEXT,":
        base = Path(tempfile.mkdtemp()) / "motor.db"
        db = sqlite3.connect(base)
        db.executescript(f"""
            CREATE TABLE historial (id INTEGER PRIMARY KEY, momento INTEGER NOT NULL, tipo TEXT NOT NULL, texto TEXT NOT NULL, cambios TEXT,
                automatizacion INTEGER, intentos INTEGER NOT NULL DEFAULT 0, pendiente INTEGER NOT NULL DEFAULT 0, {datos} UNIQUE (automatizacion, momento));
            CREATE TABLE celulares (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, sello TEXT NOT NULL, desde INTEGER NOT NULL);
            INSERT INTO historial (momento, tipo, texto) VALUES (1, 'motor', 'El motor empezó a funcionar.');
            INSERT INTO celulares (nombre, sello, desde) VALUES ('Un celular', 'x', 1);""")
        db.close()
        m = Motor(None, base)
        m.anotar("motor", "motor_empezo")
        assert [h["texto"] for h in m.ultimos()] == ["El motor empezó a funcionar."] * 2 and m.resumen()["atrasados"] == ["Un celular"]


def prueba_sin_pc():
    """Lo que un celular vinculado cambia y cumple mientras el PC está apagado."""
    def hora(texto):
        return int(datetime.fromisoformat(f"2026-12-{texto}").timestamp())

    def cumplio(automatizacion, cuando, texto="cumplido", **datos):
        return {"automatizacion": automatizacion, "momento": hora(cuando), "cambios": APAGAR, "intentos": 1, "texto": texto, "datos": {"intentos": 1} | datos}

    n = Noche()
    n.motor.db.execute("INSERT INTO celulares (nombre, sello, desde) VALUES ('Un celular', ?, 0)", (celulares.sellar(b"llave"),))
    assert n.motor.resumen()["atrasados"] == ["Un celular"], "todavía no guarda los horarios"
    n.motor.celulares.conoce("Bearer llave", n.motor.resumen()["copia"])
    assert n.motor.resumen()["atrasados"] == []
    n.saltar("25 07:00")
    n.motor.ciclo()
    assert n.d.encendido and not n.avisos() and n.filas()[0]["texto"] == "Apagar: el PC no estaba funcionando. Le tocaba a tu celular."

    otro = {"cambios": APAGAR, "hora": "03:00", "dias": "0123456", "fecha": None, "activa": True}
    una_vez = {"cambios": {"deseada": 25}, "hora": "08:00", "dias": "", "fecha": "2026-12-25", "activa": True}
    n.motor.sincronizar([otro | {"id": -5, "desde": hora("25 02:00"), "nueva": True}, una_vez | {"id": -6, "desde": hora("25 02:00"), "nueva": True},
                         otro | {"id": 99, "desde": hora("25 02:00")}],  # el 99 se borró en el PC: no debe volver
                        [cumplio(n.id, "25 01:00", hora="01:00:05", celular=True), cumplio(-5, "25 03:00", "no_cumplido", motivo="no_lo_encontro")])
    assert {a["id"]: a["fecha"] for a in n.motor.automatizaciones()} == {n.id: None, -5: None, -6: "2026-12-25"}
    assert [f["texto"] for f in n.filas()] == ["Apagar: cumplido a las 01:00:05. Lo hizo tu celular.", "Apagar: NO se cumplió: el celular no encontró el aire."]
    assert n.motor.resumen()["atrasados"] == ["Un celular"], "la lista cambió: tiene que volver a guardarla"
    assert n.motor.programar(APAGAR, "04:00", "")["id"] == n.id + 1, "los que crea el celular no le cambian la cuenta al PC"
    n.hasta("25 08:01")
    assert n.d.dps["5"] == 25 and len(n.filas()) == 3 and -6 not in [a["id"] for a in n.motor.automatizaciones()]

    antes, despues = hora("25 06:00"), hora("25 09:00")
    n.motor.sincronizar([otro | {"id": n.id, "hora": "05:00", "desde": hora("24 21:00")}], [cumplio(n.id, "25 01:00", "no_cumplido", motivo="celular_apagado")])
    assert next(a for a in n.motor.automatizaciones() if a["id"] == n.id)["hora"] == "01:00", "vale el último cambio, y aquí fue el del PC"
    assert "cumplido a las 01:00:05" in n.filas()[0]["texto"], "si uno de los dos lo cumplió, se cumplió"
    n.motor.sincronizar([{"id": n.id, "desde": despues, "borrada": True}, otro | {"id": -5, "desde": antes, "activa": False}], [])
    assert [(a["id"], a["activa"]) for a in n.motor.automatizaciones()] == [(-5, False), (n.id + 1, True)]
    for malo in {"cambios": {"deseada": 99}}, {"fecha": "ayer", "dias": ""}, {"hora": "25:00"}:
        rechaza("", n.motor.sincronizar, [otro | {"id": -7, "desde": despues, "nueva": True} | malo], [])


def prueba_red():
    """El motor contra el aire simulado, por la red y con el protocolo de verdad."""
    conexion.time, falso = time, Falso(time)
    Red(falso)
    datos = {"id": "aire1", "ip": "127.0.0.9", "clave": CLAVE, "version": 3.5}
    with patch("socket.gethostbyname_ex", return_value=("", [], ["127.0.0.3"])):
        aire = conexion.encontrar(datos)
        assert aire.datos["ip"] == "127.0.0.1" and not conexion.encontrar(datos | {"clave": "f" * 16}), "solo si entiende su clave"
    assert aire.leer() == {"encendido": True, "ambiente": 30, "deseada": 21, "modo": "cool", "ventilador": "low", "dormir": False, "falla": 0}
    assert aire.ordenar({"modo": "heat", "deseada": 25})["deseada"] == 25 and falso.dps["7"] == "heat"
    otras = [conexion.Aire(aire.datos) for _ in range(3)]
    assert [bool(otra.leer()) for otra in otras] == [True, True, False], "tres a la vez, como el de verdad"
    otras[0].d.close()
    time.sleep(0.2)
    assert otras[2].leer() and aire.leer(), "al soltar una, entra otra"


def prueba_buscar():
    aire, nuevo = aire_falso(Reloj("2026-12-24 22:00")), aire_falso(Reloj("2026-12-24 22:00"))
    nuevo.datos |= {"ip": "10.0.0.77"}  # la casa cambió de router

    def buscar(mia, donde="nadie", hoy=date(2026, 12, 24)):
        """Busca desde un PC con esa dirección, y cuenta a cuántas les habló."""
        todas = []
        with patch("socket.gethostbyname_ex", **({"return_value": ("", [], [mia])} if mia else {"side_effect": socket.gaierror})), \
                patch.object(conexion, "contesta", lambda datos, ip: todas.append(ip) or (nuevo if ip == donde else None)), \
                patch.object(conexion, "date", **{"today.return_value": hoy}):
            conexion.Aire.buscar(aire)
        return len(todas)

    assert buscar("192.168.0.9") == buscar("192.168.0.9") == 254 and aire.d is not nuevo.d, "en su red insiste"
    assert buscar("172.16.0.9") == 254 and buscar("172.16.0.9") == 0, "en otra, como la de un café, mira una vez al día"
    assert buscar("172.16.0.9", hoy=date(2026, 12, 25)) == 254, "por si es la casa con un router nuevo, y ese día el aire estaba apagado"
    assert buscar(None) == 0, "sin red no hay dónde buscar, y no es un error"  # le pasó al motor real, cuando el PC volvía de la suspensión
    assert buscar("10.0.0.9", "10.0.0.77") and aire.d is nuevo.d, "pero si la casa cambió de router, lo encuentra"
    assert buscar("10.0.0.9") == buscar("10.0.0.9") == 254 and aire.d is nuevo.d, "y esa pasa a ser su red. Si no aparece, sigue probando en la misma"


def demo():
    """Parte sin un aire conectado. El código de usuario es Cl4567, y por la entrada se cambian las cosas simuladas:
    «confirmado true» (escanear el QR), «responde false» o «2 24» (el dato 2 del aire es la temperatura)."""
    celulares.ESCUCHA = ("127.0.0.1", PUERTO + 2)
    carpeta = sys.argv[2:]
    if carpeta:
        conexion.PUERTO = EN_RED
        cuenta = Cuenta(conexion.Aire({"id": "aire1", "ip": "127.0.0.1", "clave": CLAVE, "version": 3.5}))
        motor.PRIVADO = Path(*carpeta, "aire.json")
    else:
        aire = aire_falso(time)
        cuenta = Cuenta(aire)
        threading.Thread(target=escuchar, args=(aire.d, cuenta), daemon=True).start()
    motor.main(Path(*carpeta or [tempfile.mkdtemp()], "motor.db"), cada=1)


def aire():
    """Por la entrada se cambia lo mismo que en la demo."""
    falso = Falso(time)
    Red(falso, EN_RED)
    escuchar(falso, falso)


def escuchar(falso, cuenta):
    sys.stdin.reconfigure(encoding="utf-8-sig")  # PowerShell a veces agrega una marca invisible al principio
    for linea in sys.stdin:
        nombre, valor = linea.split()
        if nombre in falso.dps:
            falso.dps[nombre] = json.loads(valor)
        else:
            setattr(cuenta if hasattr(cuenta, nombre) else falso, nombre, json.loads(valor))


def celular():
    """Muestra el número, espera a que lo acepten en el PC y pide 19 grados."""
    c = Celular(("127.0.0.1", PUERTO + 2))
    print(c.presentarse(), flush=True)
    while not c.llave:
        c.llave = c.pedir("POST", "/esperar", id=c.id)[1]["llave"]
        time.sleep(0.2)
    print(c.pedir("POST", "/orden", cambios={"deseada": 19})[1]["texto"], flush=True)


def correr(nombre):
    globals()[nombre]()
    return nombre.removeprefix("prueba_").replace("_", " ")


if __name__ == "__main__":
    if sys.argv[1:2] in (["demo"], ["celular"], ["aire"]):
        sys.exit(globals()[sys.argv[1]]())
    with ProcessPoolExecutor(4) as procesos:
        for bien in procesos.map(correr, [nombre for nombre in globals() if nombre.startswith("prueba_")]):
            print("BIEN ", bien)
