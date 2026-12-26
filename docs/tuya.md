# Tuya: la clave del aire y los cuidados

Tuya es la empresa detrás de SmartLife. Para controlar el aire desde una app propia hace falta su **clave local** (`local_key`): una contraseña única de cada dispositivo, que Tuya le entrega a su dueño. Hay dos formas de conseguirla.

## Con el código QR

La app lo pide la primera vez que se abre. Después está en sus ajustes, en **Conectar el aire de nuevo**. Los nombres de los menús de SmartLife pueden variar un poco.

1. En SmartLife entra a **Yo**, toca la rueda de arriba y abre **Cuenta y seguridad**. Al final está tu código de usuario: escríbelo en la app con sus mayúsculas y minúsculas.
2. La app muestra un código QR. En SmartLife toca **+** y luego **Escanear**, apunta al código y confirma.
3. Elige tu aire. La app lo busca en la red de tu casa y guarda la clave solo si responde.

**Por qué puede aparecer Home Assistant.** Tuya entrega la clave de esta forma solo a programas con un permiso, y la app usa el de Home Assistant, que es público. A Tuya le preguntaron en noviembre de 2023 cómo pedir uno propio, y no ha contestado. Con un QR también se conectan `tuya-local`, `tuya-local-key` y la app de Tuya para Homey. `tinytuya` prefirió no usar ese permiso.

**A qué da acceso.** Al confirmar, Tuya abre una sesión en tu cuenta que alcanza para ver y manejar tus equipos. El motor solo lee la lista, saca la clave y cierra la sesión. No guarda el acceso, y de la lista guarda solo el aire que elegiste. Todo eso está en `motor/smartlife.py`, un archivo corto.

**Qué puede fallar.** Tuya podría bloquear ese permiso, como ya le quitó a Homey un acceso que tenía por acuerdo. Un aire ya conectado seguiría funcionando, porque su clave ya está guardada. Para uno nuevo quedaría la forma a mano.

**Qué está comprobado, al 24-12-2026.** Los tres pasos, con una cuenta simulada. Con Tuya de verdad, solo que rechaza un código de usuario inventado. Con el aire real, que la app lo encuentra en la red con su ID y su clave. Falta hacerlo completo con una cuenta real.

## A mano, con la página de Tuya

Sirve si el QR no funciona o prefieres no usar ese permiso. Es más larga, y pide otra cuenta.

La página es **<https://platform.tuya.com>**, la plataforma de desarrolladores de Tuya. También sirve <https://iot.tuya.com>: las dos llevan al mismo inicio de sesión, en `auth.tuya.com`. Esa cuenta es distinta de la que usas en SmartLife, y las dos se conectan en el paso 4. Los nombres de los menús pueden variar un poco.

1. Entra a la página con tu cuenta. Si pregunta por el tipo de cuenta, puedes saltarte ese paso.
2. Ve a **Cloud** y elige **Create Cloud Project**. En el método de desarrollo elige **Smart Home** y en **Data Center** elige **Western America** (más abajo está el porqué).
3. En **Service API** deben estar **IoT Core** y **Authorization Token Management**. Si faltan, toca **Go to Authorize**, activa cada uno con **Free Trial** y autorízalo para el proyecto. En **Overview** están el **Access ID** y el **Access Secret**: son como una contraseña, así que no los guardes en esta carpeta ni los pegues en un chat.
4. En la pestaña **Devices**, elige **Link Tuya App Account** y luego **Add App Account**. Elige **Automatic** y **Read Only Status**: basta con lectura, porque las órdenes irán por Wi-Fi. Aparecerá un código QR.
5. En SmartLife, en la pestaña **Yo**, toca el ícono de escanear arriba a la derecha y escanea el QR.
6. Comprueba que el aire aparezca en la lista de dispositivos del proyecto.
7. Abre una ventana nueva de PowerShell y ejecuta el asistente de `tinytuya`, que quedó instalado con la app:

   ```powershell
   ~\aire-motor\venv\Scripts\python -m tinytuya wizard
   ```

   Pide el **API Key** (el Access ID), el **API Secret** (el Access Secret), un **Device ID** (el de tu aire, en la lista del paso 6) y la región (`us` para Western America). A lo demás responde `Y`.

   Los datos quedan en `devices.json`, en tu carpeta de usuario.

8. En la app elige **Escribir la clave a mano** y copia ahí el `id` y la `key` de tu aire. Después borra los archivos que dejó el asistente (`devices.json`, `tinytuya.json`, `tuya-raw.json` y `snapshot.json`), porque guardan las claves.

   El paso 7 sale del código de `tinytuya` 1.22.0. Con este aire la clave se sacó con un programa propio que le hace la misma consulta a Tuya.

