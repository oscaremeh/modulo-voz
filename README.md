# Módulo Piloto

Le hablas en español a tu Mac y Claude ve tu pantalla y hace clic por ti.

![Módulo Piloto](docs/hero.jpg)

<p align="center">
  <img src="https://img.shields.io/badge/licencia-MIT-green" alt="Licencia MIT">
  <img src="https://img.shields.io/badge/python-%E2%89%A5%203.11-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/swift-macOS%2014%2B-F05138?logo=swift&logoColor=white" alt="Swift, macOS 14 o más nuevo">
  <img src="https://img.shields.io/badge/Claude-ve%20tu%20pantalla-D97757" alt="Claude ve tu pantalla">
  <img src="https://img.shields.io/badge/pruebas-5992%20pasan-success" alt="Pruebas: 5992 pasan">
</p>

## Qué hace

Mantienes apretada la tecla **Option de la derecha**, dices lo que quieres («dale clic al botón Descargar») y sueltas la tecla. Piloto:

1. **Te escucha** y convierte tu voz en texto con Whisper, que corre dentro de tu Mac. Tu voz no sale de tu computadora.
2. **Mira tu pantalla** y le manda lo que ve a Claude para decidir qué hacer.
3. **Mueve un cursor que tú ves** hasta el lugar correcto y hace clic, escribe o se desplaza por ti.
4. **Te contesta en voz alta**, con una voz en español de tu Mac.

Por defecto usa una llave tuya de la API de Anthropic (`ANTHROPIC_API_KEY`); la app te la pide la primera vez. Si prefieres, en **Ajustes > Modelos** puedes elegir **Claude Code** (el que ya tienes en tu Mac): ahí usas tu propio plan de Claude y te toca revisar los términos de Anthropic.

## Instalar en 1 paso

Necesitas una Mac con chip Apple (M1 o más nuevo) y macOS 14 o más nuevo. Abre la app **Terminal** y pega:

```bash
git clone -b pantalla https://github.com/oscaremeh/modulo-voz modulo-piloto
cd modulo-piloto
./instalar.sh
```

`instalar.sh` revisa y prepara todo por ti, y lo puedes correr las veces que quieras (lo que ya está, se lo salta):

- Revisa que tengas las herramientas de Apple (Command Line Tools) y Homebrew. Si falta algo, te dice exactamente qué comando correr.
- Instala con Homebrew lo que falte: **uv** (para Python) y **whisper-cpp** (Whisper).
- Baja una sola vez el modelo de Whisper en español (466 MB) a la carpeta `modelos/` de este repo. Si prefieres uno más chico y rápido (148 MB): `MODULO_PILOTO_TAMANO=base ./instalar.sh`.
- Arma el cerebro (Python, dentro de la carpeta `.venv`) y la app `app/build/Piloto.app`.
- Corre el revisor y te dice qué sigue.

No pide la contraseña de tu Mac (no usa `sudo`). Lo único que escribe fuera de esta carpeta es Homebrew y un archivito con la ruta del cerebro en `~/Library/Application Support/Piloto/brain.json` (nunca llaves).

