"""Conexión con el aire por Wi-Fi. Queda abierta y se rehace sola si se corta."""
import select
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import date
from functools import partial

import tinytuya

DATOS = {"encendido": "1", "ambiente": "2", "deseada": "5", "modo": "7", "ventilador": "9", "dormir": "12", "falla": "15"}
RESPUESTA = 16  # número con que el aire marca la respuesta a una consulta; sus avisos sueltos traen otro
ESPERA = 6  # segundos que tiene el aire para mostrar que cumplió una orden
REPETIR = 2  # cada cuántos segundos se repite la orden mientras no lo muestre: alguna se pierde en el camino
PUERTO = 6668  # donde escuchan los equipos de Tuya


def cumple(estado, cambios):
    return bool(estado) and all(estado[nombre] == valor for nombre, valor in cambios.items())


def redes():
    """Cómo empiezan las direcciones de este PC, como «192.168.1». Ninguna si está sin red: por ejemplo, volviendo de la suspensión."""
    try:
        return {ip.rpartition(".")[0] for ip in socket.gethostbyname_ex(socket.gethostname())[2]}
    except OSError:
        return set()


def encontrar(datos):
    """El aire, ya conectado, o None si no está en la red. Es el equipo de Tuya que entiende su clave."""
    direcciones = [f"{red}.{n}" for red in redes() for n in range(1, 255)]  # shortcut: redes de 254 direcciones, la normal en una casa
    with ThreadPoolExecutor(254) as grupo:
        return next(filter(None, grupo.map(partial(contesta, datos), direcciones)), None)


def contesta(datos, ip):
    with suppress(OSError):  # no hay nadie, o no es de Tuya
        socket.create_connection((ip, PUERTO), timeout=3).close()
        aire = Aire(datos | {"ip": ip})
        return aire if aire.leer() else None


class Aire:
    def __init__(self, datos):
        self.datos = datos  # nunca imprimir self.datos ni self.d: muestran la clave
        self.recorridas = None  # las redes que ya revisó enteras, y qué día
        self.d = tinytuya.Device(
            datos["id"], datos["ip"], datos["clave"], version=datos["version"], persist=True,
            connection_timeout=4, connection_retry_limit=1, send_retry_limit=1, port=PUERTO,
        )

    def leer(self):
        """Lo que el aire informa en este momento, o {} si no contesta."""
        # Primero se bota lo que quedó sin leer: status() entregaría ese estado viejo como si fuera el actual.
        while self.d.socket and select.select([self.d.socket], [], [], 0)[0]:
            self.d.receive()
        r = self.d.status()
        for _ in range(5):  # un aviso suelto puede llegar antes que la respuesta
            dps = (r or {}).get("dps", {})
            if "1" in dps and self.d.raw_recv[-1].cmd == RESPUESTA:
                return {nombre: dps.get(dp) for nombre, dp in DATOS.items()}
            if not dps:
                break
            r = self.d.receive()
        self.d.close()
        return {}

    def ordenar(self, cambios):
        """Da la orden y espera a que el aire muestre el cambio. Devuelve lo último que informó, o {} si no contesta."""
        self.leer()  # rehace la conexión si estaba cortada, para que la orden no se pierda
        inicio, enviadas = time.monotonic(), 0
        while True:
            if time.monotonic() - inicio >= enviadas * REPETIR:
                self.d.set_multiple_values({DATOS[nombre]: valor for nombre, valor in cambios.items()})
                enviadas += 1
            estado = self.leer()
            if cumple(estado, cambios) or time.monotonic() - inicio > ESPERA:
                return estado
            time.sleep(0.3)

    def buscar(self):
        """Si el router le cambió la dirección al aire, lo encuentra recorriendo la red. Otra que no sea la suya puede ser
        la casa con un router nuevo, o un café: esa la recorre una vez al día."""
        aqui = redes(), date.today()
        if self.datos["ip"].rpartition(".")[0] not in aqui[0] and aqui == self.recorridas:
            return
        self.recorridas = aqui
        if aire := encontrar(self.datos):
            self.datos, self.d = aire.datos, aire.d