### Si el aire no aparece en la lista

Es casi seguro el servidor. Con una cuenta de SmartLife de Chile, el aire apareció en **Western America** (comprobado el 24-12-2026).

Puede confundir porque en noviembre de 2025 Tuya movió a Chile a **Eastern America**, pero solo para apps nuevas. Las que ya existían, como SmartLife, siguen igual.

En `tinytuya`, esas regiones se llaman `us` y `us-e`.

### Límites del plan gratis

- La prueba gratis (**IoT Core**) dura un mes y se puede extender desde la misma página. Solo hace falta para sacar la clave: el control por Wi-Fi no la usa.
- La página muestra un cupo de "0.2 USD" al mes. Es el uso gratis incluido, no un cobro: para activarla no pidió tarjeta.
- Permite 26.000 consultas al mes, más o menos una cada 100 segundos. No alcanza para ver el consumo en tiempo real a través de la nube, y es otra razón para leerlo por Wi-Fi.

## Cuidados

- **No elimines el aire de SmartLife ni lo vuelvas a emparejar.** La clave cambia y hay que conectarlo de nuevo en la app. Puedes dejar de usar la app, pero el aire tiene que seguir en tu cuenta.
- **SmartLife y el motor pueden convivir.** La documentación dice que los equipos Tuya aceptan una sola conexión local, pero el aire de prueba aceptó tres a la vez (comprobado el 24-12-2026 desde un PC; falta verlo con SmartLife abierta en el celular).
- **El aire sigue necesitando internet.** Muchos equipos Tuya dejan de responder si pasan demasiado tiempo sin llegar a sus servidores.
- **La IP que muestra SmartLife no es la del aire.** Es la dirección pública de tu casa. La del aire se busca en la red local.
- **Las claves no van en esta carpeta.** La clave local vive en `%USERPROFILE%\aire-motor` y en los celulares vinculados, y el Access Secret no se guarda: quien lo tenga puede llegar a los dispositivos de tu cuenta.

## ¿Podemos desvincularnos de Tuya?

En el uso diario, sí. El motor habla solo con el aire, dentro de la casa (comprobado el 24-12-2026), así que la página de desarrollador puede vencer y puedes dejar de abrir SmartLife. Quedan dos ataduras:

- **La cuenta.** El aire tiene que seguir en tu cuenta de SmartLife, porque eliminarlo cambia la clave.
- **La placa Wi-Fi del aire es de Tuya** y se conecta sola a sus servidores, así que Tuya puede ver cómo está aunque uses solo esta app. Muchos routers permiten bloquearle internet a un solo equipo, pero antes hay que probar si el aire sigue obedeciendo tras varios días sin conexión.

Cortar del todo obligaría a [cambiar esa placa](arquitectura.md#alternativas).

Tampoco hay una forma práctica de conectar un aire sin pasar nunca por Tuya, porque ella crea la clave cuando el equipo entra al Wi-Fi. `tuya-cloudless` promete evitarlo, pero es experimental y sus dos reportes abiertos son de equipos que no lograron conectarse. Un emisor infrarrojo no necesita clave, pero solo copia el control remoto: el aire no confirma si obedeció.

## Fuentes

- [tinytuya](https://github.com/jasonacox/tinytuya): pasos, conexión única, cambio de clave y duración de la prueba.
- [Servidores de Tuya por país](https://developer.tuya.com/en/docs/iot/oem-app-data-center-distributed?id=Kafi0ku9l07qb), actualizado el 22-12-2026.
- [Planes de Tuya](https://developer.tuya.com/en/docs/iot/membership-service?id=K9m8k45jwvg9j): límite de consultas.
- [tuya-local](https://github.com/make-all/tuya-local): conexión con QR y comportamiento sin internet.
- Código QR, revisado el 24-12-2026: la [librería de Tuya](https://github.com/tuya/tuya-device-sharing-sdk) que usa Home Assistant, [tuya-local-key](https://github.com/vineetchoudhary/tuya-local-key), la [pregunta a Tuya](https://github.com/tuya/tuya-device-sharing-sdk/issues/4), la [discusión en tinytuya](https://github.com/jasonacox/tinytuya/pull/663), la [app para Homey](https://community.homey.app/t/app-tuya-smart-life-smart-living/146735) y el [acceso que Tuya le quitó](https://homey.app/en-us/news/official-support-for-tuya/).
- [tuya-cloudless](https://github.com/11z4t/tuya-cloudless) y sus [reportes](https://github.com/11z4t/tuya-cloudless/issues), revisados el 24-12-2026.
