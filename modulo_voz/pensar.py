"""Decide qué hacer con lo que dijo el usuario.

Llama a Claude en modo de una sola respuesta y le pide SOLO un objeto JSON con
la acción a ejecutar. Todo lo que devuelve se valida contra una lista cerrada de
acciones; cualquier cosa rara se convierte en «No te entendí, ¿me lo repites?».
"""

import atexit
import json
import os
import re
import stat
import subprocess
import tempfile
import unicodedata
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

MODELO_POR_DEFECTO = "haiku"
TIEMPO_MAXIMO = 60

# Claude corre aislado: sin CLAUDE.md, hooks, plugins ni ajustes de usuario/proyecto
# (--safe-mode) y sin cargar ningún archivo de ajustes (--setting-sources "").
# Además se ejecuta dentro de una carpeta vacía propia para que no descubra
# CLAUDE.md ni .claude/ del directorio desde donde se lanzó el módulo.
BANDERAS_AISLAMIENTO = ["--safe-mode", "--setting-sources", ""]

# Límites de lo que se dice en voz alta.
MAX_ORACIONES = 3
MAX_CARACTERES = 300

NO_ENTENDI = "No te entendí, ¿me lo repites?"
NO_PERMITIDA = "Eso no lo hago: no borro, no envío ni pago nada."
SIN_CLAUDE = "No pude pensar en este momento. Revisa que Claude esté instalado y con sesión iniciada."
TARDO_MUCHO = "Me tardé demasiado en pensar. Inténtalo otra vez."

# Acción -> {parámetro: obligatorio}
ACCIONES = {
    "abrir_app": {"app": True},
    "buscar_web": {"consulta": True},
    "crear_nota": {"titulo": True, "texto": False},
    "crear_recordatorio": {"texto": True, "fecha": False},
    "decir_hora": {},
    "responder": {},
    "no_permitida": {},
    "parar": {},
}

PALABRAS_PARAR = {"para", "parale", "detente", "alto", "callate", "cancela", "cancelalo"}
_RELLENO = {"ya", "oye", "porfa", "por", "favor", "ahora"}

_DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]

_FORMATO_FECHA = "%Y-%m-%dT%H:%M"


def _fecha_larga(d):
    # type: (datetime) -> str
    return "%s %d de %s de %d" % (_DIAS[d.weekday()], d.day, _MESES[d.month - 1], d.year)


def armar_prompt(ahora):
    # type: (datetime) -> str
    """Prompt de sistema en español con la fecha y hora actuales."""
    manana = ahora + timedelta(days=1)
    return (
        "Eres el asistente de voz de una Mac. El usuario te habla en español de México "
        "y tú decides UNA acción.\n\n"
        "Fecha y hora actuales: %s, %s (formato ISO: %s). Mañana es %s (%s).\n"
        "Usa estos datos para convertir fechas relativas como «mañana a las 9», "
        "«el viernes» o «en una hora». Si dicen una hora sin «de la tarde/noche», "
        "elige la próxima vez que llegue esa hora.\n\n"
        "Responde ÚNICAMENTE con un objeto JSON, sin texto antes ni después y sin bloques de código:\n"
        '{"accion": "...", "parametros": {...}, "respuesta": "..."}\n\n'
        "Acciones permitidas (lista cerrada, no inventes otras):\n"
        '- abrir_app: {"app": "Nombre exacto de la app en macOS, en inglés como aparece en '
        'Aplicaciones, p. ej. Safari, Notes, Calendar, Spotify"}\n'
        '- buscar_web: {"consulta": "lo que hay que buscar"}  (se abre en Safari)\n'
        '- crear_nota: {"titulo": "título corto", "texto": "contenido"}\n'
        '- crear_recordatorio: {"texto": "qué recordar", "fecha": "YYYY-MM-DDTHH:MM"}  '
        "(omite \"fecha\" si no dijeron cuándo)\n"
        "- decir_hora: {}  (cuando preguntan qué hora es)\n"
        "- responder: {}  (preguntas o charla; la respuesta va en \"respuesta\")\n"
        "- no_permitida: {}\n"
        "- parar: {}  (si piden que te calles o te detengas)\n\n"
        "Si piden abrir una app y además buscar algo en la web, usa buscar_web.\n"
        "Nunca digas la hora actual dentro de \"respuesta\"; si piden la hora junto con otra acción, "
        "elige la otra acción y el programa añade la hora del reloj (no menciones la hora ni que se dirá).\n"
        "Seguridad: NUNCA se permite borrar, eliminar, enviar, mandar, publicar, comprar ni pagar nada "
        "(correos, mensajes, archivos, compras, transferencias). Para eso usa siempre no_permitida "
        "con respuesta \"%s\"\n\n"
        "\"respuesta\" son 1 a 2 oraciones cortas y naturales en español de México que se dirán en voz "
        "alta, sin emojis, listas ni markdown; nunca más de 2 oraciones, ni siquiera para chistes o "
        "explicaciones. Ejemplos: buscar_web → \"Listo, ya te abrí la búsqueda\"; "
        "crear_recordatorio → \"Listo, te lo recuerdo mañana a las 9\"; "
        "abrir_app → \"Listo, ya abrí Safari\"."
    ) % (_fecha_larga(ahora), ahora.strftime("%H:%M"), ahora.strftime(_FORMATO_FECHA),
         _fecha_larga(manana), manana.strftime("%Y-%m-%d"), NO_PERMITIDA)


