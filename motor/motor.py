"""Motor del aire: cumple los horarios, comprueba cada orden y anota lo que pasa.

Escucha solo dentro de este PC (127.0.0.1), y a quien traiga la contraseña interna: la app y los comandos de mando.py.
Los celulares tienen su propia puerta, en celulares.py.
"""
import json
import secrets
import sqlite3
import sys
import threading
import time
import traceback
from contextlib import suppress
from datetime import date, datetime
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ajustes import conocido, revisar
from celulares import Celulares, sellar
from conexion import Aire, cumple, encontrar
from horario import consejo, local, ocurrencias, proxima
from mando import PERMISO, PUERTO
from textos import IDIOMA, TEXTOS, cuando, decir, en_palabras

PRIVADO = Path.home() / "aire-motor" / "aire.json"  # ID, IP, clave y versión. Siempre aquí, aunque el motor corra desde otra carpeta
BASE = Path(__file__).resolve().parent / "motor.db"

CADA = 5  # segundos entre lecturas, y entre reintentos
CAIDA = 60  # segundos sin respuesta para dar por perdida la conexión
BUSCAR = 10 * 60  # cada cuánto busca al aire en la red mientras no responde
PREVIA = 10 * 60  # cuánto antes de la hora avisa si el aire no responde
PACIENCIA = 5 * 60  # cuánto reintenta antes de avisar
LIMITE = 2 * 3600  # atraso máximo: apagar o bajar la temperatura tarde todavía sirve
LIMITE_ENCENDER = 10 * 60  # encender tarde, casi nunca
GUARDAR = 30 * 86400  # cuánto dura el historial. Siempre más que la semana que se revisa al partir: si no, volvería a anotar lo ya cumplido

TABLAS = """
CREATE TABLE IF NOT EXISTS automatizaciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,  -- negativo si la creó un celular mientras este PC no estaba
    cambios TEXT NOT NULL,   -- qué pedirle al aire, en JSON: {"encendido": false}
    hora TEXT NOT NULL,
    dias TEXT NOT NULL,      -- 0 es lunes y 6 domingo; vacío si es una sola vez
    fecha TEXT,              -- solo si es una sola vez
    desde INTEGER NOT NULL,  -- desde cuándo está así: lo anterior no se cumple con atraso
    activa INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS historial (
    id INTEGER PRIMARY KEY,
    momento INTEGER NOT NULL,  -- cuándo pasó; en una automatización, para cuándo estaba programada
    tipo TEXT NOT NULL,
    texto TEXT NOT NULL,       -- su nombre en la carpeta textos
    cambios TEXT,              -- qué se le pidió al aire, si se trata de eso
    automatizacion INTEGER,    -- desde aquí, solo para las automatizaciones
    intentos INTEGER NOT NULL DEFAULT 0,
    pendiente INTEGER NOT NULL DEFAULT 0,
    datos TEXT,                -- lo que completa el texto, en JSON
    visto INTEGER NOT NULL DEFAULT 0,  -- si es un aviso y la persona ya lo cerró
    UNIQUE (automatizacion, momento)
);
"""


def como_esta(estado):
    return ("esta_encendido" if estado["encendido"] else "esta_apagado") if estado else "no_responde"


