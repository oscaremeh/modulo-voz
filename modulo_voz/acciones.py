"""Ejecuta en la Mac la acción que decidió pensar.py.

Solo existen las acciones de la lista cerrada. El texto del usuario nunca se pega
dentro del código AppleScript: siempre viaja como argumento (`on run argv`).
Nada de aquí lanza excepciones hacia afuera: los errores se vuelven una frase.
"""

import html
import re
import subprocess
import unicodedata
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import quote_plus

TIEMPO_MAXIMO = 30
MAX_APP = 40
MAX_CONSULTA = 300
MAX_TITULO = 120
MAX_TEXTO = 4000
MAX_RECORDATORIO = 200

NO_ENTENDI = "No te entendí, ¿me lo repites?"
NO_PERMITIDA = "Eso no lo hago: no borro, no envío ni pago nada."
ALGO_FALLO = "Algo falló y no pude hacerlo. Inténtalo otra vez."

# Letras (incluye acentos latinos), dígitos, espacios, puntos y guiones. Empieza con letra o dígito.
_APP_VALIDA = re.compile(r"^[0-9A-Za-zÀ-ÖØ-öø-ÿ][0-9A-Za-zÀ-ÖØ-öø-ÿ .\-]{0,%d}" % (MAX_APP - 1))

APP_BLOQUEADA = "Esa app no la abro por seguridad."

# Apps que pueden correr código, tocar discos o mostrar contraseñas.
# Se comparan sin mayúsculas, sin acentos y también sin espacios.
_APPS_BLOQUEADAS = frozenset([
    "terminal", "iterm", "iterm2", "script editor", "editor de scripts", "automator",
    "shortcuts", "atajos", "keychain access", "acceso a llaveros", "llavero", "llaveros",
    "console", "consola", "warp", "ghostty", "alacritty", "kitty", "hyper", "xcode",
    "visual studio code", "code", "vscode", "vscodium", "cursor",
    "disk utility", "utilidad de discos", "activity monitor", "monitor de actividad",
])
_APPS_BLOQUEADAS_SIN_ESPACIOS = frozenset(a.replace(" ", "") for a in _APPS_BLOQUEADAS)

# Identificadores de paquete (bundle id) de esas mismas apps, en minúsculas.
_BUNDLES_BLOQUEADOS = frozenset([
    "com.apple.terminal", "com.googlecode.iterm2", "com.apple.scripteditor2",
    "com.apple.scripteditor", "com.apple.automator", "com.apple.shortcuts",
    "com.apple.keychainaccess", "com.apple.console", "com.apple.diskutility",
    "com.apple.activitymonitor", "com.apple.dt.xcode", "com.microsoft.vscode",
    "com.microsoft.vscodeinsiders", "com.vscodium", "com.todesktop.230313mzl4w4u92",
    "dev.warp.warp-stable", "dev.warp.warp", "com.mitchellh.ghostty", "org.alacritty",
    "io.alacritty", "net.kovidgoyal.kitty", "co.zeit.hyper",
])

# «com.apple.Terminal», «dev.warp.Warp-Stable»: dos o más partes separadas por puntos, sin espacios.
_ES_BUNDLE = re.compile(r"^[a-z0-9][a-z0-9\-]*(\.[a-z0-9][a-z0-9\-]*)+$")

# Nombre en español (normalizado) -> nombre que entiende `open -a`.
_APPS_EN_ESPANOL = {
    "notas": "Notes",
    "recordatorios": "Reminders",
    "calendario": "Calendar",
    "mapas": "Maps",
    "musica": "Music",
    "fotos": "Photos",
    "mensajes": "Messages",
    "correo": "Mail",
    "contactos": "Contacts",
    "ajustes del sistema": "System Settings",
    "configuracion": "System Settings",
    "calculadora": "Calculator",
    "vista previa": "Preview",
}

SCRIPT_NOTA = """on run argv
	set elTitulo to item 1 of argv
	set elCuerpo to item 2 of argv
	tell application "Notes"
		make new note with properties {name:elTitulo, body:elCuerpo}
	end tell
	return "ok"
end run"""

