"""Cuándo toca cada automatización. Los momentos son segundos UTC; las horas, las del equipo donde corre."""
from datetime import date, datetime, time, timedelta

MINIMO = 10 * 60  # segundos que conviene dejarlo andar, y también descansar: ver «Ciclos de noche» en docs/requisitos.md
MUCHOS = 6  # encendidos en un día

local = datetime.fromtimestamp


def ocurrencias(auto, desde, hasta):
    """Momentos en que toca la automatización, después de `desde` y hasta `hasta`."""
    if auto["fecha"]:
        dias = [date.fromisoformat(auto["fecha"])]
    else:
        primero = local(desde).date()
        dias = [primero + timedelta(n) for n in range((local(hasta).date() - primero).days + 1)]
        dias = [d for d in dias if str(d.weekday()) in auto["dias"]]
    hora = time.fromisoformat(auto["hora"])
    momentos = [int(datetime.combine(d, hora).timestamp()) for d in dias]
    return [t for t in momentos if desde < t <= hasta]


def proxima(auto, ahora):
    return next(iter(ocurrencias(auto, ahora, ahora + 8 * 86400)), None)


def consejo(autos, ahora):
    """Si los horarios lo harían partir muy seguido, el nombre del consejo y sus datos. Solo recomienda: igual se cumplen."""
    momentos = sorted((t, a["cambios"]["encendido"]) for a in autos if a["activa"] and "encendido" in a["cambios"]
                      for t in ocurrencias(a, ahora, ahora + 8 * 86400))
    encendidos, antes, estaba = [], 0, None
    for t, enciende in momentos:
        if enciende == estaba:
            continue  # ya estaba así: no parte de nuevo
        if t - antes < MINIMO:
            return "descansa_poco" if enciende else "anda_poco", {"hora": f"{local(t):%H:%M}"}
        if enciende:
            encendidos.append(t)
        antes, estaba = t, enciende
    veces = max((sum(t <= otro < t + 86400 for otro in encendidos) for t in encendidos), default=0)
    return ("enciende_mucho", {"veces": veces}) if veces >= MUCHOS else None
