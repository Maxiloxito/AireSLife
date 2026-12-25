"""Qué se le puede pedir al aire. Los valores se comprobaron con el equipo real."""
from textos import decir

MODOS = ("cool", "heat", "dry", "fan")
VALORES = {  # Tuya también lista el modo automático, el ventilador medio y la oscilación, pero este aire los rechaza
    "encendido": (True, False),
    "modo": MODOS,
    "deseada": tuple(range(16, 32)),
    "ventilador": ("low", "high"),
    "dormir": (True, False),
}


def conocido(estado):
    """Si el aire ordena sus datos como los espera la app. Otro modelo podría entender cualquier otra cosa."""
    return [type(v) for v in estado.values()] == [bool, int, int, str, str, bool, int] and estado["modo"] in (*MODOS, "auto")


def revisar(cambios):
    """Rechaza lo que el aire nunca cumpliría, antes de mandárselo o de programarlo."""
    if not isinstance(cambios, dict) or not cambios:
        raise ValueError(decir("falta_que"))
    for nombre, valor in cambios.items():
        # El tipo también cuenta: para Python 1 es igual a True, pero para el aire no.
        if not any(valor == v and type(valor) is type(v) for v in VALORES.get(nombre, ())):
            raise ValueError(decir("no_acepta", nombre=nombre, valor=valor))
    pide = cambios.get
    if pide("encendido") is False and len(cambios) > 1:
        raise ValueError(decir("apagar_solo"))
    if pide("modo") == "fan" and ("deseada" in cambios or pide("dormir")):
        raise ValueError(decir("fan_sin_grados"))
    if pide("ventilador") == "high" and (pide("dormir") or pide("modo") == "dry"):
        raise ValueError(decir("solo_bajo"))
