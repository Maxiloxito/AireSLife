"""Los celulares vinculados. El motor les abre en la red de la casa una puerta cifrada, y solo si hay alguno.

Para vincular uno, el PC y el celular muestran un número y la persona comprueba que sea el mismo. Sale del certificado
de cada lado: si otro equipo de la red se metiera entre los dos, los números no serían iguales.
"""
import hashlib
import ipaddress
import secrets
import sqlite3
import ssl
import threading
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer

from mando import PUERTO
from textos import decir

ESCUCHA = ("", PUERTO + 2)
ESPERA = 10  # segundos sin noticias para dar por ido a un celular, o por cerrada la página del PC
MES = 30 * 86400

TABLA = """
CREATE TABLE IF NOT EXISTS celulares (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    sello TEXT NOT NULL,  -- de su llave: con solo leer esta base no se puede entrar
    desde INTEGER NOT NULL,
    copia TEXT            -- la lista de horarios que guardó, para cumplirla cuando este PC no esté
);
CREATE TABLE IF NOT EXISTS quitados (  -- tienen la clave del aire hasta que vuelven a hablar con este PC, que los rechaza, y la borran
    sello TEXT NOT NULL,
    hasta INTEGER NOT NULL  -- hasta cuándo los espera la puerta abierta
);
"""


def sellar(datos):
    return hashlib.sha256(datos).hexdigest()


def numero(huella, azar_pc, azar_celular):
    n = int(sellar(huella + azar_pc + azar_celular)[:16], 16) % 1_000_000
    return f"{n // 1000:03} {n % 1000:03}"


def certificado(archivo):
    """La huella del certificado del motor, que lo distingue de cualquier otro equipo. La primera vez lo crea."""
    from cryptography import x509  # recién aquí: sin celulares, el motor no lo necesita
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    if not archivo.exists():
        llave, hoy = ec.generate_private_key(ec.SECP256R1()), datetime.now(timezone.utc)
        nombre = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Aire")])
        propio = (x509.CertificateBuilder().subject_name(nombre).issuer_name(nombre).public_key(llave.public_key())
                  .serial_number(x509.random_serial_number()).not_valid_before(hoy - timedelta(days=1))
                  .not_valid_after(hoy + timedelta(days=36500)).sign(llave, hashes.SHA256()))
        pem = serialization.Encoding.PEM
        nuevo = archivo.with_suffix(".nuevo")  # si el equipo se apaga justo aquí, no queda uno a medias
        nuevo.write_bytes(llave.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
                          + propio.public_bytes(pem))
        nuevo.replace(archivo)
    return x509.load_pem_x509_certificate(archivo.read_bytes()).fingerprint(hashes.SHA256())


class Puerta(ThreadingHTTPServer):
    allow_reuse_address = False

    def __init__(self, atiende, archivo):
        super().__init__(ESCUCHA, atiende)
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.load_cert_chain(archivo)
        self.abiertas = []  # de qué dirección es cada conexión

    def verify_request(self, _, de):
        # Que nadie en la red pueda ahogar al motor, ni un solo equipo ocuparlas todas y dejar afuera al celular
        cabe = ipaddress.ip_address(de[0]).is_private and len(self.abiertas) < 60 and self.abiertas.count(de[0]) < 20
        if cabe:
            self.abiertas.append(de[0])
        return cabe

    def process_request_thread(self, conexion, de):
        try:
            super().process_request_thread(conexion, de)
        finally:
            self.abiertas.remove(de[0])

    def finish_request(self, conexion, de):
        conexion.settimeout(ESPERA)
        with self.tls.wrap_socket(conexion, server_side=True) as segura:  # en su propio hilo: uno lento no hace esperar a los demás
            super().finish_request(segura, de)

    def handle_error(self, *_):
        pass  # se cortó, o no era un celular


