"""Prueba la app de Android completa contra un aire y un PC simulados: la maneja como un lector de pantalla y comprueba qué
recibió el aire. Solo usa el emulador, y le cambia la hora un rato: no toca un celular conectado, la app de verdad ni el aire real.

Con un emulador de Android Studio encendido, de Android 13 o más nuevo:
  .\\celular\\compilar.ps1 -Prueba
  ~\\aire-motor\\venv\\Scripts\\python .\\celular\\probar.py

Demora unos cinco minutos. Para correr solo una de sus partes, agrega con_pc o sin_pc.
"""
import ctypes
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path

MOTOR = Path(__file__).parent.parent / "motor"
sys.path.insert(0, str(MOTOR))
sys.dont_write_bytecode = True
import conexion

ADB = Path(os.environ.get("ANDROID_HOME") or Path(os.environ["LOCALAPPDATA"], "Android/Sdk"), "platform-tools/adb.exe")
# Solo un emulador: con -e, adb también elige un celular conectado por Wi-Fi, y estas pruebas cambian la hora y borran datos.
EMULADOR = next(iter(re.findall(r"emulator-\d+", subprocess.run([ADB, "devices"], capture_output=True, text=True).stdout)), "emulator-5554")
APK = next((a for a in sys.argv[1:] if a.endswith(".apk")), Path.home() / "aire-celular/aire-prueba.apk")
APP = "io.github.maxiloxito.aire.prueba"
CLAVE = "0123456789abcdef"
PERMISO = Path.home() / "aire-motor/permiso-8766.txt"  # la contraseña interna del motor simulado
conexion.PUERTO = 6669  # la del aire simulado
vista = {}  # lo que había en la pantalla la última vez que se miró


def pedir(ruta, **cuerpo):
    """Hace la parte del PC."""
    datos = None if ruta in ("/estado", "/historial") else json.dumps(cuerpo).encode()
    cabeceras = {"Content-Type": "application/json", "Authorization": f"Bearer {PERMISO.read_text()}"}
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8766" + ruta, datos, cabeceras), timeout=20))
    except urllib.error.HTTPError as e:
        raise AssertionError(json.load(e)["error"])


def adb(*orden):
    return subprocess.run([ADB, "-s", EMULADOR, *orden], capture_output=True, check=True).stdout.decode("utf-8", "replace")


def mirar():
    """Lee la pantalla como la recibe un lector de pantalla. Demora unos tres segundos."""
    texto = adb("exec-out", "uiautomator dump --compressed /sdcard/aire.xml > /dev/null; cat /sdcard/aire.xml; rm /sdcard/aire.xml")
    vista.clear()
    for n in ET.fromstring(texto).iter("node"):
        vista.update({nombre: n for nombre in (n.get("text"), n.get("content-desc")) if nombre})
    return vista


def lugar(nombre):
    if nombre not in vista:
        assert nombre in mirar(), f"no está «{nombre}» entre {list(vista)}"
    return list(map(int, re.findall(r"\d+", vista[nombre].get("bounds"))))


def tocar(*nombres):
    for nombre in nombres:
        izquierda, arriba, derecha, abajo = lugar(nombre)
        adb("shell", f"input tap {(izquierda + derecha) // 2} {(arriba + abajo) // 2}")


def esperar(que, condicion, segundos=10):
    fin, valor = time.monotonic() + segundos, None
    while not valor and time.monotonic() < fin:
        try:
            valor = condicion()
        except (OSError, ET.ParseError):  # todavía no parte, o la pantalla se estaba moviendo
            pass
        time.sleep(0.1)
    if not valor:
        sys.exit(f"MAL   {que}. En la pantalla: {list(mirar())}")
    print("BIEN ", que, flush=True)
    return valor


def aire(**datos):
    """Si el aire está así. Se lo pregunta directo, sin pasar por el PC."""
    conectado = conexion.Aire({"id": "aire1", "ip": "127.0.0.1", "clave": CLAVE, "version": 3.5})
    estado = conectado.leer()
    conectado.d.close()
    return bool(estado) and estado.items() >= datos.items()


def horario(*datos):
    return [(h["que"], h["hora"], h["dias"], bool(h["activa"])) for h in pedir("/estado")["automatizaciones"]] == list(datos)


def iniciar(*modo):
    """Echa a andar una parte de la casa: «aire», o «demo» y su carpeta para el PC."""
    # En Windows, el python.exe de un entorno virtual solo lanza a otro. Aquí hace falta el de verdad, para poder congelarlo
    orden = [sys._base_executable, "-B", "-X", "utf8", "probar.py", *modo]
    entorno = os.environ | {"AIRE_PUERTO": "8766", "__PYVENV_LAUNCHER__": sys.executable}
    PERMISO.unlink(missing_ok=True)  # la de la vez anterior ya no sirve
    andando.append(subprocess.Popen(orden, cwd=MOTOR, env=entorno, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True))
    return andando[-1]


def simular(que):
    """Le pasa algo al aire."""
    andando[0].stdin.write(que + "\n")
    andando[0].stdin.flush()