class Motor:
    def __init__(self, aire, base, reloj=time.time):
        self.aire, self.reloj = aire, reloj  # sin aire, solo sabe conectar uno
        self.pedido, self.claves = (), {}  # el último QR, y las claves que entregó SmartLife
        self.turno = threading.Lock()  # una conversación a la vez por la misma conexión
        # Guarda cada cambio al instante. Cada consulta va por separado: compartidas, las de dos hilos a la vez se mezclan y faltan filas.
        self.db = sqlite3.connect(base, check_same_thread=False, isolation_level=None, cached_statements=0)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(TABLAS)
        for columna in "datos TEXT", "visto INTEGER NOT NULL DEFAULT 0":
            with suppress(sqlite3.OperationalError):  # las bases de antes no la tenían
                self.db.execute(f"ALTER TABLE historial ADD COLUMN {columna}")
        self.estado, self.leido = {}, None  # lo último que informó el aire, y cuándo
        self.duda = False  # si la última orden quedó sin confirmar
        self.caido = None  # desde cuándo no responde
        self.buscado = 0
        self.revisado = self.ahora() - 7 * 86400  # al partir, revisa qué quedó sin hacer en la última semana
        self.avisado = set()
        self.celulares = Celulares(self, Path(base).with_name("celulares.pem"), PedidoCelular)
        self.fin = threading.Event()

    def ahora(self):
        return int(self.reloj())

    def automatizaciones(self):
        return [dict(a) | {"cambios": json.loads(a["cambios"]), "activa": bool(a["activa"])} for a in self.db.execute("SELECT * FROM automatizaciones")]

    def activas(self):
        return [a for a in self.automatizaciones() if a["activa"]]

    def anotar(self, tipo, clave, cambios=None, **datos):
        self.db.execute("INSERT INTO historial (momento, tipo, texto, cambios, datos) VALUES (?, ?, ?, ?, ?)",
                        (self.ahora(), tipo, clave, cambios and json.dumps(cambios), json.dumps(datos)))

    def avisar(self, caso, clave, cambios=None, **datos):
        """Deja un aviso, una sola vez por `caso`."""
        if caso not in self.avisado:
            self.anotar("aviso", clave, cambios, **datos)
            self.avisado.add(caso)

    def frase(self, fila):
        """Lo anotado, en el idioma de quien pregunta. Lo de las primeras versiones quedó guardado ya escrito."""
        if not fila["datos"]:
            return fila["texto"]
        datos = json.loads(fila["datos"])
        if "para" in datos:
            datos["para"] = cuando(datos["para"], self.ahora())
        return decir(fila["texto"], json.loads(fila["cambios"] or "null"), **datos)

    # --- lo que hace cada 5 segundos ---

    def ciclo(self):
        if self.aire:
            self.seguro(self.recibir)
            estado = self.seguro(self.leer)
            self.seguro(self.cumplir, estado or {})
            self.seguro(self.revisar_antes)
        self.seguro(self.podar)
        self.seguro(self.celulares.revisar)

    def seguro(self, paso, *datos):
        """Corre un paso sin que un error interno detenga al motor ni a los otros pasos."""
        try:
            return paso(*datos)
        except Exception as e:
            donde = traceback.extract_tb(e.__traceback__)[-1]
            # Sin el mensaje del error, que podría traer datos privados.
            error = {"error": type(e).__name__, "archivo": Path(donde.filename).name, "linea": donde.lineno}
            with suppress(sqlite3.Error):  # sin espacio en el disco no hay dónde anotar; lo que importa es seguir
                self.avisar(tuple(error.values()), "error_interno", **error)

    def recibir(self):
        """Deja pendiente en el historial cada automatización a la que le llegó la hora."""
        ahora = self.ahora()
        for a in self.activas():
            for t in ocurrencias(a, a["desde"] if a["fecha"] else max(a["desde"], self.revisado), ahora):
                self.db.execute(
                    "INSERT OR IGNORE INTO historial (momento, tipo, texto, cambios, datos, automatizacion, pendiente)"
                    " VALUES (?, 'horario', 'en_curso', ?, '{}', ?, 1)", (t, json.dumps(a["cambios"]), a["id"]))
        self.revisado = ahora

    def leer(self):
        """Lo que el aire informa ahora, o {} si no responde. Anota los cambios que el motor no pidió."""
        with self.turno:
            estado, ahora = self.aire.leer(), self.ahora()
            if estado:
                if self.estado and not self.duda and estado["encendido"] != self.estado["encendido"]:
                    self.anotar("cambio", "cambio_ajeno", como=como_esta(estado))
                if estado["falla"]:
                    self.avisar(("falla", estado["falla"]), "aviso_falla")
                self.estado, self.leido, self.caido, self.duda = estado, ahora, None, False
            else:
                self.caido = self.caido or ahora
                if ahora - self.caido >= CAIDA and ahora - self.buscado >= BUSCAR:
                    self.buscado = ahora
                    self.aire.buscar()
            return estado

    def ordenar(self, cambios):
        """Da la orden y devuelve el estado que la confirma, o {} si el aire no la confirmó."""
        if not self.aire:
            raise ValueError(decir("falta_aire"))
        with self.turno:
            estado = self.estado = self.aire.ordenar(cambios)
            if estado:
                self.leido, self.caido = self.ahora(), None
            self.duda = not cumple(estado, cambios)
            return {} if self.duda else estado

    def cumplir(self, estado):
        """Intenta lo pendiente. `estado` es lo que el aire informó en este mismo ciclo."""
        hay_respaldo = any(al_dia for _, al_dia in self.celulares.copias(self.copia()))
        for p in self.db.execute("SELECT * FROM historial WHERE pendiente ORDER BY momento, id").fetchall():
            cambios, atraso = json.loads(p["cambios"]), self.ahora() - p["momento"]
            limite = LIMITE_ENCENDER if cambios.get("encendido") else LIMITE
            if atraso > limite:
                if hay_respaldo and not p["intentos"]:
                    self.cerrar(p, 0, "le_tocaba")
                    continue
                motivo = "no_obedecio" if p["intentos"] else "motor_detenido"
                self.cerrar(p, p["intentos"], "no_cumplido", motivo=motivo)
                self.avisar(("fracaso", p["id"]), "aviso_fracaso", cambios,
                            para=p["momento"], motivo=motivo, intentos=p["intentos"], como=como_esta(estado))
                continue
            # La orden va antes que cualquier anotación: si la base falla, el aire se apaga igual.
            ya_estaba = cumple(estado, cambios)
            confirmado = estado if ya_estaba else self.seguro(self.ordenar, cambios)
            intentos = p["intentos"] + 1
            if confirmado:
                estado = confirmado
                hora = f"{local(self.ahora()):%H:%M:%S}"
                self.cerrar(p, intentos, "cumplido_tarde" if intentos > 1 else "ya_estaba" if ya_estaba else "cumplido", hora=hora)
                if ("demora", p["id"]) in self.avisado:
                    self.avisar(("resuelto", p["id"]), "aviso_resuelto", cambios, hora=hora)
                continue
            self.db.execute("UPDATE historial SET intentos = ? WHERE id = ?", (intentos, p["id"]))
            if atraso >= PACIENCIA:
                self.avisar(("demora", p["id"]), "aviso_demora", cambios,
                            para=p["momento"], como=como_esta(estado), hasta=f"{local(p['momento'] + limite):%H:%M}")

    def cerrar(self, p, intentos, clave, **datos):
        if not self.db.execute("SELECT pendiente FROM historial WHERE id = ?", (p["id"],)).fetchone()[0]:
            return  # la persona borró, pausó o cambió el horario mientras se intentaba
        self.db.execute("DELETE FROM automatizaciones WHERE id = ? AND fecha IS NOT NULL", (p["automatizacion"],))
        self.db.execute("UPDATE historial SET pendiente = 0, intentos = ?, texto = ?, datos = ? WHERE id = ? AND pendiente",
                        (intentos, clave, json.dumps(datos | {"intentos": intentos}), p["id"]))

    def revisar_antes(self):
        """Avisa a tiempo si el aire no responde y dentro de poco le toca algo."""
        ahora = self.ahora()
        if self.caido and ahora - self.caido >= CAIDA:
            for a in self.activas():
                t = proxima(a, ahora)
                if t and t - ahora <= PREVIA:
                    self.avisar(("previa", a["id"], t), "aviso_previo", a["cambios"], hora=a["hora"])

    def podar(self):
        """Borra lo más viejo del historial, que muestra a qué hora hay gente en la casa."""
        self.db.execute("DELETE FROM historial WHERE momento < ? AND NOT pendiente", (self.ahora() - GUARDAR,))

    # --- lo que se le puede pedir ---

    def resumen(self):
        ahora, autos = self.ahora(), self.automatizaciones()
        en_curso = {p["automatizacion"] for p in self.db.execute("SELECT automatizacion FROM historial WHERE pendiente")}
        copia, recomienda = self.copia(autos), consejo(autos, ahora)
        copias, lista = self.celulares.copias(copia), []
        for a in autos:
            a["proxima"] = proxima(a, ahora) if a["activa"] else None
            # Una de una sola vez se queda sin próxima apenas llega su hora, un poco antes de quedar pendiente.
            a["en_curso"] = a["activa"] and (a["id"] in en_curso or not a["proxima"])
            lista.append(a | self.leyenda(a, ahora))
        lista.sort(key=lambda a: (not a["activa"], a["proxima"] or 0, a["hora"]))
        return {
            "ahora": ahora,
            "conectado": bool(self.aire),
            "responde": bool(self.estado) and not self.caido,
            "leido": self.leido,
            "aire": self.estado,
            "automatizaciones": lista,
            "copia": copia,
            "atrasados": [nombre for nombre, al_dia in copias if not al_dia] if copias else None,  # celulares sin los últimos cambios
            "consejo": decir(recomienda[0], **recomienda[1]) if recomienda else None,
            "avisos": [{"id": r["id"], "momento": r["momento"], "texto": self.frase(r)} for r in self.db.execute(
                "SELECT * FROM historial WHERE tipo = 'aviso' AND NOT visto AND momento > ? ORDER BY id", (ahora - 86400,))],
        }

    def cerrar_aviso(self, id):
        """La persona lo cerró, y con él los de antes: no salen de nuevo en el PC ni en los celulares. En el historial quedan."""
        self.db.execute("UPDATE historial SET visto = 1 WHERE tipo = 'aviso' AND id <= ?", (int(id),))
        return {}

    def copia(self, autos=None):
        """El sello de la lista de horarios: así se sabe qué celulares la tienen guardada."""
        return sellar(json.dumps(self.automatizaciones() if autos is None else autos).encode())

    def ultimos(self):
        return [{"momento": r["momento"], "tipo": r["tipo"], "texto": self.frase(r), "intentos": r["intentos"]} for r in self.db.execute(
            "SELECT * FROM historial ORDER BY momento DESC, id DESC LIMIT 100")]

    @staticmethod
    def leyenda(a, ahora):
        return {"que": en_palabras(a["cambios"]), "cuando": cuando(a["proxima"], ahora) if a["proxima"] else None}

    def orden(self, cambios):
        revisar(cambios)
        cumplida = bool(self.ordenar(cambios))
        clave = "orden_si" if cumplida else "orden_no"
        self.anotar("orden", clave, cambios)
        return {"cumplida": cumplida, "texto": decir(clave, cambios)}

    def programar(self, cambios, hora, dias, id=None, fecha=None, desde=None, activa=True):
        """Crea una automatización, o cambia la número `id`. Sin días, se cumple una sola vez: la próxima vez que
        llegue esa hora. Lo que sigue a `id` es para las que un celular guardó antes."""
        revisar(cambios)
        if not isinstance(dias, str) or set(dias) - set("0123456"):
            raise ValueError(decir("dias_malos"))
        try:
            hora = f"{datetime.strptime(hora, '%H:%M'):%H:%M}"
        except (TypeError, ValueError):
            raise ValueError(decir("hora_mala")) from None
        ahora = self.ahora()
        fecha = None if dias else str(date.fromisoformat(fecha) if fecha else
                                      local(proxima({"hora": hora, "dias": "0123456", "fecha": None}, ahora)).date())
        # Un solo paso: si el equipo se apaga justo al cambiarla, queda la vieja o la nueva, nunca ninguna.
        nueva = dict(self.db.execute(
            "INSERT OR REPLACE INTO automatizaciones (id, cambios, hora, dias, fecha, desde, activa) VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING *",
            (id and int(id), json.dumps(cambios), hora, dias, fecha, int(desde or ahora), bool(activa))).fetchone())
        self.cancelar(nueva["id"], "cancelado_cambio")
        nueva |= {"cambios": cambios, "proxima": proxima(nueva, ahora), "ahora": ahora}
        return nueva | self.leyenda(nueva, ahora)

    def activar(self, id, activa):
        """Pausa una automatización o la vuelve a activar. Al activarla cuenta desde ahora: no recupera lo pasado."""
        a = next((a for a in self.automatizaciones() if a["id"] == id), None)
        if not a:
            raise ValueError(decir("sin_horario", id=id))
        if activa:
            return self.programar(a["cambios"], a["hora"], a["dias"], id)
        self.db.execute("UPDATE automatizaciones SET activa = 0, desde = ? WHERE id = ?", (self.ahora(), id))
        self.cancelar(id, "cancelado_pausa")
        return {}

    def borrar(self, id):
        if not self.db.execute("DELETE FROM automatizaciones WHERE id = ? RETURNING id", (int(id),)).fetchone():
            raise ValueError(decir("sin_horario", id=id))
        self.cancelar(int(id), "cancelado_borrado")
        return {}

    def cancelar(self, id, clave):
        self.db.execute("UPDATE historial SET pendiente = 0, texto = ?, datos = '{}' WHERE pendiente AND automatizacion = ?", (clave, id))

    def detener(self):
        self.fin.set()
        return {}

    # --- lo que solo pide un celular vinculado ---

    def entregar(self):
        """Cómo hablarle al aire sin este PC."""
        if not self.aire:
            raise ValueError(decir("falta_aire"))
        return self.aire.datos

    def sincronizar(self, horarios, historial):
        """Lo que un celular cambió y cumplió mientras este PC no estaba. Si los dos cambiaron el mismo horario, vale lo último."""
        for h in horarios:
            id, desde = int(h["id"]), int(h["desde"])
            aqui = self.db.execute("SELECT desde FROM automatizaciones WHERE id = ?", (id,)).fetchone()
            if aqui["desde"] >= desde if aqui else not h.get("nueva"):
                continue  # en el PC se cambió después, o se borró
            if h.get("borrada"):
                self.borrar(id)
            else:
                self.programar(h["cambios"], h["hora"], h["dias"], id, h["fecha"], desde, h["activa"])
            self.db.execute("DELETE FROM historial WHERE automatizacion = ? AND momento > ? AND texto = 'le_tocaba'", (id, desde))
        for h in historial:
            revisar(h["cambios"])
            decir(h["texto"], h["cambios"], **h["datos"])  # si algo no calza, que se sepa ahora y no al mostrarlo
            self.db.execute(
                "INSERT INTO historial (momento, tipo, texto, cambios, datos, automatizacion, intentos) VALUES (?, 'horario', ?, ?, ?, ?, ?)"
                " ON CONFLICT DO UPDATE SET pendiente = 0, texto = excluded.texto, cambios = excluded.cambios, datos = excluded.datos, intentos = excluded.intentos"
                " WHERE texto = 'le_tocaba' OR (excluded.texto <> 'no_cumplido' AND texto NOT LIKE 'cumplido%')",
                (int(h["momento"]), h["texto"], json.dumps(h["cambios"]), json.dumps(h["datos"]), int(h["automatizacion"]), int(h["intentos"])))
        return {}

    # --- conectar un aire ---

    def mostrar_qr(self, codigo):
        import smartlife  # recién aquí: si un día falla algo de Tuya, los horarios se cumplen igual
        token = smartlife.pedir_qr(codigo)
        self.pedido = codigo, token
        return {"qr": smartlife.dibujar(token)}

    def esperar(self):
        """Los aires de la cuenta de SmartLife, o None mientras la persona no confirme en el celular."""
        import smartlife
        aires = smartlife.leer_cuenta(*self.pedido)
        if aires:
            self.claves = {a["id"]: a["local_key"] for a in aires}  # no salen del motor: a la app le bastan los nombres
        return {"aires": aires and [{"id": a["id"], "nombre": a["name"]} for a in aires]}

    def conectar(self, id, clave=None):
        """Busca ese aire en la red y se queda con él. Si no resulta, sigue con el que tenía."""
        datos = {"id": id, "clave": clave or self.claves.get(id, ""), "version": 3.5}
        if len(datos["clave"]) != 16:
            raise ValueError(decir("clave_corta"))
        aire = encontrar(datos)
        if not aire:
            raise ValueError(decir("no_encontre") + (f" {decir('revisa_clave')}" if clave else ""))
        if not conocido(aire.leer()):
            raise ValueError(decir("otro_modelo"))
        PRIVADO.write_text(json.dumps(aire.datos, indent=2), encoding="utf-8")
        with self.turno:
            if self.aire:
                self.aire.d.close()
            self.aire, self.estado, self.caido = aire, {}, None
        self.anotar("motor", "conectaste")
        self.leer()
        return {}


