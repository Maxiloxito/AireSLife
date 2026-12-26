# AireSLife

**Español** | [English](README.en.md)

Una app para reemplazar SmartLife. Controla un aire acondicionado portátil con Wi-Fi de Tuya desde la barra de tareas de Windows y desde un celular Android, directo por la red de la casa y sin pasar por la nube. Está hecha para el Master-G MGAC12PORWF, en español y en inglés.

![El panel principal, los horarios y un horario nuevo. Abajo, lo que se ve en la barra de tareas](docs/app.png)

El problema: SmartLife va lenta, sus funciones se quedan cortas y sus automatizaciones no dan seguridad. Programas "apagar a la 1:00" y no sabes si se va a cumplir ni si se cumplió. Al menos así me pasaba a mí.

## Qué hace

- **Muestra dos temperaturas junto al reloj:** la de la habitación y la que pediste.
- **Al hacer clic abre el panel** para encender, cambiar la temperatura y el modo, elegir el ventilador y dormir. Un cambio se muestra como hecho solo cuando el aire lo confirma.
- **Cumple horarios y lo comprueba.** Apaga, enciende o cambia la temperatura todos los días, algunos o una sola vez. Si el aire no obedece, insiste y avisa.
- **Aconseja si los horarios lo harían partir muy seguido,** porque eso gasta el compresor.
- **Guarda un historial** de lo que se cumplió y lo que no.

**Si algo falla, se nota.** Aquí el aire estaba desconectado a la hora de apagarlo: la app avisó, siguió intentando y lo apagó cuando volvió.

![El aviso de que no pudo apagar el aire, y el historial de esa noche](docs/avisos.png)

**El color sigue la temperatura de la habitación,** de azul con frío a granate con calor.

![El panel a 17, 23, 26 y 32 grados](docs/colores.png)

**En el celular es lo mismo, también con el PC apagado.** La app de Android se vincula con el PC una sola vez. Después le habla directo al aire si el PC no está, y cumple los horarios por él. Funciona dentro de la casa.

![La app de Android con el PC apagado: el panel, los horarios y un horario nuevo](docs/celular.png)

**Lo que falta probar.** La app de Android ya se usó en un celular real, con el PC y sin él, y cumplió los horarios de una noche con el PC suspendido. Falta verla en otros celulares, probar la conexión con una cuenta real de SmartLife, saber qué pasa con internet cortado y medir cuánta luz usa el aire. El detalle está en el [plan](docs/plan.md).

## Cómo funciona

![El motor, en el PC, le ordena al aire y comprueba que cumpla. La app de Android le pide las cosas al motor y, si el PC está apagado, le habla directo al aire y cumple los horarios. SmartLife se usa una sola vez, para sacar la clave del aire](docs/funciona.svg)

El **motor** es un programa sin ventana que guarda los horarios, le da las órdenes al aire y comprueba que se cumplan. Al abrir la app del PC parte el motor, y si la cierras los horarios se siguen cumpliendo.

**Quién cumple los horarios:**

| | Con un celular vinculado | Solo con el PC |
|---|---|---|
| El PC está encendido | El PC | El PC |
| El PC está apagado, suspendido o con la tapa cerrada | El celular, si está en la casa y con batería | Nadie |

Las razones y las alternativas están en [docs/arquitectura.md](docs/arquitectura.md).

## Cuánto gasta la app

Muy poco. Medido el 26-12-2026 con el aire de verdad, en un notebook con Windows 11 y en un celular con Android 17:

| | De todo el procesador | Memoria |
|---|---|---|
| PC, con el panel cerrado | 0,04 % (0,07 % sin enchufar) | 83 MB |
| PC, con el panel abierto | 0,2 % (0,6 % sin enchufar) | 84 MB |
| Celular, con la app abierta | 1,1 % | 105 MB |
| Celular, con la app cerrada | 0 % | 31 MB, hasta que Android la cierra |

En el celular la app no queda funcionando: despierta dos veces por horario, unos segundos, y se vuelve a dormir. En 12 horas de uso normal gastó 1,8 mAh, el 0,05 % de lo que usó el teléfono.

