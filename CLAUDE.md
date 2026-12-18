# Módulo Voz · instrucciones para Claude Code

Si la persona te pide instalarlo o arrancarlo:
1. Corre `./instalar.sh` y explícale en palabras simples cada paso (baja Whisper y un modelo gratis de ~470 MB).
2. Dile que la primera vez macOS pide permiso de **Micrófono** y **Accesibilidad** para la app desde la que corre (Terminal, iTerm o su editor), y dónde se prende: Ajustes del Sistema > Privacidad y seguridad.
3. Para probar sin micrófono: `python3 voz.py --texto "qué hora es"`.
4. Para usarlo: `python3 voz.py`, mantener **Option derecha**, hablar y soltar. **Esc** o decir «para» lo calla y cancela la orden en curso; **Ctrl+C** lo apaga.

Reglas al cambiar el código:
- Solo Python de la biblioteca estándar (compatible con 3.9) y Swift de Apple. Solo Mac.
- Las acciones viven en una lista cerrada en `modulo_voz/pensar.py` y `modulo_voz/acciones.py`. Nunca agregues acciones que borren, envíen, compren o paguen sin un paso de confirmación.
- El texto de la persona nunca se pega dentro de un AppleScript: se pasa como argumento (`on run argv`), siempre después de `--` para que `osascript` no lo lea como opción.
- No quites de la lista de apps bloqueadas (Terminal, Editor de Scripts, Automator, Atajos, editores de código) ni el aislamiento de `claude -p` en `pensar.py`.
- Corre las pruebas: `python3 -m unittest discover -s pruebas`.