def poner_hora(hora=None, dias=1):
    """En el emulador, de aquí a unos días. Sin una hora, vuelve a la de este PC."""
    momento = datetime.fromisoformat(f"{date.today() + timedelta(dias)} {hora}") if hora else datetime.now()
    adb("shell", f"settings put global auto_time 0; cmd alarm set-time {int(momento.timestamp() * 1000)}")


def abrir(antes=""):
    adb("shell", f"{antes} input keyevent 224; wm dismiss-keyguard; am start -W -n {APP}/aire.Principal")


def pagina_del_pc(cerrada):
    """Mientras está abierta, la app del PC pregunta cada segundo. Si deja de hacerlo, el motor no espera más al celular."""
    while not cerrada.wait(1):
        pedir("/celulares")


def numero_a_la_vista():
    pide = pedir("/celulares")["pide"]
    return pide and pide["numero"] in mirar() and pide["numero"]


def congelar(segundos):
    """El PC deja de contestar un momento, como cuando tropieza el Wi-Fi."""
    pc, windows = int(andando[-1]._handle), ctypes.windll.ntdll
    windows.NtSuspendProcess(pc)
    time.sleep(segundos)
    windows.NtResumeProcess(pc)


def vincular():
    esperar("el motor simulado parte", lambda: not pedir("/estado")["conectado"])
    pedir("/conectar", id="aire1", clave=CLAVE)
    poner_hora()
    adb("install", "-r", APK)
    abrir(f"pm clear {APP}; pm grant {APP} android.permission.POST_NOTIFICATIONS; cmd locale set-app-locales {APP} --user 0 --locales es;")

    cerrada = threading.Event()
    threading.Thread(target=pagina_del_pc, args=(cerrada,), daemon=True).start()
    esperar("la app encuentra sola al PC", lambda: pedir("/celulares")["pide"], 40)
    numero = esperar("los dos muestran el mismo número", numero_a_la_vista, 20)
    congelar(5)
    esperar("un tropiezo de la red no lo cambia", lambda: numero_a_la_vista() == numero)
    tocar("Es el mismo número")
    pedir("/aceptar", numero=numero)
    cerrada.set()
    esperar("vinculada, muestra el estado del aire", lambda: "Encendido en frío" in mirar())


def con_pc():
    vincular()
    tocar("Subir un grado", "Subir un grado")
    esperar("dos toques seguidos", lambda: aire(deseada=23))
    esperar("se juntan en una orden", lambda: [h["texto"] for h in pedir("/historial") if h["tipo"] == "orden"] == ["El aire quedó a 23 °C, por orden tuya."])
    izquierda, arriba, derecha, abajo = lugar(next(n for n in vista if n.startswith("Temperatura pedida")))
    x, medio = izquierda + (derecha - izquierda) // 4, (arriba + abajo) // 2
    adb("shell", f"input swipe {x} {medio} {x} {abajo - 20} 400")
    esperar("arrastrar hacia abajo, hasta el mínimo", lambda: aire(deseada=16) or adb("shell", f"input swipe {x} {medio} {x} {abajo - 20} 400"))
    tocar("Alto"), esperar("ventilador alto", lambda: aire(ventilador="high"))
    tocar("Dormir"), esperar("dormir, que baja el ventilador", lambda: aire(dormir=True, ventilador="low"))
    tocar("Calor"), esperar("calor, con la temperatura que recordaba", lambda: aire(modo="heat", deseada=23))
    tocar("Ventilar"), esperar("ventilar", lambda: aire(modo="fan"))
    esperar("que no usa temperatura", lambda: mirar()["Subir un grado"].get("enabled") == "false")
    tocar("Frío"), esperar("frío", lambda: aire(modo="cool"))
    tocar("Apagar"), esperar("apagar", lambda: aire(encendido=False))
    esperar("la app lo muestra", lambda: "Apagado" in mirar())
    tocar("Encender"), esperar("encender", lambda: aire(encendido=True))

    tocar("Nada programado", "Agregar", "Guardar")
    esperar("horario nuevo: apagar todos los días a la 01:00", lambda: horario(("apagar", "01:00", "0123456", True)))
    mirar(), tocar("01:00 Apagar. Todos los días")
    mirar(), tocar("Encender")
    mirar(), tocar("Calor", "Un grado más", "02", "Lunes", "Martes", "Miércoles", "Jueves", "Domingo", "Guardar")  # el 02 es la hora de más abajo
    esperar("cambiarlo: encender en calor, viernes y sábado", lambda: horario(("encender en calor a 23 °C", "02:00", "45", True)))
    mirar(), tocar("Activar Encender en calor a 23° a las 02:00")
    esperar("pausarlo", lambda: horario(("encender en calor a 23 °C", "02:00", "45", False)))
    mirar(), tocar("02:00 Encender en calor a 23°. En pausa")
    mirar(), tocar("Borrar"), esperar("borrarlo", lambda: horario())
    adb("shell", "input keyevent 4")
    mirar(), tocar("Historial")
    esperar("el historial cuenta lo que pasó", lambda: "El aire quedó encendido, por orden tuya." in mirar())
    adb("shell", "input keyevent 4")

    simular("15 2"), esperar("una falla del aire se avisa", lambda: any("marca una falla" in n for n in mirar()))
    tocar("Entendido"), esperar("el aviso se puede cerrar", lambda: "Entendido" not in mirar())
    esperar("y queda cerrado también en el PC", lambda: not pedir("/estado")["avisos"])
    simular("responde false"), esperar("se nota si el aire no responde", lambda: "El aire no responde" in mirar(), 30)
    simular("responde true"), esperar("y cuando vuelve", lambda: "Encendido en frío" in mirar(), 20)
    tocar("Nada programado", "Agregar"), lugar("Guardar")
    adb("shell", "svc wifi disable; for i in $(seq 50); do ip -4 addr show wlan0 | grep -q inet || break; sleep 0.2; done")  # demora en cortarse
    tocar("Guardar"), esperar("sin Wi-Fi, dice que el horario no se guardó", lambda: "No se pudo guardar: no encuentro el aire ni tu PC." in mirar(), 20)
    adb("shell", "input keyevent 4; sleep 0.5; input keyevent 4")
    esperar("sin Wi-Fi lo explica, y no muestra datos viejos", lambda: "Conéctate al Wi-Fi de tu casa" in mirar() and not any(n.startswith("Temperatura pedida") for n in vista), 20)
    adb("shell", "svc wifi enable")
    esperar("y cuando vuelve, sigue sola", lambda: "Encendido en frío" in mirar() and horario(), 40)
    adb("shell", f"cmd locale set-app-locales {APP} --user 0 --locales en")
    esperar("en inglés", lambda: "On in cool mode" in mirar())
    tocar("History"), esperar("también lo que dice el PC", lambda: "The AC is now on, as you asked." in mirar())
    adb("shell", "input keyevent 3"), time.sleep(2), pedir("/quitar", id=1), time.sleep(8)  # más de una vuelta del motor sin que el celular pregunte
    abrir(), esperar("si lo quitan en el PC mientras no mira, al abrirla se entera y olvida el aire", lambda: "Link your phone with the PC" in mirar(), 20)