RUTAS = {
    ("GET", "/estado"): Motor.resumen,
    ("GET", "/historial"): Motor.ultimos,
    ("POST", "/visto"): Motor.cerrar_aviso,
    ("POST", "/orden"): Motor.orden,
    ("POST", "/programar"): Motor.programar,
    ("POST", "/activar"): Motor.activar,
    ("POST", "/borrar"): Motor.borrar,
    ("POST", "/detener"): Motor.detener,
    ("POST", "/qr"): Motor.mostrar_qr,
    ("POST", "/aires"): Motor.esperar,
    ("POST", "/conectar"): Motor.conectar,
    ("POST", "/celulares"): lambda m: m.celulares.ver(),
    ("POST", "/aceptar"): lambda m, numero: m.celulares.aceptar(numero),
    ("POST", "/rechazar"): lambda m: m.celulares.rechazar(),
    ("POST", "/quitar"): lambda m, id: m.celulares.quitar(id),
}
VINCULAR = {
    ("POST", "/vincular"): lambda m, nombre: m.celulares.vincular(nombre),
    ("POST", "/comparar"): lambda m, id, azar: m.celulares.comparar(id, azar),
    ("POST", "/esperar"): lambda m, id: m.celulares.esperar(id),
}
SIN_PC = {  # lo que un celular necesita para seguir solo cuando este PC no está
    ("GET", "/aire"): Motor.entregar,
    ("POST", "/sincronizar"): Motor.sincronizar,
}


