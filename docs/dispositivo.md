# El aire acondicionado

Datos tomados de la etiqueta del equipo, de SmartLife, de la página de Tuya y del propio aire.

## Ficha

| Dato | Valor |
|---|---|
| Marca y modelo | Master-G MGAC12PORWF, portátil, 12.000 BTU |
| Alimentación | 220-240 V, 50 Hz |
| Consumo en frío | 1345 W (6,5 A) |
| Consumo en calor | 1300 W (6,7 A) |
| Potencia nominal | 1650 W (8,0 A) |
| Capacidad | 3500 W en frío, 2600 W en calor |
| Placa Wi-Fi | Separada de la placa principal, en el conector J4 |
| Control local | Protocolo Tuya 3.5, puerta 6668 |
| Categoría en Tuya | `ydkt`, aire portátil |

La etiqueta no dice cuánto gasta al deshumidificar ni al ventilar. Eso solo se sabrá midiendo.

## Funciones

Son 12. El número es el que se usa en el control local. **La ficha de Tuya promete más de lo que este aire cumple:** la última columna es lo que aceptó de verdad por Wi-Fi, probado el 24-12-2026 apagado y encendido. Seco solo se probó apagado.

| N.º | Código | Según Tuya | Lo que acepta |
|---|---|---|---|
| 1 | `switch` | Encendido o apagado | Todo |
| 2 y 3 | `temp_current`, `temp_current_f` | Temperatura de la habitación, en °C y °F | Solo lectura |
| 4 | `work_state` | Estado de trabajo | Solo lectura. Muestra el último modo aunque esté apagado |
| 5 y 6 | `temp_set`, `temp_set_f` | De 16 a 31 °C, o de 61 a 88 °F | En frío, calor y seco. En ventilación no |
| 7 | `mode` | `cool`, `heat`, `dry`, `fan`, `auto` | Todos menos `auto` |
| 8 | `temp_unit_convert` | `c` o `f` | Sin probar |
| 9 | `fan_speed_enum` | `auto`, `low`, `middle`, `high` | Solo `low` y `high`. En seco queda siempre en `low` |
| 10 | `swing` | Oscilación: sí o no | Nada: la rechaza siempre |
| 12 | `sleep` | Dormir: sí o no | En frío, calor y seco. Baja el ventilador, y subirlo quita dormir. En ventilación no |
| 15 | `fault` | `fault`, `E1`, `E2`, `E0` | Solo lectura |

Además:

- **Se puede ajustar apagado**, y no se enciende por eso.
- **Recuerda una temperatura distinta para cada modo.** Un horario tiene que mandar el modo y la temperatura juntos.
- **Confirma cada orden en 0,2 a 1,1 segundos.** De 66 órdenes seguidas se perdió una, así que el motor la repite cada 2 segundos hasta que el aire muestre el cambio.
- **Acepta tres conexiones locales a la vez** (comprobado el 24-12-2026 desde un PC). La documentación habla de una sola.

## Lo que muestra el registro de Tuya

En una semana de diciembre de 2026, el aire obedeció en un segundo todos los apagados que Tuya le mandó. Pero una noche Tuya no mandó ninguno, y nadie avisó. Una de las automatizaciones decía "Solo una vez" en letra chica: corre una noche y no se repite. El registro completo no se publica, porque muestra los horarios de la casa.

## Lo que no ofrece por Wi-Fi

- **Consumo.** Ninguno de los 12 datos lo informa, ni en la ficha de Tuya ni leído directo del aire. También se le preguntó por los números donde otros equipos Tuya ponen el consumo (16 a 30 y 101 a 140), y no entregó nada. Para medirlo hace falta el enchufe medidor.
- **Temporizador por Wi-Fi.** Tampoco aparece. Si el control remoto o el panel tienen uno, se programa a mano y sirve de respaldo.

## Fuentes

- Página de Tuya: ficha del aire y su historial (**Device Logs**).