# argv: texto [año mes día hora minuto]. La fecha se arma con números, sin depender del idioma.
SCRIPT_RECORDATORIO = """on run argv
	set elTexto to item 1 of argv
	if (count of argv) is 6 then
		set laFecha to current date
		set day of laFecha to 1
		set year of laFecha to (item 2 of argv) as integer
		set month of laFecha to (item 3 of argv) as integer
		set day of laFecha to (item 4 of argv) as integer
		set time of laFecha to ((item 5 of argv) as integer) * hours + ((item 6 of argv) as integer) * minutes
		tell application "Reminders"
			set elRecordatorio to make new reminder with properties {name:elTexto, due date:laFecha, remind me date:laFecha}
			return id of elRecordatorio
		end tell
	else
		tell application "Reminders"
			set elRecordatorio to make new reminder with properties {name:elTexto}
			return id of elRecordatorio
		end tell
	end if
end run"""


def app_valida(nombre):
    # type: (Any) -> bool
    return isinstance(nombre, str) and bool(_APP_VALIDA.fullmatch(nombre)) and not nombre.endswith(" ")


def _normalizar(nombre):
    # type: (str) -> str
    """Minúsculas, sin acentos y con espacios simples, para comparar nombres de apps."""
    sin_acentos = unicodedata.normalize("NFKD", nombre)
    sin_acentos = "".join(c for c in sin_acentos if not unicodedata.combining(c))
    return " ".join(sin_acentos.lower().split())


def nombre_app_macos(nombre):
    # type: (str) -> str
    """Traduce el nombre en español al que entiende `open -a` (Notas -> Notes)."""
    return _APPS_EN_ESPANOL.get(_normalizar(nombre), nombre)


def _claves_app(nombre):
    # type: (str) -> List[str]
    """Formas comparables de un nombre: ruta -> último componente, sin «.app», y bundle id."""
    base = _normalizar(nombre).rstrip("/ ")
    base = base.rsplit("/", 1)[-1].strip()
    if base.endswith(".app"):
        base = base[:-4].strip()
    claves = [base]
    if _ES_BUNDLE.match(base):
        claves.append(base)  # el bundle completo se revisa aparte
        ultimo = base.rsplit(".", 1)[-1]
        claves.append(ultimo)
        claves.append(ultimo.split("-", 1)[0])  # «warp-stable» -> «warp»
    return claves


def app_bloqueada(nombre):
    # type: (Any) -> bool
    if not isinstance(nombre, str):
        return False
    claves = _claves_app(nombre)
    if claves[0] in _BUNDLES_BLOQUEADOS:
        return True
    for clave in claves:
        if clave in _APPS_BLOQUEADAS or clave.replace(" ", "") in _APPS_BLOQUEADAS_SIN_ESPACIOS:
            return True
    return False


def comando_osascript(script, argumentos):
    # type: (str, List[str]) -> List[str]
    # "--" corta las opciones: sin él, un argumento como "-e..." se compila como AppleScript.
    return ["osascript", "-e", script, "--"] + list(argumentos)


def partes_fecha(fecha):
    # type: (str) -> List[str]
    """'2026-12-19T09:00' -> ['2026', '12', '19', '9', '0'] (año, mes, día, hora, minuto)."""
    d = datetime.strptime(fecha, "%Y-%m-%dT%H:%M")
    return [str(d.year), str(d.month), str(d.day), str(d.hour), str(d.minute)]


def decir_hora(ahora):
    # type: (datetime) -> str
    hora = ahora.hour % 12 or 12
    if ahora.hour < 12:
        parte = "de la mañana"
    elif ahora.hour < 19:
        parte = "de la tarde"
    else:
        parte = "de la noche"
    inicio = "Es la" if hora == 1 else "Son las"
    return "%s %d:%02d %s." % (inicio, hora, ahora.minute, parte)


_NUMEROS = (r"(?:\d{1,2}(?::\d{2})?|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce"
            r"|mediod[ií]a|medianoche)")
_MINUTOS = (r"(?:\d{1,2}|cuarto|media|cinco|diez|quince|veinte|veinticinco|treinta|cuarenta"
            r"|cuarenta\s+y\s+cinco|cincuenta)")

