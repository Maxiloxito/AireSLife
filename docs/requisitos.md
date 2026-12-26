# Requisitos

## Qué debe resolver

| Con SmartLife | Con esta app | Está listo cuando |
|---|---|---|
| Se programa un apagado y no hay seguridad de que se active | Cada automatización muestra su próxima ejecución, comprueba el resultado, reintenta y avisa si falla | "Apagar a la 1:00" se cumple 7 noches seguidas, y el aviso llega cuando se desconecta el aire a propósito |
| Va lenta | Control directo por el Wi-Fi de la casa | El aire responde en menos de 2 segundos |
| No muestra el consumo | Watts en tiempo real en cualquiera de los modos | Se ve el consumo en vivo en frío, calor, seco y ventilación |
| Las funciones se quedan cortas | Todo lo que SmartLife hace con el aire | Pasa una semana sin abrir SmartLife |

## Cómo debe portarse una automatización

1. **Antes:** 10 minutos antes revisa que el aire esté conectado. Si no lo está, avisa a tiempo para poder arreglarlo.
2. **A la hora:** envía la orden y lee el estado del aire para comprobar que cambió.
3. **Si falla:** reintenta. A los 5 minutos avisa, y sigue intentando: hasta 2 horas si es apagar, porque tarde es mejor que nunca, y hasta 10 minutos si es encender.
4. **Si el motor estaba apagado a esa hora:** al volver ejecuta lo pendiente si el atraso está dentro de esos mismos plazos. Si no, avisa que no se hizo.
5. **Después:** guarda en el historial la hora, los intentos y el resultado.

Los plazos se cambian en una línea de `motor/motor.py`, y para cuando el PC no está, en otra de `celular/src/aire/Motor.java`. Los avisos se ven dentro de las apps, y como notificación en un celular vinculado.

**Si no hay nada programado** y el aire está encendido de noche, la app también debería avisar. Falta hacerlo.

Se puede repetir todos los días, en días elegidos o una sola vez. Cuando algo corre **una sola vez**, la app lo destaca: en SmartLife aparece en letra chica y es fácil pasarlo por alto.

Las horas son las del equipo donde corre el motor, incluidos los cambios de horario. Si los cumple el celular, son las del celular.

## Ciclos de noche

La idea: encender una hora, dejarlo apagado tres y encenderlo otra hora. Se arma con cuatro horarios: encender, apagar, encender y apagar. Con el aire simulado, el motor cumplió los cuatro, y el celular con el PC apagado también (24-12-2026). Con el aire real, el PC cumplió dos encendidos y dos apagados seguidos, en ventilación y a lo más 4 segundos después de cada hora (25-12-2026). La noche siguiente, un celular real cumplió solo cinco horarios con el aire real, en frío y con el PC suspendido.

**¿Daña el compresor?** Por lo que encontramos, no. Lo que lo desgasta es partir muchas veces seguidas o volver a partir a los pocos minutos. Tecumseh, que fabrica compresores rotativos, pide para refrigeración comercial no pasar de 5 partidas por hora y dejarlo andar lo suficiente para que el aceite vuelva. Tosot espera 3 minutos antes de volver a partirlo. Ese ciclo parte 2 veces en toda la noche. No encontramos el manual de este modelo, así que no lo confirma su fabricante.

**La app aconseja separarlos** si los horarios lo harían partir muy seguido. Solo recomienda: igual los guarda y los cumple. Lo dice en estos casos:

| Cuándo | Por qué |
|---|---|
| Descansa menos de 10 minutos antes de volver a encenderse | Tosot espera 3 minutos. El resto es margen |
| Se apaga antes de 10 minutos andando | Lennox dice que un ciclo normal dura 10 minutos o más, y que los más cortos desgastan el compresor. Carrier también alerta de los que paran cada 10 minutos |
| Se enciende 6 veces o más en 24 horas | Lo pusimos nosotros, con cautela. Tecumseh acepta 5 en una hora |

Cuenta solo los horarios, no lo que alguien encienda a mano ni las veces que el aire parte solo para mantener la temperatura.

**Lo que se pierde es comodidad:** en tres horas apagado la habitación se vuelve a calentar.

**El riesgo es que falten el PC y el celular.** Si se apagan los dos mientras el aire está encendido, nadie lo apaga. Conviene dejar en SmartLife un apagado de respaldo unos minutos después de cada uno.

| Opción | A favor | En contra |
|---|---|---|
| Ciclo por horas | Simple, y se sabe cuándo suena | No mira la temperatura: puede encender sin que haga falta, o quedarse corto |
| Toda la noche en 24 o 25 °C con dormir | El aire regula solo y la habitación queda pareja | Queda encendido toda la noche |
| Ciclo según la temperatura | Enciende solo si la habitación pasa de cierto calor, y descansa un mínimo entre medio | Hay que programarlo y probarlo varias noches |

Fuentes: [guía de compresores rotativos de Tecumseh](https://www.tecumseh.com/userfiles/documents/engineering-policies/application-guidelines-for-commercial-refrigeration-systems-using-rotary-compressors_na_en.pdf) (PB-125), punto 16, [protección de 3 minutos de Tosot](https://tosot.gorgias.help/what-is-3-minute-compressor-protection-540731), y ciclos cortos según [Lennox](https://www.lennox.com/es/residential/lennox-life/consumer/air-conditioner-short-cycling) y [Carrier](https://www.carrier.com/us/en/residential/hvac-resources/air-conditioners/ac-short-cycling.html), revisados el 24-12-2026. Estos dos hablan de equipos fijos, no de portátiles.

## Qué debe mostrar el consumo

- Watts en este momento, junto al modo en que está el aire.
- kWh acumulados por modo y por día.
- Un aviso si el aire figura apagado pero sigue consumiendo.
- El costo estimado, con la tarifa de la boleta.