Ten a la mano tu llave de la API de Anthropic (https://console.anthropic.com). Para la terminal, ponla en `ANTHROPIC_API_KEY`.

### Permisos que tienes que dar

La primera vez que abres Piloto, tu Mac te pide permisos. Dale que sí a los cuatro, en **Ajustes del Sistema > Privacidad y seguridad**:

| Permiso | Para qué |
|---|---|
| **Grabación de pantalla** | Para ver tu pantalla. |
| **Accesibilidad** | Para mover el cursor, hacer clic y escribir. |
| **Micrófono** | Para escucharte mientras aprietas la tecla. |
| **Monitoreo de entrada** | Para saber cuándo aprietas la tecla Option de la derecha, y para detenerse si tú tocas el mouse o el teclado. |

## Cómo se usa

1. Abre la app:

   ```bash
   open app/build/Piloto.app
   ```

   Whisper se prende solo la primera vez que hablas (si prefieres prenderlo a mano: `make whisper`).

2. **Mantén apretada la tecla Option de la derecha**, di lo que quieres y **suelta la tecla**.
3. Mira el cursor: va al lugar, hace la acción y te contesta en voz alta.

### Dos pruebas para empezar

- Abre cualquier página que tenga un botón «Descargar» y di: **«Dale clic al botón Descargar»**.
- Di: **«Abre la Calculadora»**.

Empieza en modo **solo mirar** (abajo) para ver qué haría antes de dejarlo actuar.

## Modos

| Modo | En la app | En la terminal | Qué pasa |
|---|---|---|---|
| **Solo mirar** | Solo mirar | `--dry-run` (es el modo por defecto) | Te enseña dónde haría clic y qué escribiría, pero **no hace nada**. |
| **Actuar** | Segundo plano | `--live` | Hace los clics y escribe por ti en tus apps mientras tú sigues trabajando. Tu puntero se queda donde está. |
| **Actuar con tu mouse** | Manejar | | Usa tu mouse y tu teclado de verdad. Si mueves el mouse, recuperas el control. |
| **Guía** | Guía | | Te explica, te señala y dibuja en la pantalla. Tú haces los clics; él nunca actúa. |

En la terminal, `--live` te pregunta antes de empezar si de verdad quieres que actúe. Por ejemplo:

```bash
.venv/bin/piloto run --text "dale clic al botón Descargar"           # solo mirar
.venv/bin/piloto run --live --text "dale clic al botón Descargar"    # actuar
```

Usa tu llave de Anthropic (`ANTHROPIC_API_KEY`). Si eliges Claude Code, agrega `--provider claude-cli`: usas tu propio plan, así que revisa los términos de Anthropic.

## Qué ve y a dónde va tu pantalla

Dicho sin rodeos:

- **Piloto toma fotos de tu pantalla** mientras trabaja, con la herramienta de captura de macOS (ScreenCaptureKit). Como máximo **4 fotos por segundo**.
- **Esas fotos se mandan a Claude** (a Anthropic con tu llave, o por Claude Code con tu cuenta si lo elegiste) para que decida dónde hacer clic. Ahí salen de tu Mac.
- **Las fotos no se guardan en tu disco.** Viven solo en la memoria mientras se usan, como JPEG, y luego se tiran.
- **Los campos de contraseña se tapan** antes de mandar la foto. Claude no ve lo que escribes ahí.
- **Tu voz no sale de tu Mac.** Whisper la convierte en texto dentro de tu computadora; a Claude solo le llega el texto.
- **Bitácora de texto, solo en tu Mac.** Cuando usas Piloto desde la terminal (`piloto run`), guarda un archivo de texto por sesión en una carpeta `runs/` (dentro de la carpeta desde donde lo corres): tiempos, eventos, lo que pediste, lo que respondió el modelo y los comandos que decidió. **No guarda lo que escribió por ti**, solo cuántas letras fueron (por ejemplo, `[texto: 12 caracteres]`), por si era una contraseña; las teclas sueltas quedan como `[tecla]` y las claves reconocibles (de API, tokens) se tapan. Lo que tú pides sí se guarda: si dictas una contraseña dentro del pedido, puede quedar ahí. **No guarda imágenes**: de cada foto solo anota su tamaño y la hora. Los archivos solo los puedes leer tú (permisos de dueño). La app solo escribe esta bitácora si arrancas el cerebro con `--runs-dir`. Puedes borrar la carpeta `runs/` cuando quieras.

## Seguridad

- **Te pregunta antes** de cualquier clic que mande algo, borre algo o pague algo.
- **No toca la Terminal ni Acceso a Llaveros (Keychain).** Se niega a actuar ahí.
- **Esc dos veces** detiene todo al instante.
- **Si tocas tu mouse o tu teclado**, se pausa y te deja el control.
- **Si dices «para»**, cancela lo que estaba haciendo.
- **Solo mirar** es el modo por defecto en la terminal: no hace nada hasta que tú lo pidas.

## Elegir la voz

Piloto te contesta con una voz de tu Mac. Por defecto usa **Mónica**. También puedes elegir **Paulina** (español de México) o **Flo** (más alegre). Se elige con la variable `MODULO_PILOTO_VOZ`:

```bash
# Para probar cómo suena cada una:
say -v "Mónica" "Hola, ya te abrí la página"
say -v "Paulina" "Hola, ya te abrí la página"
say -v "Flo" "Hola, ya te abrí la página"

# Abrir la app con otra voz:
open --env MODULO_PILOTO_VOZ=Paulina app/build/Piloto.app
```

No importan mayúsculas ni acentos («monica» sirve). Si esa voz no está instalada, Piloto usa otra voz en español de tu Mac. También la puedes elegir en **Ajustes** de la app.

**Voces más naturales.** Apple tiene voces en español mucho mejores (Mejoradas y Premium) que no vienen instaladas. Para bajarlas:

1. Abre **Ajustes del Sistema > Accesibilidad > Contenido leído**.
2. En **Voz del sistema**, abre la lista y elige **Gestionar voces…**
3. Busca **Español** y marca la que quieras, por ejemplo **Paulina (Mejorada)** o **Juan (Mejorada)** para México, o **Marisol (Premium)** si te gusta el acento de España. Espera a que baje.
4. Revisa el nombre exacto con `say -v '?' | grep -i es_` y úsalo en `MODULO_PILOTO_VOZ`.

## Problemas comunes

Primero corre el revisor. Te dice qué falta y cómo arreglarlo, en palabras sencillas:

```bash
make doctor
```

| Lo que pasa | Qué hacer |
|---|---|
| No me escucha | Revisa que Piloto tenga permiso de **Micrófono**. Si sigue sin oírte, prende Whisper a mano con `make whisper`. |
| No ve la pantalla o sale negra | Dale permiso de **Grabación de pantalla** y vuelve a abrir la app. |
| No hace clic ni escribe | Dale permiso de **Accesibilidad**. |
| No reacciona a la tecla Option | Dale permiso de **Monitoreo de entrada** y vuelve a abrir la app. |
| Dice que no puede pensar | Pon tu llave de Anthropic en la app (o en `ANTHROPIC_API_KEY` para la terminal). |
| Me pide permisos otra vez después de recompilar | Normal con la firma simple. Usa `make app` en vez de `./instalar.sh` para que macOS recuerde los permisos. |
| Algo se quedó a medias | Vuelve a correr `./instalar.sh`: es seguro repetirlo. |

Otros comandos útiles: `make help`.

### Correr las pruebas

Las pruebas de Python necesitan el extra `[dev]`. `make test-python` lo instala solo. Para instalarlo a mano:

```bash
uv pip install --python .venv/bin/python -e '.[dev]'
```

## Licencia

MIT. Ver [LICENSE](LICENSE).