# Frases que dicen la hora ACTUAL: «son las 3:10», «es la una», «ahora son las 15:20»,
# «la hora es 3:10». «Te lo recuerdo mañana a las 9» NO entra: ahí no hay «son las/es la».
_HORA_ACTUAL = re.compile(
    r"(?:\s*,\s*|\s*;\s*|\s+y\s+)?"
    r"\b(?:(?:ahora|ya|justo\s+ahora|en\s+este\s+momento)\s*,?\s+)?"
    r"(?:(?:la\s+hora\s+(?:actual\s+)?es(?:\s+de)?|(?:son|es))"
    r"\s+(?:(?:exactamente|justo)\s+)?(?:las?\s+)?)"
    r"(?<=\s)" + _NUMEROS + r"\b"
    r"(?:\s+(?:y|con|menos)\s+" + _MINUTOS + r"\b(?:\s+minutos)?)?"
    r"(?:\s+en\s+punto)?"
    r"(?:\s+(?:de\s+la\s+(?:mañana|tarde|noche|madrugada)|del\s+mediod[ií]a"
    r"|[ap]\.?\s?m\b\.?|hrs?\b\.?|horas\b))?",
    re.IGNORECASE)

def _quitar_hora_inventada(respuesta):
    # type: (str) -> Tuple[str, bool]
    """Quita de la respuesta de Claude las frases que dicen la hora actual.

    Devuelve (texto limpio, si había hora). La hora real la pone después el reloj.
    """
    oraciones = re.split(r"(?<=[.!?…])\s+", respuesta.strip())
    limpias = []  # type: List[str]
    hubo = False
    for oracion in oraciones:
        nueva = oracion
        for m in reversed(list(_HORA_ACTUAL.finditer(oracion))):
            frase = m.group(0)
            # «son 3» o «es 1» a secas (sin «las/la») no cuentan como hora.
            if not re.search(r"\bla\s+hora\b|\blas?\s+\S+", frase, re.IGNORECASE):
                continue
            nueva = nueva[:m.start()] + nueva[m.end():]
            hubo = True
        if nueva is oracion:
            limpias.append(oracion)
            continue
        nueva = re.sub(r"\s+([,.;:!?…])", r"\1", nueva)
        nueva = re.sub(r"^(?:[\s,;:.¡¿]+|y\s+)+", "", nueva, flags=re.IGNORECASE)
        nueva = re.sub(r"[\s,;:]+([.!?…]*)$", r"\1", nueva).strip()
        if not re.search(r"[0-9A-Za-zÀ-ÿ]", nueva):
            continue
        nueva = nueva[0].upper() + nueva[1:]
        if nueva[-1] not in ".!?…":
            nueva += "."
        limpias.append(nueva)
    return " ".join(limpias), hubo


def _con_hora_real(respuesta, ahora, por_defecto):
    # type: (str, datetime, str) -> str
    """Si Claude dijo una hora actual, se cambia por la del reloj del sistema."""
    limpia, hubo = _quitar_hora_inventada(respuesta)
    if not hubo:
        return respuesta or por_defecto
    base = limpia or por_defecto
    if not base:
        return decir_hora(ahora)
    if base[-1] not in ".!?…":
        base += "."
    return base + " " + decir_hora(ahora)


def _correr(correr, comando):
    # type: (Callable[..., Any], List[str]) -> Any
    return correr(comando, capture_output=True, text=True, timeout=TIEMPO_MAXIMO,
                  stdin=subprocess.DEVNULL)


def _error_osascript(salida, app, fallo):
    # type: (str, str, str) -> str
    """Frase honesta: si falta permiso lo dice; si no, dice qué no se hizo."""
    if "-1743" in salida or "Not authorized" in salida or "no autorizad" in salida.lower():
        return ("No tengo permiso para usar %s. Dámelo en Ajustes del Sistema, "
                "Privacidad y seguridad, Automatización." % app)
    return fallo


def _abrir_app(p, correr):
    # type: (Dict[str, str], Callable[..., Any]) -> Optional[str]
    nombre = (p.get("app") or "").strip()
    # Primero la lista de bloqueo: una ruta o un bundle id de Terminal también se rechaza así.
    if app_bloqueada(nombre):
        return APP_BLOQUEADA
    if not app_valida(nombre):
        return "Ese nombre de app no me suena válido."
    nombre_macos = nombre_app_macos(nombre)
    # Se revisa también después de traducir el nombre.
    if app_bloqueada(nombre_macos):
        return APP_BLOQUEADA
    r = _correr(correr, ["open", "-a", nombre_macos])
    if r.returncode != 0:
        return "No encontré la app %s." % nombre
    return None


