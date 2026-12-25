"""Lo que dice el motor, en el idioma de quien pregunta. Los textos están en la carpeta textos, un archivo por idioma."""
import xml.etree.ElementTree as ET
from contextvars import ContextVar
from pathlib import Path

from horario import local

TEXTOS = {a.stem: {t.get("name"): t.text for t in ET.parse(a).getroot()} for a in Path(__file__).parent.glob("textos/*.xml")}
IDIOMA = ContextVar("idioma", default="es")  # cada pedido trae el suyo; el historial guarda nombres y datos, no frases


def decir(clave, cambios=None, **datos):
    """El texto de ese nombre. De los cambios que se le piden al aire salen «apagar» ({que}), «Apagar» ({Que}) y «apagado» ({quedo})."""
    textos = TEXTOS[IDIOMA.get()]
    if cambios:
        que = en_palabras(cambios)
        datos |= {"que": que, "Que": que[0].upper() + que[1:], "quedo": en_palabras(cambios, quedo=True)}
    datos |= {n: textos[datos[n]].format(**datos) for n in ("como", "motivo") if n in datos}  # son nombres de otros textos
    texto = textos[clave].format(**datos)
    return f"{texto} {textos['por_celular']}" if datos.get("celular") else texto


def en_palabras(cambios, quedo=False):
    """Como orden, «encender en frío a 22 °C». Como resultado, «encendido en frío a 22 °C»."""
    textos, partes = TEXTOS[IDIOMA.get()], []
    if "encendido" in cambios:
        partes.append(textos[{(True, False): "encender", (True, True): "encendido", (False, False): "apagar", (False, True): "apagado"}[cambios["encendido"], quedo]])
    for nombre in ("modo", "deseada", "ventilador", "dormir"):
        if nombre in cambios:
            clave = nombre if nombre == "deseada" else f"{nombre}_{cambios[nombre]}".lower()
            partes.append(textos[clave if partes or quedo else f"poner_{clave}"].format(n=cambios[nombre]))
    return " ".join(partes)


def cuando(t, ahora):
    """«hoy a las 01:00», «mañana a las 01:00» o «vie 25-12 a las 01:00»."""
    textos, momento = TEXTOS[IDIOMA.get()], local(t)
    dias = (momento.date() - local(ahora).date()).days
    return textos[{0: "hoy", 1: "manana"}.get(dias, "otro_dia")].format(
        hora=f"{momento:%H:%M}", dia=textos["dias"].split(",")[momento.weekday()], d=f"{momento:%d}", m=f"{momento:%m}")