def _normalizar(texto):
    # type: (str) -> str
    sin_acentos = "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                          if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9ñ ]+", " ", sin_acentos).strip()


def es_parar(texto):
    # type: (str) -> bool
    """True si el texto es solo una orden de parar («para», «ya cállate», «alto, por favor»)."""
    palabras = [p for p in _normalizar(texto).split() if p not in _RELLENO]
    return len(palabras) == 1 and palabras[0] in PALABRAS_PARAR


def extraer_json(salida):
    # type: (str) -> Optional[Dict[str, Any]]
    """Saca el primer objeto JSON de la salida (con o sin ``` y texto alrededor)."""
    if not salida:
        return None
    texto = salida.strip()
    try:
        valor = json.loads(texto)
        if isinstance(valor, dict):
            return valor
    except ValueError:
        pass
    decodificador = json.JSONDecoder()
    for m in re.finditer(r"\{", texto):
        try:
            valor, _ = decodificador.raw_decode(texto, m.start())
        except ValueError:
            continue
        if isinstance(valor, dict) and "accion" in valor:
            return valor
    return None


def _decision(accion, parametros=None, respuesta=""):
    # type: (str, Optional[Dict[str, Any]], str) -> Dict[str, Any]
    return {"accion": accion, "parametros": parametros or {}, "respuesta": respuesta}


def no_entendi():
    # type: () -> Dict[str, Any]
    return _decision("responder", {}, NO_ENTENDI)


def _cortar_en_palabra(texto, limite):
    # type: (str, int) -> str
    """Corta en el último espacio antes del límite (nunca a media palabra)."""
    if len(texto) <= limite:
        return texto
    corte = texto.rfind(" ", 0, limite + 1)
    if corte <= 0:
        return ""
    return texto[:corte].rstrip()


def recortar_respuesta(respuesta):
    # type: (str) -> str
    """Deja como mucho MAX_ORACIONES oraciones y unos MAX_CARACTERES caracteres.

    Corta al final de una oración si se puede; si no, en un espacio y añade «…».
    """
    texto = re.sub(r"\s+", " ", respuesta).strip()
    if not texto:
        return ""
    oraciones = re.split(r"(?<=[.!?…])\s+", texto)
    elegidas = []  # type: List[str]
    for oracion in oraciones[:MAX_ORACIONES]:
        candidato = " ".join(elegidas + [oracion])
        if len(candidato) > MAX_CARACTERES:
            break
        elegidas.append(oracion)
    if elegidas:
        return " ".join(elegidas)
    # La primera oración ya es demasiado larga: se corta en una palabra.
    corto = _cortar_en_palabra(oraciones[0], MAX_CARACTERES - 1).rstrip(" ,;:-—")
    if not corto:
        return ""
    return corto + "…"