class Cabeceras:
    """Las de un pedido, hasta 16 KB. Python acepta más de 6 MB, y al leerlas todavía no se sabe quién habla."""

    def __init__(self, llega):
        self.llega, self.quedan = llega, 16_384

    def readline(self, largo):
        linea = self.llega.readline(min(largo, self.quedan + 1))
        self.quedan -= len(linea)
        if self.quedan < 0:
            raise HTTPException  # http.server lo rechaza y corta la conexión
        return linea


class Pedido(BaseHTTPRequestHandler):
    """Un pedido hecho desde este mismo PC."""
    timeout = 10
    rutas = RUTAS

    def parse_request(self):
        todo, self.rfile = self.rfile, Cabeceras(self.rfile)
        try:
            return super().parse_request()
        finally:
            self.rfile = todo

    def permitido(self):
        # Está en un archivo que solo lee la cuenta de la persona. Sin esto, cualquier programa, otra cuenta de Windows o una
        # página web podrían darle órdenes al aire, y hasta vincularse como celular y llevarse su clave.
        return secrets.compare_digest(self.headers["Authorization"] or "", f"Bearer {self.server.permiso}")

    def atender(self):
        accion = self.rutas.get((self.command, self.path))
        idioma = self.headers["Accept-Language"]
        IDIOMA.set(idioma if idioma in TEXTOS else "es")
        try:
            largo = int(self.headers["Content-Length"] or 0)
            if not 0 <= largo <= 100_000:  # con uno negativo, read() no pararía hasta llenar la memoria
                raise ValueError(decir("no_permitido"))
            cuerpo = self.rfile.read(largo)  # también si se va a rechazar: cerrar con datos sin leer puede botar la respuesta
            if not self.permitido() or (self.command == "POST" and self.headers["Content-Type"] != "application/json"):
                return self.responder(403, {"error": decir("no_permitido")})
            if not accion:
                return self.responder(404, {"error": decir("no_existe")})
            datos = accion(self.server.motor, **json.loads(cuerpo or "{}"))
        except (KeyError, TypeError, ValueError) as e:
            return self.responder(400, {"error": str(e)})
        self.responder(200, datos)

    do_GET = do_POST = atender

    def responder(self, codigo, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *_):
        pass