def sin_pc():
    vincular()
    pedir("/programar", cambios={"encendido": True, "modo": "cool", "deseada": 22}, hora="02:00", dias="0123456")
    pedir("/programar", cambios={"encendido": False}, hora="03:00", dias="0123456")
    esperar("el celular guarda los horarios del PC", lambda: pedir("/estado")["atrasados"] == [])
    andando.pop().kill()
    esperar("si el PC se apaga, sigue solo", lambda: "Respondió recién, sin tu PC" in mirar(), 30)
    tocar("Apagar"), esperar("apagar sin el PC", lambda: aire(encendido=False))
    esperar("la app lo muestra", lambda: "Apagado" in mirar())
    tocar("Encender"), esperar("encender sin el PC", lambda: aire(encendido=True))
    tocar("Encender en frío a 22°", "Agregar", "Guardar")
    esperar("horario nuevo sin el PC", lambda: "01:00 Apagar. Todos los días" in mirar())

    adb("shell", "input keyevent 3; input keyevent 223")
    for hora, encendido in (("00:59:58", False), ("01:59:58", True), ("02:59:58", False)):  # al cambiar la hora despierta: la del horario le llega mientras trabaja
        poner_hora(hora)
        esperar(f"noche por turnos, con la pantalla apagada: {'enciende' if encendido else 'apaga'}", lambda: aire(encendido=encendido), 40)
    poner_hora("02:05", dias=2), esperar("si despierta tarde, hace lo atrasado en orden", lambda: aire(encendido=True), 40)
    simular("responde false"), poner_hora("06:00", dias=2)
    esperar("si no pudo, lo notifica", lambda: "No se pudo apagar, programado para hoy a las 03:00" in adb("shell", "dumpsys notification --noredact"), 40)

    simular("responde true"), poner_hora(), iniciar("demo", carpeta), abrir()
    esperar("cuando vuelve el PC, recibe el horario nuevo", lambda: [h["hora"] for h in pedir("/estado")["automatizaciones"]] == ["01:00", "02:00", "03:00"], 30)
    esperar("y lo que cumplió el celular", lambda: sum("Lo hizo tu celular." in h["texto"] for h in pedir("/historial")) == 4)


if __name__ == "__main__":
    for parte in [p for p in (con_pc, sin_pc) if p.__name__ in sys.argv] or (con_pc, sin_pc):
        andando = []
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as carpeta:
            try:
                iniciar("aire"), iniciar("demo", carpeta)
                parte()
            finally:
                for proceso in andando:
                    proceso.kill(), proceso.wait()
                PERMISO.unlink(missing_ok=True)
                poner_hora()
                adb("shell", f"pm clear {APP}; svc wifi enable; settings put global auto_time 1")  # si algo quedó pendiente, lo cumpliría en la próxima
