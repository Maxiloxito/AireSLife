# Plan

Cada fase termina con algo que se puede comprobar. «Con el aire real» quiere decir con un Master-G MGAC12PORWF; lo demás se prueba con un aire simulado que falla a pedido.

## Fase 0: comprobar que se puede

- [x] Encontrar el aire en la red. Tiene abierta la puerta de control local (6668). A veces no contesta al primer intento, así que el motor insiste.
- [x] Leer su estado por Wi-Fi. Usa el protocolo 3.5. Sus 12 datos están en [dispositivo.md](dispositivo.md#funciones), y ninguno es de consumo.
- [x] Encenderlo y apagarlo desde el PC. Con el aire real, el 24-12-2026: confirmó el encendido en 0,3 segundos y el apagado en 0,6.
- [x] Que no importe si el router le cambia la dirección. Con el aire real, el 24-12-2026: con una dirección equivocada, el motor lo encontró en 3 segundos por su ID y su clave.
- [ ] Repetir con internet cortado y el Wi-Fi encendido. Si el router lo permite, basta con bloquearle internet al aire.

**Lista cuando:** desde el PC, sin abrir SmartLife, se lee el estado del aire, se enciende y se apaga. **Cumplido el 24-12-2026.**

## Fase 1: motor y automatizaciones

- [x] Conexión permanente con el aire, que se recupera sola. Con el aire real, el 24-12-2026: la cortamos, congelamos, rechazamos y atrasamos, y siempre volvió.
- [x] Horarios con revisión previa, comprobación, reintentos e historial.
- [x] Un apagado programado. Con el aire real, el 24-12-2026: enfriando, el motor lo apagó 5 segundos después de la hora, y una lectura aparte lo confirmó.
- [x] Temperatura, modo, ventilador y dormir, en órdenes y en horarios ([lo que acepta](dispositivo.md#funciones)). Con el aire real, el 24-12-2026.
- [x] Repetir la orden si se pierde. Le pasó una vez al aire real; desde entonces el motor la repite cada 2 segundos.
- [x] Que el motor parta solo al encender el PC. Se activa en los ajustes y viene apagado. Falta verlo tras reiniciar.
- [x] Aconsejar si los horarios harían partir muy seguido al aire ([cuándo](requisitos.md#ciclos-de-noche)). Probado con el aire simulado, el 24-12-2026.
- [x] Leer la base sin que se mezclen dos consultas a la vez. Pasaba, y podía esconder un horario ([detalle](arquitectura.md#2-un-motor-que-no-se-apaga)). Corregido el 24-12-2026.
- [x] Avisos que lleguen al celular con la app cerrada, cuando falla un horario. Probado el 24-12-2026 en el emulador.
- [ ] Un aviso si el aire está encendido de noche y no hay un apagado programado.

**Lista cuando:** un apagado de noche se cumple 7 noches seguidas, y el aviso llega cuando se desconecta el aire a propósito.

## Fase 2: las apps

- [x] En Windows, la temperatura de la habitación y la pedida, siempre a la vista en la barra de tareas.
- [x] Panel del aire: encender, temperatura, modo, ventilador y dormir. Sin oscilación, porque este aire la rechaza por Wi-Fi.
- [x] Automatizaciones: crear, editar, pausar, borrar y ver la próxima. Con el aire real, el 24-12-2026: un apagado programado desde la app se cumplió a la hora.
- [x] Historial de lo que se cumplió y lo que falló.
- [x] App de Android con el panel, los horarios y el historial. Probada el 24-12-2026 en el emulador, con Android 16 y el aire simulado.
- [x] Usarla en un celular real: instalarla, vincularla y manejar el aire. Con el aire real, el 24-12-2026.
- [x] Vincularla una sola vez y después usarla con el PC apagado, horarios incluidos ([cómo](arquitectura.md#9-cuando-el-pc-no-está)). Probado el 24-12-2026 en el emulador: una noche de cuatro horarios, los avisos cuando el aire falla y el celular recién reiniciado.
- [x] Que un celular quitado en el PC se entere y borre la clave del aire. Si justo no estaba mirando, no se enteraba y seguía usándolo. Corregido el 24-12-2026.
- [x] Usarla en un celular real con el PC suspendido y el aire real. El 25-12-2026: tardó unos segundos en seguir sola, y funcionó.
- [x] Encender y apagar por intervalos. Con el aire real, el 25-12-2026: el PC cumplió cuatro horarios seguidos, en ventilación.
- [x] Cerrar el panel del PC con un clic en otra parte. Se quedaba abierto si la app partía mientras se usaba otra ventana, y al tocar los números se volvía a abrir. Corregido el 25-12-2026.
- [x] Que un aviso cerrado no vuelva a salir. El PC lo olvidaba al abrir la app de nuevo, y en el celular había que cerrarlo aparte. Además parecía de hoy aunque fuera de ayer. Corregido el 25-12-2026.
- [x] Cumplir los horarios así, una noche completa. Con el aire real y un celular real, la noche del 25 al 26-12-2026, con el PC suspendido: cumplió los cinco al primer intento, entre 4 y 5 segundos después de cada hora, y el PC los anotó al volver.
- [x] Pasarse el turno a mitad de la noche. Con el aire real y un celular real, la noche del 26 al 27-12-2026: el PC cumplió hasta que se suspendió, y siguió el celular. De cinco horarios, cuatro quedaron a la hora. El último, un apagado, figura hecho por el PC al despertar, una hora y media después. Con el aire simulado, el registro queda igual si el celular apaga a la hora, alguien enciende a mano y [el PC lo repite](arquitectura.md#9-cuando-el-pc-no-está).
- [x] En español y en inglés, las dos apps, el motor y la guía. El 25-12-2026.
- [x] Descargar la app de Android ya armada y firmada, sin Android Studio. El 25-12-2026. Al día siguiente, un celular real se actualizó a la 1.1 y conservó la vinculación, los horarios y lo que había cumplido. Con la 1.2 y la 1.3 siguió vinculado y con sus alarmas puestas.
- [x] Corregir lo que encontró una revisión de seguridad. El 26-12-2026: el motor pide [una contraseña interna](arquitectura.md#2-un-motor-que-no-se-apaga), [no se deja ahogar desde la red](arquitectura.md#8-la-app-de-android) y guarda 30 días de historial, y la clave ya no pasa a un celular nuevo. Lo del PC se instaló y se comprobó también con el aire real. Con Python al día, el 3.13.17, pasan las mismas pruebas.
- [x] Medir [cuánto gasta la app](arquitectura.md#10-cuánto-gasta-la-app), en el PC y en un celular reales. El 26-12-2026: cerrada, casi nada. De paso se corrigió un descuido que hacía gastar casi el triple a la del PC.
- [x] Un logo propio, el mismo en las dos apps y en la guía. El 26-12-2026: visto en Windows y en el emulador, también en un solo color, para quien usa los íconos con los colores de su celular.
- [ ] Conectar el aire con un código QR, sin la página de desarrollador. Está hecho y probado con una cuenta simulada. Falta con una cuenta real: ver qué muestra SmartLife al confirmar y cuánto dura el código.

**Lista cuando:** pasa una semana sin abrir SmartLife.

## Fase 3: consumo

- [ ] Leer un enchufe medidor desde el motor y comprobar la escala ([qué debe cumplir](arquitectura.md#4-un-enchufe-que-mide)). En frío debería marcar cerca de 1345 W con el compresor andando.
- [ ] Watts en vivo, junto al modo del aire.
- [ ] Total de kWh por modo y por día.
- [ ] Aviso si el aire figura apagado pero sigue consumiendo.

**Lista cuando:** se ve el consumo en vivo en los cuatro modos.

## Más adelante

- Otros modelos de aire. Hace falta gente que la pruebe ([cómo contarlo](../README.md#tienes-un-master-g-pruébala)).
- Reglas por temperatura o por tiempo encendido.
- Costo en pesos.
- Control desde fuera de la casa.