Esto es lo que gasta la app, no el aire: él no informa cuánta luz usa. El detalle está en [docs/arquitectura.md](docs/arquitectura.md#10-cuánto-gasta-la-app).

## Instalar

Hace falta:

- Windows 10 u 11 y [Python](https://www.python.org/downloads/) 3.10 o más nuevo. Solo se ha probado con Windows 11 y Python 3.13. Mantén Python al día: es el que cifra lo que hablan el celular y el PC.
- El aire agregado en SmartLife, y el PC conectado al mismo router que el aire.

1. Descarga esta carpeta con **Code** y **Download ZIP**, descomprímela, abre PowerShell en ella y ejecuta:

   ```powershell
   powershell -ExecutionPolicy Bypass -File instalar.ps1
   ```

   Instala el motor en `%USERPROFILE%\aire-motor`, compila la app con lo que ya trae Windows y la deja en el menú Inicio, con el nombre **Aire**. Para actualizar, se ejecuta de nuevo: conserva los horarios, el historial y la conexión con el aire.

2. La app se abre y te pide conectar tu aire: escribes tu código de usuario de SmartLife, escaneas un código QR con SmartLife y eliges tu aire.

   ![Los tres pasos para conectar el aire: el código de usuario, el código QR y elegir el aire](docs/conectar.png)

   Al confirmar, SmartLife puede nombrar a Home Assistant y no a esta app. El porqué, y cómo hacerlo sin el QR, está en [docs/tuya.md](docs/tuya.md).

Por ahora la app conoce un solo modelo, el Master-G MGAC12PORWF. Si el tuyo ordena sus datos de otra forma, te lo dice y no se conecta. Los de este están en [docs/dispositivo.md](docs/dispositivo.md), y se cambian en `motor/conexion.py` y `motor/ajustes.py`.

Para que parta con Windows, activa **Abrir al iniciar Windows** en sus ajustes. Ahí mismo se cambia el idioma: parte con el de Windows. Para quitarla, desactívalo, usa **Detener todo** y borra el acceso del menú Inicio y la carpeta `%USERPROFILE%\aire-motor`, que tiene la clave.

### En el celular

Hace falta Android 8 o más nuevo, y la app del PC ya conectada con tu aire.

1. En el celular, descarga **[aire.apk](../../releases/latest/download/aire.apk)** y ábrelo. Android te pide permiso para instalarlo, porque no viene de su tienda. Para actualizar, se hace lo mismo.
2. En el PC, revisa en la configuración de Windows que el Wi-Fi de tu casa sea una **red privada**. Así la entrada para el celular se abre en tu casa, y no en la red de un café. Después abre los ajustes de la app y elige **Usar desde el celular**. Si Windows pregunta por Python, permítelo solo en redes privadas.
3. Abre Aire en el celular, con el mismo Wi-Fi que el PC. Los dos muestran un número: si es el mismo, acéptalo en los dos. Es una sola vez, y ya puedes apagar el PC. Con la app abierta, el celular puede demorar unos 10 segundos o más en seguir solo.

Si no encuentra el PC, busca «firewall» en el menú Inicio, abre la lista de aplicaciones permitidas y revisa que Python lo esté en las redes privadas.

**Para que cumpla los horarios con el PC apagado:**

- Deja el celular en la casa, con batería y Wi-Fi. Acepta las notificaciones: por ahí avisa si algo falla.
- Antes de apagar el PC, abre la app si cambiaste horarios en él. El PC te dice qué celular no los tiene todavía.
- Si el celular se reinicia, desbloquéalo: antes de eso Android no deja partir a la app.
- Algunas marcas cierran las apps para ahorrar batería. Si pasa, quítale esa restricción a Aire en los ajustes del celular.

Verás el ícono de una alarma en el celular: es la del próximo horario, y no suena. La app usa el idioma del celular. Desde Android 13 se puede elegir otro solo para ella, en los ajustes de Android.

**Si prefieres armarla tú,** instala [Android Studio](https://developer.android.com/studio) con su SDK de Android 16 (API 36) y ejecuta esto. Queda en `%USERPROFILE%\aire-celular\aire.apk`:

```powershell
powershell -ExecutionPolicy Bypass -File celular\compilar.ps1
```

Esa va firmada con otra llave, así que antes de instalarla hay que desinstalar la descargada. Si la vas a repartir, agrega `-Publicar`: la firma con una llave tuya, que se crea la primera vez. Guarda una copia de `%USERPROFILE%\aire-llave` y su contraseña fuera del PC. Sin ellas, quien ya la tenga tendría que desinstalarla para poner una versión nueva.

## ¿Tienes un Master-G? Pruébala

Solo la hemos probado con un aire, el nuestro, y no son tan baratos como para comprar otro. Si tienes un Master-G, u otro portátil con Wi-Fi de Tuya, y te interesa, pruébala y [cuéntanos cómo te fue](../../issues/new/choose), aunque no haya funcionado. Así le servirá a más gente. ¡Muchas gracias!

Lo que más nos sirve saber es si pudiste conectarlo con el código QR, porque lo hemos probado solo con una cuenta simulada. Si no te funciona, también se puede [con la clave escrita a mano](docs/tuya.md#a-mano-con-la-página-de-tuya).

Al conectarse, la app primero lee cómo ordena sus datos tu aire. Si no lo reconoce, te lo dice y no le da ninguna orden.

## También con comandos

| Comando de PowerShell | Qué hace |
|---|---|
| `~\aire-motor\aire estado` | Cómo está el aire, qué viene y los avisos nuevos |
| `~\aire-motor\aire apagar` | Lo apaga y comprueba que se apagó |
| `~\aire-motor\aire encender frio 22 alto` | Lo enciende así |
| `~\aire-motor\aire programar apagar 01:00` | Todos los días. También `lun,mar,vie` o `una-vez` al final |
| `~\aire-motor\aire` | Muestra todos los comandos |

## Probar los cambios

Las pruebas usan un aire simulado y no tocan el de verdad. La segunda maneja la app instalada, así que antes hay que ejecutar `instalar.ps1`.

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

## Privacidad

- La clave del aire y su dirección viven en `%USERPROFILE%\aire-motor\aire.json`, fuera de esta carpeta. No aparecen en el código ni en el historial, que guarda 30 días.
- Cada celular que vinculas recibe esa clave, para usar el aire sin el PC. Queda en la app, donde las otras no pueden leerla. No entra en las copias de seguridad ni pasa a un celular nuevo: ese hay que vincularlo. Si lo quitas en el PC, la borra la próxima vez que lo encuentre, si es dentro de un mes. **Si lo pierdes,** quítalo en el PC, y para que esa clave deje de servir vuelve a agregar el aire en SmartLife y conéctalo de nuevo en la app.
- El motor escucha solo dentro del PC, y obedece solo a los programas que abres con tu cuenta de Windows: usan una contraseña interna, que cambia cada vez que parte. Si vinculas un celular, abre además una entrada cifrada en la red de la casa, que obedece solo a los celulares que aceptaste. Se cierra cuando los que quitaste ya se enteraron, o al mes.
- Sale a internet solo cuando conectas el aire con el código QR. Le pide a Tuya la lista de tus equipos, guarda la clave del aire que elegiste y cierra la sesión.
- La app de Android habla solo con tu PC y con el aire, dentro de la casa.
- **Tuya sigue viendo el aire,** aunque no uses SmartLife: su placa Wi-Fi se conecta sola a los servidores de Tuya. La app no puede evitarlo ([qué se puede hacer](docs/tuya.md#podemos-desvincularnos-de-tuya)).
- Las fotos de esta guía se hicieron con un aire y una cuenta simulados.

## Qué hay en esta carpeta

| Dónde | Qué hay |
|---|---|
| `app/` | La app de la barra de tareas, en C# |
| `celular/` | La app de Android, en Java |
| `motor/` | El motor, en Python |
| `instalar.ps1` | Instala o actualiza el motor y la app del PC |
| [docs/requisitos.md](docs/requisitos.md) | Qué debe hacer la app y cómo sabremos que está lista |
| [docs/dispositivo.md](docs/dispositivo.md) | Datos del aire y lo que acepta de verdad |
| [docs/tuya.md](docs/tuya.md) | Cómo se consigue la clave del aire, con el QR o a mano, y los cuidados |
| [docs/arquitectura.md](docs/arquitectura.md) | Cómo se arma, por qué así, alternativas y riesgos |
| [docs/plan.md](docs/plan.md) | Fases y tareas |
| `CLAUDE.md` | Contexto para seguir el proyecto con Claude Code |

## Licencia

Puedes usarla, cambiarla y compartirla gratis, pero no venderla ni usarla para ganar dinero. Es la [PolyForm Noncommercial 1.0.0](LICENSE.md).

AireSLife es un proyecto independiente: no tiene relación con Tuya, SmartLife ni Master-G.
