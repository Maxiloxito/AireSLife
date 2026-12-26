"""Comandos para usar el motor sin la app. No hablan con el aire: le piden las cosas al motor."""
import http.client
import json
import os
import re
import sys
from pathlib import Path

from horario import local
from textos import TEXTOS, cuando, en_palabras

PUERTO = int(os.environ.get("AIRE_PUERTO", 8765))
PERMISO = Path.home() / "aire-motor" / f"permiso-{PUERTO}.txt"  # la contraseña interna: el motor pone otra cada vez que parte
AIRE = r"~\aire-motor\aire"  # así se escribe en PowerShell
DIAS = TEXTOS["es"]["dias"].split(",")
AYUDA = f"""Comandos. Se escriben con la ruta completa, por ejemplo {AIRE} estado
  aire estado                             cómo está el aire, qué viene y los avisos nuevos
  aire apagar                             lo apaga y comprueba que se apagó
  aire encender frio 22 alto              lo enciende así; también sirve solo «encender»
  aire 24                                 cambia solo la temperatura
  aire programar apagar 01:00             todos los días
  aire programar encender frio 22 07:30 lun,mar,vie
  aire programar 24 01:00 una-vez         solo la próxima vez que sean las 01:00
  aire borrar 3                           borra el horario número 3
  aire historial                          lo que se cumplió y lo que no
  aire motor                              echa a andar el motor en esta ventana
  aire detener                            detiene el motor: los horarios no se cumplen
Palabras: apagar, encender, frio, calor, seco, ventilar, bajo, alto, dormir, no-dormir y los grados, de 16 a 31."""
PALABRAS = {
    "apagar": {"encendido": False}, "encender": {"encendido": True},
    "frio": {"modo": "cool"}, "calor": {"modo": "heat"}, "seco": {"modo": "dry"}, "ventilar": {"modo": "fan"},
    "bajo": {"ventilador": "low"}, "alto": {"ventilador": "high"},
    "dormir": {"dormir": True}, "no-dormir": {"dormir": False},
}


def pedir(ruta, metodo="POST", **cuerpo):
    c = http.client.HTTPConnection("127.0.0.1", PUERTO, timeout=90)
    try:
        c.request(metodo, ruta, json.dumps(cuerpo), {"Content-Type": "application/json", "Authorization": f"Bearer {PERMISO.read_text()}"})
    except (ConnectionRefusedError, FileNotFoundError):
        sys.exit(f"El motor no está funcionando. Para echarlo a andar, abre la app Aire o escribe {AIRE} motor")
    r = c.getresponse()
    datos = json.loads(r.read())
    if r.status != 200:
        sys.exit(datos["error"])
    return datos


def leer_cambios(palabras):
    """«encender frio 22» pasa a {"encendido": True, "modo": "cool", "deseada": 22}."""
    cambios = {}
    for p in palabras:
        if not p.isdecimal() and p not in PALABRAS:
            sys.exit(f"No entendí «{p}». Para ver los comandos: {AIRE}")
        cambios |= {"deseada": int(p)} if p.isdecimal() else PALABRAS[p]
    return cambios


def leer_dias(palabras):
    """«lun,mar» pasa a «01». Sin nada son todos los días, y «una-vez» queda vacío."""
    texto = " ".join(palabras)
    if texto in ("una-vez", "una vez"):
        return ""
    cortos = [sin_tildes(d) for d in DIAS]
    try:
        return "".join(str(cortos.index(d[:3])) for d in re.split(r"[,\s]+", texto)) if texto else "0123456"
    except ValueError:
        sys.exit("No entendí los días. Escribe por ejemplo lun,mar,vie, o una-vez, o nada para todos los días.")


def sin_tildes(texto):
    return texto.lower().translate(str.maketrans("áéí", "aei"))


def describir(a):
    que = f"{a['que']} a las {a['hora']}"
    if not a["activa"]:
        return f"{que}: en pausa"
    if a.get("en_curso"):
        return f"{que}: intentándolo ahora"
    if a["fecha"]:
        return f"{que}, SOLO UNA VEZ: {a['cuando']}"
    dias = "todos los días" if len(a["dias"]) == 7 else ", ".join(DIAS[int(d)] for d in a["dias"])
    return f"{que}, {dias}. Próxima: {a['cuando']}"


def estado():
    r = pedir("/estado", "GET")
    if not r["conectado"]:
        sys.exit("Falta conectar tu aire. Abre la app Aire y sigue los pasos.")
    a, ahora = r["aire"], r["ahora"]
    if r["responde"]:
        como = {n: a[n] for n in ("encendido", "modo", "deseada", "ventilador", "dormir") if not (n == "deseada" and a["modo"] == "fan") and not (n == "dormir" and not a["dormir"])}
        print(f"Aire {en_palabras(como, quedo=True)}, {a['ambiente']} °C en la habitación (leído hace {ahora - r['leido']} s)")
    else:
        print("El aire NO responde." + (f" Último contacto: {cuando(r['leido'], ahora)}." if r["leido"] else ""))
    print("\nLo que viene:" if r["automatizaciones"] else "\nNo hay nada programado.")
    for auto in r["automatizaciones"]:
        print(f"  {auto['id']}  {describir(auto)}")
    if r["consejo"]:
        print(r["consejo"])
    print("\nAvisos nuevos:" if r["avisos"] else "\nSin avisos nuevos.")
    for aviso in r["avisos"]:
        print(f"  {local(aviso['momento']):%d-%m %H:%M}  {aviso['texto']}")


def main():
    palabras = [sin_tildes(p) for p in sys.argv[1:]]
    match palabras:
        case [] | ["ayuda"]:
            print(AYUDA)
        case ["estado"]:
            estado()
        case ["programar", *resto]:
            n = next((n for n, p in enumerate(resto) if ":" in p), None)
            if n is None:
                sys.exit("Falta la hora, por ejemplo 01:00.")
            a = pedir("/programar", cambios=leer_cambios(resto[:n]), hora=resto[n], dias=leer_dias(resto[n + 1:]))
            print(f"Programado con el número {a['id']}: {describir(a)}")
            if c := pedir("/estado", "GET")["consejo"]:
                print(c)
        case ["borrar", numero]:
            pedir("/borrar", id=numero)
            print(f"Borrado el horario {numero}.")
        case ["historial"]:
            for h in reversed(pedir("/historial", "GET")):
                print(f"{local(h['momento']):%d-%m %H:%M}  {h['texto']}")
        case ["detener"]:
            pedir("/detener")
            print("Motor detenido.")
        case ["motor"]:
            import motor
            motor.main()
        case _:
            r = pedir("/orden", cambios=leer_cambios(palabras))
            print(r["texto"])
            sys.exit(not r["cumplida"])


if __name__ == "__main__":
    main()
