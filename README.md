<img src="docs/hero.jpg" width="100%" alt="Módulo Voz: habla con tu Mac y Claude te contesta">

# Módulo Voz

**Mantienes una tecla, le hablas a tu Mac y Claude lo hace y te contesta en voz alta.**

![Mac](https://img.shields.io/badge/solo-Mac-black) ![Claude Code](https://img.shields.io/badge/Claude%20Code-naranja-D97757) ![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB) ![Licencia MIT](https://img.shields.io/badge/licencia-MIT-green)

## Qué hace

```
 🎙️ Mantienes Option derecha y hablas
        │
        ▼
 ✍️ Whisper pasa tu voz a texto (en tu Mac, gratis)
        │
        ▼
 🧠 Claude Code decide qué hacer (de una lista cerrada)
        │
        ▼
 💻 Tu Mac lo hace  ──►  🔊 te contesta en voz alta + 🪟 ventanita con lo que oyó
```

Lo que puede hacer hoy:

| Le dices… | Tu Mac… |
|---|---|
| «Abre Safari y búscame vuelos a Cancún» | abre Safari con la búsqueda y te dice «Listo, ya te abrí la búsqueda» |
| «Recuérdame grabar mañana a las 9» | crea el recordatorio en la app Recordatorios |
| «Apúntame una nota: comprar café» | crea la nota en la app Notas |
| «Abre Spotify» | abre la app |
| «¿Qué hora es?» | te dice la hora |
| Cualquier pregunta corta | te contesta en voz alta |

## Instalación (un paso)

```bash
git clone https://github.com/oscaremeh/modulo-voz && cd modulo-voz && ./instalar.sh
```

Luego arráncalo:

```bash
python3 voz.py
```

¿Prefieres que Claude te guíe? Entra a la carpeta y escribe `claude`, luego pídele «instálamelo».

**Necesitas:** una Mac, [Claude Code](https://claude.com/claude-code) con tu cuenta, [Homebrew](https://brew.sh) y las herramientas de Xcode (si faltan, el instalador te dice cómo: `xcode-select --install`). El instalador baja Whisper y un modelo de voz gratis (~470 MB, una sola vez).

**Permisos (la primera vez):** macOS te pide **Micrófono** y **Accesibilidad** para la app desde la que lo corres (Terminal, iTerm o tu editor). Si no salen, ve a *Ajustes del Sistema › Privacidad y seguridad* y prende esa app. Módulo Voz te avisa en la terminal si falta alguno.

## Cómo se usa

| Quieres… | Haz esto |
|---|---|
| Hablarle | Mantén **Option derecha**, habla y suéltala |
| Que se calle | **Esc**, o mantén la tecla y di «para» |
| Apagarlo | **Ctrl+C** en la terminal |
| Probar sin micrófono | `python3 voz.py --texto "qué hora es"` |
| Revisar instalación y permisos | `python3 voz.py --revisar` |

## Seguridad

- **Lista cerrada:** Claude solo puede elegir entre abrir una app, buscar en Safari, crear una nota, crear un recordatorio, decir la hora o contestar. No corre comandos de terminal y no abre apps que corren código (Terminal, Editor de Scripts, Automator, Atajos, editores de código, Llaveros).
- **No inventa con el silencio:** si el audio viene vacío, Whisper a veces «oye» frases como «Subtitulado por la comunidad de Amara.org»; esas se tiran y no llegan a Claude.
- **Nada que borre, envíe ni pague.** Esas acciones no existen; si se lo pides, te dice «Eso no lo hago: no borro, no envío ni pago nada».
- **Siempre lo puedes parar:** Esc, o mantener la tecla y decir «para», lo callan y cancelan lo que esté haciendo: si Claude todavía estaba pensando, la acción ya no se hace. Ctrl+C lo apaga.
- Lo que dices nunca se pega dentro de un AppleScript: va como dato aparte, después de `--`, así que ni un texto que empiece con `-e` se toma como código.
- Claude corre aislado: en una carpeta vacía, sin herramientas, sin tus CLAUDE.md, ganchos (hooks) ni ajustes, y contesta con 1 o 2 frases cortas.

## Qué es local y qué no

- **En tu Mac:** pasar tu voz a texto (Whisper), la voz que te contesta (`say` de macOS) y las acciones.
- **Por internet:** el texto de lo que dijiste va a Claude Code para decidir qué hacer. Usa tu plan de Claude.

## Ajustes

| Variable | Para qué | Valor por defecto |
|---|---|---|
| `MODULO_VOZ_MODELO` | modelo de Claude | `haiku` (el más rápido) |
| `MODULO_VOZ_VOZ` | voz de macOS | la primera voz en español de México |
| `MODULO_VOZ_WHISPER_MODELO` | otro modelo de Whisper | `modelos/ggml-small.bin` |
| `MODULO_VOZ_TAMANO` (al instalar) | `base` baja un modelo más chico y rápido | `small` |

## Qué hay adentro

```
modulo-voz/
├── voz.py               arranque: escucha → piensa → hace → habla
├── instalar.sh          instalación en un paso
├── modulo_voz/
│   ├── escuchar.py      tecla para hablar + Whisper
│   ├── pensar.py        Claude Code elige la acción (lista cerrada)
│   ├── acciones.py      AppleScript: Safari, Notas, Recordatorios, apps, hora
│   └── hablar.py        voz con say + ventanita
├── mac/
│   ├── tecla.swift      oye la tecla y graba el micrófono
│   └── ventanita.swift  panel flotante con lo que oyó
└── pruebas/             pruebas automáticas
```

## Pruebas

```bash
python3 -m unittest discover -s pruebas
```

<img src="docs/icon.png" width="110" alt="Módulo Voz">

Licencia MIT · Hecho por [@oscar.emeh](https://www.instagram.com/oscar.emeh/) · Serie **Módulo**