def _buscar_web(p, correr):
    # type: (Dict[str, str], Callable[..., Any]) -> Optional[str]
    consulta = (p.get("consulta") or "").strip()[:MAX_CONSULTA]
    if not consulta:
        return NO_ENTENDI
    url = "https://www.google.com/search?q=" + quote_plus(consulta)
    r = _correr(correr, ["open", "-a", "Safari", url])
    if r.returncode != 0:
        return "No pude abrir Safari."
    return None


def _crear_nota(p, correr):
    # type: (Dict[str, str], Callable[..., Any]) -> Optional[str]
    titulo = (p.get("titulo") or "").strip()[:MAX_TITULO]
    texto = (p.get("texto") or "").strip()[:MAX_TEXTO]
    if not titulo and not texto:
        return NO_ENTENDI
    if not titulo:
        titulo = texto.split("\n", 1)[0][:60]
    # Notas guarda el cuerpo como HTML: se escapa aquí (dato, no código).
    cuerpo = "<h1>%s</h1>" % html.escape(titulo)
    if texto:
        cuerpo += "<div>%s</div>" % html.escape(texto).replace("\n", "<br>")
    r = _correr(correr, comando_osascript(SCRIPT_NOTA, [titulo, cuerpo]))
    if r.returncode != 0:
        return _error_osascript((r.stderr or "") + (r.stdout or ""), "Notas",
                                "No pude crear la nota en Notas.")
    return None


def _crear_recordatorio(p, correr):
    # type: (Dict[str, str], Callable[..., Any]) -> Optional[str]
    texto = (p.get("texto") or "").strip()[:MAX_RECORDATORIO]
    if not texto:
        return NO_ENTENDI
    argumentos = [texto]
    fecha = (p.get("fecha") or "").strip()
    if fecha:
        try:
            argumentos += partes_fecha(fecha)
        except ValueError:
            return "No entendí la fecha del recordatorio."
    r = _correr(correr, comando_osascript(SCRIPT_RECORDATORIO, argumentos))
    if r.returncode != 0:
        return _error_osascript((r.stderr or "") + (r.stdout or ""), "Recordatorios",
                                "No pude crear el recordatorio.")
    return None


_EJECUTORES = {
    "abrir_app": (_abrir_app, "Listo, ya la abrí."),
    "buscar_web": (_buscar_web, "Listo, ya te abrí la búsqueda."),
    "crear_nota": (_crear_nota, "Listo, ya guardé la nota."),
    "crear_recordatorio": (_crear_recordatorio, "Listo, ya quedó el recordatorio."),
}


def ejecutar(decision, ahora=None, correr=subprocess.run):
    # type: (Dict[str, Any], Optional[datetime], Callable[..., Any]) -> str
    """Ejecuta la decisión y devuelve la frase que hay que decir. Nunca lanza."""
    if ahora is None:
        ahora = datetime.now()
    try:
        if not isinstance(decision, dict):
            return NO_ENTENDI
        accion = decision.get("accion")
        parametros = decision.get("parametros") or {}
        respuesta = decision.get("respuesta") or ""
        if not isinstance(parametros, dict) or not isinstance(respuesta, str):
            return NO_ENTENDI
        respuesta = respuesta.strip()

        if accion == "parar":
            return ""
        if accion == "no_permitida":
            return NO_PERMITIDA
        if accion == "decir_hora":
            return decir_hora(ahora)
        if accion == "responder":
            return _con_hora_real(respuesta, ahora, "") or NO_ENTENDI
        if accion in _EJECUTORES:
            funcion, por_defecto = _EJECUTORES[accion]
            error = funcion(parametros, correr)
            if error:
                return error
            return _con_hora_real(respuesta, ahora, por_defecto)
        return NO_ENTENDI
    except subprocess.TimeoutExpired:
        # Lo más común: macOS está mostrando el aviso de permiso de Automatización.
        return ("La Mac no me respondió a tiempo. Si ves un aviso de permiso, "
                "dale Permitir y vuelve a pedírmelo.")
    except Exception:  # noqa: BLE001 — nunca tronar hacia quien llama
        return ALGO_FALLO