def validar(datos):
    # type: (Any) -> Dict[str, Any]
    """Convierte lo que vino de Claude en una decisión segura o en «No te entendí»."""
    if not isinstance(datos, dict):
        return no_entendi()
    accion = datos.get("accion")
    if not isinstance(accion, str) or accion not in ACCIONES:
        return no_entendi()
    crudos = datos.get("parametros", {})
    if crudos is None:
        crudos = {}
    if not isinstance(crudos, dict):
        return no_entendi()
    respuesta = datos.get("respuesta", "")
    if not isinstance(respuesta, str):
        return no_entendi()
    respuesta = recortar_respuesta(respuesta)

    parametros = {}  # type: Dict[str, str]
    for nombre, obligatorio in ACCIONES[accion].items():
        valor = crudos.get(nombre)
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            if obligatorio:
                return no_entendi()
            continue
        if not isinstance(valor, str):
            return no_entendi()
        parametros[nombre] = valor.strip()

    if "fecha" in parametros:
        try:
            datetime.strptime(parametros["fecha"], _FORMATO_FECHA)
        except ValueError:
            return no_entendi()

    if accion == "no_permitida":
        respuesta = NO_PERMITIDA
    elif accion == "responder" and not respuesta:
        respuesta = NO_ENTENDI
    elif accion == "parar":
        respuesta = ""
    return _decision(accion, parametros, respuesta)


_carpeta_aislada = None  # type: Optional[str]


def _es_carpeta_aislada_valida(ruta):
    # type: (str) -> bool
    try:
        info = os.lstat(ruta)
        return (stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
                and info.st_uid == os.getuid() and not os.listdir(ruta))
    except OSError:
        return False


def carpeta_aislada():
    # type: () -> str
    """Carpeta vacía y privada (0700) donde corre Claude. Se crea una vez y se reutiliza.

    Si alguien la borra, le cambia permisos o mete algo dentro, se crea otra nueva.
    """
    global _carpeta_aislada
    if _carpeta_aislada is None or not _es_carpeta_aislada_valida(_carpeta_aislada):
        ruta = tempfile.mkdtemp(prefix="modulo-voz-claude-")
        os.chmod(ruta, 0o700)
        _carpeta_aislada = ruta
        atexit.register(_borrar_si_vacia, ruta)
    return _carpeta_aislada


def _borrar_si_vacia(ruta):
    # type: (str) -> None
    try:
        os.rmdir(ruta)  # solo borra si está vacía
    except OSError:
        pass


def comando_claude(texto, ahora):
    # type: (str, datetime) -> List[str]
    modelo = os.environ.get("MODULO_VOZ_MODELO", "").strip() or MODELO_POR_DEFECTO
    return [
        "claude", "-p",
    ] + BANDERAS_AISLAMIENTO + [
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--tools", "",
        "--model", modelo,
        "--no-session-persistence",
        "--system-prompt", armar_prompt(ahora),
        "--", texto,
    ]


def decidir(texto, ahora=None, correr=subprocess.run):
    # type: (str, Optional[datetime], Callable[..., Any]) -> Dict[str, Any]
    """Devuelve {"accion", "parametros", "respuesta"} ya validado. Nunca lanza."""
    if ahora is None:
        ahora = datetime.now()
    texto = (texto or "").strip()
    if not texto:
        return no_entendi()
    if es_parar(texto):
        return _decision("parar")
    try:
        resultado = correr(comando_claude(texto, ahora), capture_output=True, text=True,
                           timeout=TIEMPO_MAXIMO, stdin=subprocess.DEVNULL,
                           cwd=carpeta_aislada())
    except subprocess.TimeoutExpired:
        return _decision("responder", {}, TARDO_MUCHO)
    except (OSError, ValueError):
        return _decision("responder", {}, SIN_CLAUDE)
    if getattr(resultado, "returncode", 1) != 0:
        return _decision("responder", {}, SIN_CLAUDE)
    return validar(extraer_json(getattr(resultado, "stdout", "") or ""))
