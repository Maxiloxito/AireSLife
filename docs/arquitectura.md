# Arquitectura

El motor habla con el aire por Wi-Fi, sin la nube, y las apps de Windows y de Android hablan con el motor. Si el PC está apagado, la de Android le habla directo al aire. «El aire de prueba» es un Master-G MGAC12PORWF, el único con que se ha probado.

## Por qué SmartLife no da seguridad

Tuya ejecuta una automatización dentro de la casa solo cuando los equipos cuelgan de una central (gateway) de Tuya. Este aire se conecta directo al Wi-Fi, sin central. A la 1:00, la orden sale desde los servidores de Tuya y cruza internet hasta la casa. Si justo entonces el aire o el internet están desconectados, el apagado no se ejecuta.

El registro de una semana apunta a otro problema: el aire obedeció todos los apagados programados, pero una noche no salió ninguno y nadie avisó ([detalle](dispositivo.md#lo-que-muestra-el-registro-de-tuya)). Por eso no basta con cumplir horarios: falta que el motor avise si el aire está encendido de noche y no hay un apagado programado.

## Decisiones

### 1. Hablarle al aire por el Wi-Fi de la casa

| | Por la nube de Tuya | Directo por Wi-Fi (elegido) |
|---|---|---|
| Si se corta internet | Deja de funcionar | Sigue funcionando, al menos por un rato |
| Límite de uso | Una consulta cada 100 segundos en el plan gratis | Ninguno de Tuya |
| Qué hay que mantener | Renovar la prueba gratis | La clave local, que solo cambia si se vuelve a emparejar |

**Comprobado el 24-12-2026.** El aire entrega su estado directo al PC. Con la conexión abierta contesta casi siempre al instante (25 ms), aunque la más lenta de 20 lecturas tardó 3,5 segundos. Abrir una conexión nueva toma entre 0,1 y 1,5 segundos. Por eso el motor la mantiene abierta y reintenta.

**Acepta tres conexiones a la vez** (comprobado el 24-12-2026 desde un PC), aunque lo documentado es una sola. Por eso pueden convivir el PC, el celular y SmartLife. El celular suelta la suya apenas deja de usarla.

**Una trampa de `tinytuya`.** Si queda una respuesta sin leer, `status()` la entrega como si fuera el estado actual, y sigue atrasada para siempre. Comprobado con el aire de prueba. Una noche eso podría hacer creer que ya está apagado, así que el motor bota lo viejo antes de preguntar.

También obedece: confirma cada orden en 0,2 a 1,1 segundos. No acepta todo lo que promete la ficha de Tuya ([qué sí y qué no](dispositivo.md#funciones)), así que el motor rechaza lo imposible antes de mandarlo.

Para encontrarlo en la red bastan su ID y su clave. El motor le habla a la vez a todas las direcciones de la casa, y se queda con el equipo de Tuya que entiende la clave. Comprobado el 24-12-2026: con una dirección equivocada, lo encontró en 3,1 segundos.

### 2. Un motor que no se apaga

Los horarios viven en el motor. Un celular sale de la casa, y Android pausa las apps para ahorrar batería. Pero un PC también se apaga, así que cada celular vinculado guarda una copia y los cumple [cuando el PC no está](#9-cuando-el-pc-no-está).

Mientras el PC está, solo el motor habla con el aire, y las apps hablan con el motor. Así hay un solo lugar que ordena, comprueba y anota.

| En `motor/` | Qué hace |
|---|---|
| `conexion.py` | Lee el aire, le da órdenes y lo encuentra en la red. Si el PC está en otra, como la de un café, la recorre una vez al día |
| `smartlife.py` | Le pide la clave del aire a la cuenta de SmartLife, con un código QR |
| `ajustes.py` | Qué se le puede pedir al aire, y cómo se dice en palabras |
| `horario.py` | Calcula cuándo toca cada automatización, con los cambios de hora de Chile, y aconseja [si harían partir muy seguido al aire](requisitos.md#ciclos-de-noche) |
| `motor.py` | Cada 5 segundos lee el aire, cumple lo pendiente y anota lo que pasa |
| `celulares.py` | Los celulares vinculados, y la entrada cifrada que usan |
| `textos.py` y `textos/` | Lo que dice el motor, en español y en inglés. La app de Android usa los mismos archivos |
| `mando.py` | Los comandos (`aire estado`, `aire programar`...) |
| `probar.py` | 31 pruebas con un aire simulado que se corta, no obedece, pierde órdenes o manda estados viejos, y con una cuenta y un celular simulados |

`instalar.ps1` copia el motor a `%USERPROFILE%\aire-motor`, fuera de OneDrive, y compila ahí la app. En esa carpeta quedan también las librerías (`venv\`), la clave del aire (`aire.json`), los horarios y el historial de los últimos 30 días (`motor.db`).

**Una trampa de `sqlite3`.** Python guarda cada consulta para volver a usarla, y si dos hilos hacen la misma a la vez se mezclan: faltan filas, o se cruzan. Con tres hilos leyendo sin parar salía mala 1 de cada 5 lecturas (comprobado el 24-12-2026), y con eso el motor podía no ver un horario. Por eso abre la base con `cached_statements=0`.

El motor escucha solo dentro del PC, y pide una contraseña interna. Inventa otra cada vez que parte, y la deja en `permiso-8765.txt` para la app y los comandos. Ese archivo lo pueden leer la cuenta de la persona y los administradores del PC, pero no las demás cuentas ni una página web. Sin ella, cualquier programa podía manejar el aire, vincularse como celular y llevarse la clave (comprobado y corregido el 26-12-2026). Un programa abierto con la misma cuenta todavía puede leerla, igual que `aire.json`.

Cuando se vincula un celular, el motor abre además una entrada en la red de la casa ([cómo se cuida](#8-la-app-de-android)).

### 3. Toda orden se comprueba

Así corre "apagar a la 1:00":

| Hora | Qué hace el motor |
|---|---|
| Desde las 00:50 | Si el aire no responde, avisa |
| 01:00 | Envía "apagar" y lee el estado del aire |
| Desde las 01:00 | Si sigue encendido, reintenta cada 5 segundos |
| 01:05 | Si no lo ha logrado, avisa y sigue intentando |
| 03:00 | Si no pudo, lo deja anotado como no cumplido y avisa |
| Al terminar | Guarda la hora, los intentos y el resultado |

Dentro de cada intento, la orden se repite cada 2 segundos por si se perdió en el camino. Los avisos se ven en las apps, y en la barra de tareas con un punto naranjo junto a la temperatura. El motor recuerda los que cerraste, así que no vuelven a salir en el PC ni en los celulares; en el historial quedan. Un celular vinculado además se despierta en cada horario y muestra como notificación los que haya.

### 4. Un enchufe que mide

El aire no informa su consumo ([comprobado](dispositivo.md#lo-que-no-ofrece-por-wi-fi)), así que se mide con un enchufe inteligente con medidor, puesto entre la pared y el aire. El motor lee los watts del enchufe y el modo del aire al mismo tiempo, y con eso sabe cuánto gasta en cada modo.

El enchufe también sirve de testigo. Si el aire dice "apagado" pero el enchufe marca 1300 W, el apagado falló.

Qué debe cumplir el enchufe:

- 16 A y 220 V. El aire llega a 8 A, y uno de 10 A quedaría con poco margen.
- Medidor de consumo. Muchos enchufes inteligentes no lo traen.
- Compatible con SmartLife o Tuya, para usar el mismo motor.
- Que calce con la clavija del aire, sin adaptadores ni alargadores.

**El enchufe solo mide.** No se usa para cortar la corriente, porque un corte de golpe con el compresor andando maltrata el equipo.

Por confirmar con el enchufe real: cada cuántos segundos actualiza los watts y en qué escala los entrega.

### 5. Tecnología

| Parte | Elección | Motivo |
|---|---|---|
| Motor | Python con la librería `tinytuya` | Es la única ya probada con este aire. La comparación está abajo |
| Conexión con SmartLife | `tuya-device-sharing-sdk`, de Tuya, y `segno` para dibujar el QR | Es la librería con que Home Assistant saca la clave |
| App del PC | C# con WPF | Se dibuja sobre la barra de tareas, y una página web no puede. Windows ya trae el compilador y lo necesario para correrla: no se instala nada y pesa 146 KB |
| App del celular | Java con los componentes de Android | Pesa 126 KB y se compila en unos 10 segundos con lo que trae Android Studio, sin Gradle ni librerías que bajar o actualizar |
| Datos | SQLite | Horarios, historial y consumo en un solo archivo |

**En qué lenguaje hacer el motor**

| Lenguaje | Librería | Versión 3.5, la de este aire | En contra |
|---|---|---|---|
| **Python (elegido)** | `tinytuya` 1.22.0 | Probada con este aire | Usa más memoria que Rust |
| TypeScript | `tuyapi` 7.7.2 | Está en su código, sin probar | Hasta la versión anterior acumulaba memoria con equipos 3.5 hasta caerse. Habría que pasar de Node 20, que ya no recibe soporte, a Node 24 |
| Rust | `rustuya` 0.4.7 | Está en su documentación, sin probar | Tiene un año, cambia seguido y es poco usada todavía |

Medido el 26-12-2026 en un PC con Windows 11: el motor completo usa a lo más 0,3 % de un núcleo y 26 MB de memoria ([detalle](#10-cuánto-gasta-la-app)). Rust usaría menos memoria, pero la cuenta de luz no cambiaría, porque lo que gasta es el equipo que queda encendido.

Rust tendría sentido si más adelante el motor se muda a un chip pequeño, como un ESP32. `rustuya` está pensada también para eso.

### 6. La app de la barra de tareas

| En `app/` | Qué hace |
|---|---|
| `Barra.cs` | Los dos números junto al reloj |
| `Tablero.xaml` y `Tablero.cs` | El panel que se abre al hacer clic: lo que se ve y lo que hace |
| `Escala.cs` | El termómetro, y el color de cada temperatura |
| `Opciones.cs` | Las opciones que se deslizan, y el movimiento de toda la app |
| `Motor.cs` | Le habla al motor, y lo echa a andar si no está funcionando |
| `Idioma.cs` | Los textos en inglés. El idioma es el de Windows, o el que se elija en Ajustes |
| `Programa.cs` | El arranque, con una sola app abierta a la vez |
| `probar.ps1` | Maneja la app completa contra el aire simulado, y revisa que no falte ningún texto en inglés: 53 comprobaciones |

- **El panel toma el color de la temperatura de la habitación**, de azul a los 16° a granate a los 32°. Cada número va a la altura de su grado, y la línea entre los dos es lo que falta.
- **Nada se muestra como hecho hasta que el aire lo confirma.** Mientras tanto, la marca queda hueca.
- **Un clic en otra parte cierra el panel,** salvo mientras se conecta un aire o se vincula un celular, para que el QR y el número sigan a la vista. Si la app se abre mientras usas otra ventana, Windows no la deja al frente ni le avisa de ese clic. Por eso, con el panel abierto, la app mira además los botones del mouse 20 veces por segundo.
- **Windows 11 no deja poner cosas propias en la barra.** Los números son una ventana chica encima, que se esconde con los videos y juegos a pantalla completa. En el PC de prueba empezaría a tapar botones con más de 18 en la barra, contando Inicio y Buscar.
- **Se mueve suave y gasta poco:** unos 60 cuadros por segundo o más (medido el 24-12-2026), y con el panel cerrado [casi nada](#10-cuánto-gasta-la-app).

### 7. Conectar el aire con un código QR

La clave se puede sacar de la página de Tuya para desarrolladores, pero son ocho pasos y otra cuenta. Con el QR son tres, desde SmartLife. A cambio, la app usa el permiso público de Home Assistant, y Tuya podría bloquearlo ([detalle](tuya.md#con-el-código-qr)). Por eso la clave también se puede escribir a mano.

- **Nada cambia hasta que funciona.** El motor busca el aire, comprueba que responde y que ordena sus datos como los espera, y recién ahí guarda la clave. Si algo falla, sigue con la conexión que tenía.
- **Las claves de la cuenta no salen del motor.** La app recibe solo los nombres de los aires. La del aire que elegiste la recibe además [cada celular que vincules](#9-cuando-el-pc-no-está).
- **Las librerías de Tuya se cargan solo al pedir el QR.** Si un día fallan, los horarios se cumplen igual.

### 8. La app de Android

Se ve y se porta como el panel de Windows. Le habla al motor, y si el PC no está, [directo al aire](#9-cuando-el-pc-no-está).

| En `celular/src/aire/` | Qué hace |
|---|---|
| `Principal.java` | Las páginas y lo que hacen |
| `Motor.java` | Decide si manda el PC o el celular, y cumple los horarios cuando le tocan |
| `Pc.java` | Se vincula con el PC y le habla, cifrado |
| `Tuya.java` | Le habla al aire, con el protocolo 3.5 |
| `Red.java` | Usa el Wi-Fi, y busca en él al PC y al aire |
| `Horario.java` | Lo mismo que `horario.py` |
| `Despertador.java` | Despierta al celular a la hora, y muestra las notificaciones |
| `Textos.java` | Arma las frases, con los textos del motor |
| `Escala.java`, `Opciones.java`, `Tonos.java` y `Suave.java` | El termómetro, las opciones que se deslizan, los colores y el movimiento |

En `celular/` están también lo que se ve (`res/`), `compilar.ps1`, que arma el APK, y `probar.py`, que maneja la app completa en un emulador, con el PC y sin él: 46 comprobaciones. Con `-Prueba`, `compilar.ps1` arma otra app, que habla solo con el aire simulado. Antes de armar cualquiera de las dos revisa que saquen las mismas cuentas que el motor.

- **Se vincula comparando un número, sin escribir claves.** El PC y el celular lo calculan con el certificado que vio cada uno, y la persona lo acepta en los dos lados. Si otro equipo de la red se metiera entre medio, los números no serían iguales.
- **Después se reconocen solos.** El celular recuerda la huella del certificado del PC, y el PC, el sello de la llave que le dio al celular. Todo va cifrado.
- **La entrada está cerrada si no se usa.** El motor la abre en la puerta 8767 cuando hay un celular vinculado o se está vinculando uno. Si quitas uno, la deja abierta hasta que se entere, por un mes a lo más. En qué redes deja entrar lo decide el firewall de Windows: conviene que sea solo en las privadas.
- **Nadie puede ahogar al motor desde la red.** Mientras no sabe quién le habla, lee a lo más 16 KB de cabeceras y 100 KB de datos, y acepta 20 conexiones por equipo y 60 en total. Sin esos topes, un equipo sin vincular lo hacía gastar 280 MB, o dejaba afuera al celular por 10 segundos (medido el 26-12-2026 contra un motor simulado).
- **La clave no pasa a un celular nuevo.** Al cambiar de teléfono, Android copia los datos de las apps aunque no permitan copias de seguridad. Con la 1.1, el nuevo manejaba el aire sin vincularse; desde la 1.2 hay que vincularlo (comprobado el 26-12-2026 en el emulador). Falta verlo entre dos teléfonos reales.
- **Un celular solo maneja el aire, los horarios y el historial.** Conectar otro aire, vincular celulares o detener el motor se hace en el PC.
- **Encuentra al PC y al aire aunque el router les cambie la dirección**, y usa el Wi-Fi aunque el celular prefiera sus datos.
- **No muestra datos viejos.** Tras 6 segundos sin noticias, borra la temperatura y dice qué pasa.

Comprobado el 24-12-2026 en el emulador, con Android 16 y contra el motor y el aire simulados: vincular y rechazar, dar órdenes, los horarios, el historial, el PC con otra dirección, apagado o suspendido, el celular sin Wi-Fi o con un Wi-Fi sin internet, letra grande y pantalla chica. Ese mismo día se usó en un celular real con el aire real, todavía sin lo que sigue. Falta con otras versiones de Android.

### 9. Cuando el PC no está

Al vincularse, el celular recibe del motor cómo hablarle al aire, y desde ahí le basta con el Wi-Fi de la casa. **El PC manda primero:** el celular le da menos de un segundo para contestar, y si no lo encuentra, o si el PC no logra hablar con el aire, sigue él. Cada 12 segundos mira si volvió.

| Qué hace falta | Cómo lo resuelve |
|---|---|
| Tener los horarios | Guarda una copia cada vez que ve al PC. El PC sabe quién la tiene al día y muestra a quién le falta |
| Despertar a la hora | Pone una alarma como la de un reloj despertador, que saca al celular del sueño profundo ([Android](https://developer.android.com/develop/background-work/services/alarms)). Otra, 10 minutos antes, avisa a tiempo si no encuentra el aire |
| Cumplir | Ordena, lee, reintenta y avisa con los mismos plazos que el motor. Insiste por un minuto y descansa de uno a cinco, así que un aviso puede salir uno o dos minutos más tarde |
| Que no lo hagan los dos | Si el PC contesta, el celular espera a que lo cumpla y no da la orden |
| Que el PC se entere | Al volver, el celular le cuenta lo que cumplió y lo que se cambió. Si los dos cambiaron el mismo horario, vale lo último |

Comprobado el 24-12-2026 en el emulador, con la pantalla apagada y ahorro de batería: una noche de dos encendidos y dos apagados se cumplió entera, entre 5 y 18 segundos después de cada hora, y el PC la anotó al volver. También cumplió uno de una sola vez, avisó antes de la hora, a los 5 minutos y al resolverse, y tras reiniciarse sus alarmas volvieron sin abrir la app. Fuera de la casa, con el PC a cargo, no dio falsas alarmas. Desde un PC, el mismo código leyó el aire real sin darle órdenes. El 25-12-2026 un celular real siguió solo con el aire real al suspenderse el PC, tras unos segundos. Esa noche cumplió solo cinco horarios con el aire real, con el PC suspendido: al primer intento, entre 4 y 5 segundos después de cada hora, y el PC los anotó al volver. **Falta con otras marcas de celular,** porque algunas no dejan despertar a las apps.

**Lo que conviene saber:**

- **Tiene que estar en la casa,** con batería y Wi-Fi. Si está afuera y el PC estaba a cargo, no avisa, porque no puede saber qué pasó.
- **Si se reinicia, sigue recién cuando alguien lo desbloquea.** Antes de eso Android no deja partir a las apps.
- **Con dos celulares y el PC apagado,** lo que se cambia en uno no llega al otro hasta que vuelva el PC.
- **Si el PC vuelve antes de 2 horas de un apagado que hizo el celular,** puede repetirlo, por si el celular no pudo. Se nota solo si alguien encendió el aire entre medio: lo vuelve a apagar, y el historial muestra la hora del PC y no la del celular (comprobado el 27-12-2026 con el aire simulado).
- **Un celular quitado en el PC** borra la clave la próxima vez que lo encuentra, si es dentro de un mes. Para anularla de inmediato hay que volver a agregar el aire en SmartLife, y conectarlo de nuevo en la app.

### 10. Cuánto gasta la app

Medido el 26-12-2026 con la app, el motor y el aire de verdad, en un notebook con Windows 11 y en un celular con Android 17. No es lo que gasta el aire: para eso hace falta [un enchufe](#4-un-enchufe-que-mide).

| | Procesador, de un núcleo | Memoria en uso |
|---|---|---|
| PC enchufado, panel cerrado | App 0,4 %, motor 0,07 % | App 16 MB, motor 6 MB |
| PC enchufado, panel abierto | App 2,8 %, motor 0,1 % | App 25 MB, motor 6 MB |
| PC con batería, panel cerrado | App 0,7 %, motor 0,2 % | App 57 MB, motor 26 MB |
| PC con batería, panel abierto | App 6,5 %, motor 0,3 % | App 58 MB, motor 26 MB |
| Celular, con la app abierta | 8,6 % | 105 MB |
| Celular, al salir de la app | 0,1 % | 31 MB |

- **De todo el procesador es mucho menos.** El PC tiene 12 núcleos lógicos y el celular 8: lo más que se vio fue 0,6 % en el PC y 1,1 % en el celular.
- **Con batería cuesta más,** porque ese PC baja el procesador a la mitad de su velocidad y todo demora más.
- **La memoria en uso depende de la que falte.** La app reserva unos 115 MB y el motor 30, siempre. Cuando otros programas la necesitan, Windows les deja solo la que están tocando: así estaba el PC al medirlo enchufado.
- **Abierta, la app del celular pregunta una vez por segundo. Cerrada, nunca.** Android la despierta [10 minutos antes y a la hora](#9-cuando-el-pc-no-está) de cada horario, y trabaja de 3 a 5 segundos.
- **En la batería casi no se nota.** En 12 horas y 23 minutos sin enchufar, Android le anotó 1,83 de los 3.425 mAh que gastó el celular. De eso, 1,43 fue la pantalla, en el minuto que estuvo abierta. El resto incluye tres despertadas.
- **Un descuido hacía gastar casi el triple a la app del PC.** La marca que señala el modo y el ventilador se volvía a animar cada segundo, aunque la elección no cambiara. Sin eso, con batería y el panel cerrado, bajó de 1,9 % a 0,7 % de un núcleo.

## Dónde corre el motor

| Opción | A favor | En contra |
|---|---|---|
| Un PC con Windows (hoy) | Casi siempre ya hay uno | Si se apaga, se suspende o se cierra la tapa, depende de un celular vinculado |
| **Raspberry Pi o mini PC (recomendado)** | Gasta poco y puede quedar encendido siempre | Hay que comprarlo, y falta probar el motor ahí |
| Celular Android viejo, enchufado en la casa | Gratis si tienes uno guardado, y ya se puede: basta con vincularlo | Algunas marcas cierran las apps, y tras un corte de luz largo hay que desbloquearlo |

Lo razonable es partir con un PC y un celular vinculado, y mudar el motor cuando funcione.

## Alternativas

- **Home Assistant.** Es un programa gratis que ya controla equipos Tuya por Wi-Fi, con automatizaciones y consumo. Es el camino más corto si importa más el resultado que tener una app propia. También necesita un equipo siempre encendido.
- **Solo la nube de Tuya.** Evita tener un motor en la casa, pero mantiene la dependencia que se quiere eliminar. No hace falta, porque el aire acepta control directo.
- **Cambiar la placa Wi-Fi del aire.** La etiqueta muestra que está separada y va con 4 cables al conector J4. En teoría se podría poner una propia y sacar a Tuya del todo. Obliga a abrir un equipo de 220 V que puede estar en garantía, así que es el último recurso.

## Riesgos

| Riesgo | Qué se hace |
|---|---|
| Deja de responder tras mucho rato sin internet | Ocurre con muchos equipos Tuya. Falta probarlo con este |
| El motor se cae | La app lo vuelve a echar a andar, y al volver cumple lo que quedó pendiente (comprobado matándolo de golpe) |
| Faltan a la vez el PC y el celular | Nadie cumple el horario. Una automatización de SmartLife puede quedar de respaldo: apagar dos veces no molesta |
| Cambia la clave local | Volver a conectar el aire, desde los ajustes de la app |
| Android pone trabas a las apps de fuera de su tienda | Desde 2027 exigirá de a poco que el autor esté verificado. Sin eso, quien la instale tendrá que activar una opción y esperar un día, una sola vez |
| Tuya bloquea la conexión con QR | El aire ya conectado sigue igual. Para otro, se escribe la clave a mano ([pasos](tuya.md#a-mano-con-la-página-de-tuya)) |

## Probar los cambios

Las pruebas usan un aire simulado y no tocan el de verdad. La segunda maneja la app instalada, así que antes hay que ejecutar `instalar.ps1`. No dependen del tamaño de la pantalla, porque buscan cada botón por su nombre, pero hasta ahora se han corrido en un solo PC, con Windows 11, y en un emulador.

```powershell
~\aire-motor\venv\Scripts\python -X utf8 motor\probar.py
```

```powershell
powershell -ExecutionPolicy Bypass -File app\probar.ps1
```

La de Android demora unos cinco minutos y necesita encendido un emulador de Android Studio con Android 13 o más nuevo. Se arma una app aparte, «Aire de prueba», que no se conecta con el motor ni con el aire de verdad:

```powershell
powershell -ExecutionPolicy Bypass -File celular\compilar.ps1 -Prueba
```

```powershell
~\aire-motor\venv\Scripts\python -X utf8 celular\probar.py
```

## Fuentes

- [Cuándo una automatización corre en la casa](https://developer.tuya.com/en/docs/iot-device-dev/tuyaos-gateway-local-linkage?id=Kc5xcmw9dasl6), [qué pasa con un horario en la nube si el equipo está desconectado](https://support.tuya.com/en/help/_detail/Kcb6leo7nedr0) y [qué pasa con una automatización sin red](https://support.tuya.com/en/help/_detail/K9d1qtjo1etxf), de Tuya.
- [Datos que entrega un enchufe con medidor](https://developer.tuya.com/en/docs/iot/switch-socket-and-power-strip?id=K9gf7o5prgf7s), de Tuya.
- [tuyapi](https://www.npmjs.com/package/tuyapi) 7.7.2 y [tinytuya](https://pypi.org/project/tinytuya/) 1.22.0, versiones de diciembre de 2026.
- [Falla de memoria de tuyapi con equipos 3.5](https://github.com/codetheweb/tuyapi/issues/713), cerrada el 20-12-2026.
- [rustuya](https://github.com/3735943886/rustuya), revisada el 24-12-2026.
- [tuya-local](https://github.com/make-all/tuya-local), sobre los equipos que dejan de responder sin internet.
- [Soporte de Node.js](https://endoflife.date/nodejs).
- [Alarmas](https://developer.android.com/develop/background-work/services/alarms) y [arranque antes de desbloquear](https://developer.android.com/privacy-and-security/direct-boot), de Android, revisadas el 24-12-2026.
- [Verificación de desarrolladores de Android](https://developer.android.com/developer-verification/guides) y [sus preguntas frecuentes](https://developer.android.com/developer-verification/guides/faq), revisadas el 24-12-2026.
