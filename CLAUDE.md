# Contexto para Claude

App que reemplaza a SmartLife para controlar un aire acondicionado portátil con Wi-Fi de Tuya, el Master-G MGAC12PORWF. Lee `README.md`; antes de proponer código, lee también `docs/arquitectura.md` y `docs/plan.md`.

## Cómo trabajar

- Responde en español y en lenguaje simple.
- La prioridad es que las automatizaciones se cumplan y que se note. Entre una función más y más seguridad, gana la seguridad.
- Distingue lo comprobado con un aire real de lo que solo dice la documentación. Cuando compruebes algo, actualiza el documento que corresponda y `docs/plan.md`.
- Después de cada cambio, corre `motor/probar.py`. Si toca la app de Windows, instálala y corre `app/probar.ps1`. Si toca la de Android, corre `celular/compilar.ps1 -Prueba` y `celular/probar.py`, con un emulador encendido. Usan un aire simulado, que parte sin conectar.

## Cómo está hecha

- Un motor en Python con `tinytuya` (`motor/`), que habla con el aire por Wi-Fi y con el protocolo 3.5. La lógica va ahí, y las apps hablan con él.
- La app y los comandos le muestran al motor una contraseña interna, que cambia cada vez que parte (`permiso-8765.txt`, junto a `aire.json`). Lo que le hable al motor tiene que mandarla.
- Si el PC está apagado, la app de Android le habla directo al aire y cumple los horarios. Por eso `celular/src/aire/Motor.java` y `Horario.java` repiten lo que hacen `motor.py` y `horario.py`: un cambio de lógica o de plazos va en los dos lados.
- La app de la barra de tareas es de C# con WPF (`app/`). Se compila con el `csc.exe` que trae Windows, que solo entiende C# 5: sin `?.`, `$""` ni `=>` en miembros.
- La app de Android es de Java, sin librerías ni Gradle (`celular/`), y funciona desde Android 8. Le habla al motor por el Wi-Fi, cifrado, y se vincula comparando un número (`motor/celulares.py`).
- Las dos apps se ven y se portan igual: un cambio en una casi siempre va también en la otra.
- Todo va en español y en inglés: el motor en `motor/textos/`, que Android también usa; Windows en `app/Idioma.cs`, y Android en `celular/res/values*/textos.xml`.
- `instalar.ps1` instala el motor y la app de Windows en `%USERPROFILE%\aire-motor`.
- La app de Android se descarga de Releases, firmada con la llave del autor (`celular/compilar.ps1 -Publicar`). Cada versión nueva sube `versionCode` y `versionName` en `celular/AndroidManifest.xml`.
- La guía está en dos idiomas, `README.md` y `README.en.md`, con sus fotos en `docs/` y `docs/en/`: un cambio en una va en la otra.
- La nube de Tuya se usa solo para conseguir la clave local del aire, con un código QR (`motor/smartlife.py`) o a mano (`docs/tuya.md`).
- El aire no informa su consumo: se mediría con un enchufe inteligente con medidor.

## Reglas

- Nada privado en el código, los documentos, los commits, los registros ni los servicios externos: ID, MAC, IP, red, número de serie, claves y horarios de una casa.
- La clave local vive en `%USERPROFILE%\aire-motor\aire.json` y en los celulares vinculados. No mostrarla ni copiarla a otra parte.
- Un celular vinculado solo maneja el aire, los horarios y el historial. Conectar otro aire, vincular celulares y detener el motor se hace en el PC.
- Los errores de la librería de Tuya pueden traer el acceso a la cuenta: no mostrarlos ni anotarlos.
- Las fotos de `docs/` se hacen con el aire y la cuenta simulados, nunca capturando el escritorio.
- Leer el aire solo con `Aire.leer()`, de `conexion.py`. `status()` de `tinytuya` puede entregar un estado viejo como si fuera el actual.
- Después de cada orden, leer el estado del aire. Enviar no es cumplir.
- Si el PC está a cargo, el celular no le da órdenes al aire: un solo lugar ordena y anota.
- No eliminar ni volver a emparejar el aire en SmartLife: cambia la clave local.
- Un enchufe medidor solo mide. Nunca cortar con él la corriente del aire.
- Las horas son las del equipo que cumple los horarios.