class Celulares:
    def __init__(self, motor, archivo, atiende):
        self.motor, self.db, self.archivo, self.atiende = motor, motor.db, archivo, atiende
        self.db.executescript(TABLA)
        with suppress(sqlite3.OperationalError):  # las bases de antes no la tenían
            self.db.execute("ALTER TABLE celulares ADD COLUMN copia TEXT")
        self.puerta = self.huella = None
        self.hasta = 0  # hasta cuándo se puede vincular uno: mientras la persona tenga abierta esa página en el PC
        self.pide = {}  # el que se quiere vincular
        self.vistos = {}  # cuándo habló cada uno por última vez
        self.turno = threading.RLock()

    def revisar(self):
        """Abre la puerta si hace falta, y si no, la cierra."""
        with self.turno:
            ahora = self.motor.ahora()
            hace_falta = ahora < self.hasta or self.db.execute("SELECT 1 FROM celulares UNION SELECT 1 FROM quitados WHERE hasta > ?", (ahora,)).fetchone()
            if hace_falta and not self.puerta:
                self.huella = certificado(self.archivo)
                self.puerta = Puerta(self.atiende, self.archivo)
                self.puerta.motor = self.motor
                threading.Thread(target=self.puerta.serve_forever, daemon=True).start()
            elif self.puerta and not hace_falta:
                self.puerta.shutdown()
                self.puerta.server_close()
                self.puerta = None

    def conoce(self, permiso, copia):
        """Si un pedido viene de un celular vinculado. En cada uno cuenta qué lista de horarios tiene guardada."""
        sello = sellar((permiso or "").removeprefix("Bearer ").encode())
        fila = self.db.execute("SELECT id, copia FROM celulares WHERE sello = ?", (sello,)).fetchone()
        if fila:
            self.vistos[fila["id"]] = self.motor.ahora()
            if copia != fila["copia"]:
                self.db.execute("UPDATE celulares SET copia = ? WHERE id = ?", (copia, fila["id"]))
        else:  # si es uno que quitaron, con esto se entera. Se le da un minuto más, por si el rechazo se pierde en el camino
            self.db.execute("UPDATE quitados SET hasta = ? WHERE sello = ?", (self.motor.ahora() + 60, sello))
        return bool(fila)

    def copias(self, actual):
        """El nombre de cada celular, y si tiene la lista de horarios al día para cumplirla si falta este PC."""
        return [(c["nombre"], c["copia"] == actual) for c in self.db.execute("SELECT nombre, copia FROM celulares ORDER BY id")]

    def pendiente(self, id=None):
        """El que se está vinculando, o {}. Con `id`, tiene que ser ese mismo."""
        ahora = self.motor.ahora()
        if self.pide and (ahora - self.pide["visto"] > ESPERA or (ahora >= self.hasta and "llave" not in self.pide)):
            self.pide = {}
        if id and self.pide.get("id") != id:
            raise ValueError(decir("no_aceptado"))
        return self.pide

    # --- lo que pide la app del PC ---

    def ver(self):
        """Los vinculados y el que quiere vincularse. Mientras la app lo siga preguntando, se puede vincular uno."""
        ahora = self.motor.ahora()
        with self.turno:
            self.hasta = ahora + ESPERA
            try:
                self.revisar()
            except OSError:
                raise ValueError(decir("puerta_ocupada")) from None
            pide = self.pendiente()
            return {"celulares": [{"id": c["id"], "nombre": c["nombre"], "desde": c["desde"], "en_uso": ahora - self.vistos.get(c["id"], 0) < ESPERA}
                                  for c in self.db.execute("SELECT * FROM celulares ORDER BY id")],
                    "pide": {"nombre": pide["nombre"], "numero": pide["numero"]} if "numero" in pide and "llave" not in pide else None}

    def aceptar(self, numero):
        """La persona vio el mismo número en los dos lados."""
        with self.turno:
            pide = self.pendiente()
            if "llave" in pide or pide.get("numero") != numero:  # podría haber cambiado justo antes de tocar el botón
                raise ValueError(decir("ya_no_espera"))
            llave = secrets.token_urlsafe(32)
            self.db.execute("INSERT INTO celulares (nombre, sello, desde) VALUES (?, ?, ?)",
                            (pide["nombre"], sellar(llave.encode()), self.motor.ahora()))
            pide["llave"] = llave
        self.motor.anotar("motor", "vinculaste", nombre=pide["nombre"])
        return {}

    def rechazar(self):
        self.pide = {}
        return {}

    def quitar(self, id):
        fila = self.db.execute("DELETE FROM celulares WHERE id = ? RETURNING nombre, sello", (id,)).fetchone()
        if fila:
            self.db.execute("INSERT INTO quitados VALUES (?, ?)", (fila["sello"], self.motor.ahora() + MES))
            self.motor.anotar("motor", "quitaste", nombre=fila["nombre"])
        return {}

    # --- lo que pide un celular que todavía no está vinculado ---

    def vincular(self, nombre):
        """El motor elige su parte del número y entrega solo el sello: así nadie puede acomodar la otra parte para que calce."""
        with self.turno:
            if self.motor.ahora() >= self.hasta:
                raise ValueError(decir("abre_en_el_pc"))
            if self.pendiente():
                raise ValueError(decir("pc_ocupado"))
            azar = secrets.token_bytes(16)
            self.pide = {"id": secrets.token_hex(16), "nombre": str(nombre)[:40], "azar": azar, "visto": self.motor.ahora()}
            return {"id": self.pide["id"], "sello": sellar(azar)}

    def comparar(self, id, azar):
        with self.turno:
            pide = self.pendiente(id)
            if "numero" in pide:  # una sola vez: con más intentos podría buscar uno que calce
                raise ValueError(decir("ya_mostrado"))
            pide["numero"] = numero(self.huella, pide["azar"], bytes.fromhex(azar))
            return {"azar": pide["azar"].hex()}

    def esperar(self, id):
        """La llave del celular, o None mientras la persona no diga en el PC que el número es el mismo."""
        with self.turno:
            pide = self.pendiente(id)
            pide["visto"] = self.motor.ahora()
            return {"llave": pide.get("llave")}