class PedidoCelular(Pedido):
    """Un pedido que llega por la red de la casa: solo de un celular vinculado, y solo para usar el aire."""
    rutas = VINCULAR | SIN_PC | {r: RUTAS[r] for r in RUTAS if r[1] in ("/estado", "/historial", "/visto", "/orden", "/programar", "/activar", "/borrar")}
    disable_nagle_algorithm = True
    # Sin HTTP/1.1, que deja la conexión abierta: si el PC se suspende, el celular tardaría hasta 15 segundos en notarlo y seguir solo

    def permitido(self):
        return (self.command, self.path) in VINCULAR or self.server.motor.celulares.conoce(self.headers["Authorization"], self.headers["Copia"])


class Servidor(ThreadingHTTPServer):
    allow_reuse_address = False  # en Windows, reutilizar la dirección dejaría correr dos motores a la vez


def main(base=BASE, cada=CADA):
    try:
        servidor = Servidor(("127.0.0.1", PUERTO), Pedido)
    except OSError:
        sys.exit("El motor ya está funcionando.")
    servidor.permiso = secrets.token_urlsafe(32)
    PERMISO.write_text(servidor.permiso)
    motor = servidor.motor = Motor(Aire(json.loads(PRIVADO.read_text(encoding="utf-8"))) if PRIVADO.exists() else None, base)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    motor.anotar("motor", "motor_empezo")
    print("Motor funcionando. Para detenerlo, Ctrl+C.", flush=True)
    try:
        motor.ciclo()
        while not motor.fin.wait(cada):
            motor.ciclo()
    except KeyboardInterrupt:
        pass
    motor.anotar("motor", "motor_detuvo")


if __name__ == "__main__":
    main()
