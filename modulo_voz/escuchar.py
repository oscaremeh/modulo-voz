"""Escuchar: la tecla para hablar y la transcripción con whisper.cpp.

- ``Tecla`` arranca el programa ``mac/bin/tecla`` y entrega sus eventos.
- ``transcribir`` convierte un WAV en texto con ``whisper-cli`` (todo local).
- ``buscar_whisper`` encuentra ``whisper-cli`` en la Mac.

Solo biblioteca estándar; compatible con Python 3.9.
"""

import os
import re
import shutil
import subprocess
import unicodedata

__all__ = [
    "ErrorEscuchar",
    "Tecla",
    "leer_evento",
    "limpiar_texto",
    "transcribir",
    "buscar_whisper",
]

# Tipos de evento que imprime mac/bin/tecla.
EVENTOS_CONOCIDOS = (
    "PERMISO_FALTA",
    "LISTO",
    "GRABANDO",
    "AUDIO",
    "CORTO",
    "PARAR",
    "ERROR",
)

# Un WAV con solo encabezado (44 bytes) o casi nada de audio no sirve.
# 16 kHz * 2 bytes * 0.3 s = 9600 bytes.
_BYTES_MINIMOS_AUDIO = 9600

_RUTAS_WHISPER = (
    "/opt/homebrew/bin/whisper-cli",
    "/usr/local/bin/whisper-cli",
)


class ErrorEscuchar(Exception):
    """Algo falló al escuchar o transcribir. El mensaje es para la persona."""


# ---------------------------------------------------------------------------
# Tecla
# ---------------------------------------------------------------------------

def leer_evento(linea):
    """Convierte una línea de ``tecla`` en ``(tipo, dato)`` o ``None``.

    ``"AUDIO /ruta/con espacios.wav"`` -> ``("AUDIO", "/ruta/con espacios.wav")``
    ``"LISTO"`` -> ``("LISTO", None)``
    Las líneas vacías o desconocidas devuelven ``None``.
    """
    linea = (linea or "").strip()
    if not linea:
        return None
    partes = linea.split(" ", 1)
    tipo = partes[0]
    if tipo not in EVENTOS_CONOCIDOS:
        return None
    dato = partes[1].strip() if len(partes) > 1 else None
    return (tipo, dato or None)


class Tecla(object):
    """Controla el programa ``tecla`` (Option derecha para hablar, Esc para parar).

    Uso::

        tecla = Tecla("mac/bin/tecla", "/tmp/modulo-voz")
        tecla.iniciar()
        for tipo, dato in tecla.eventos():
            ...
        tecla.detener()
    """

    def __init__(self, binario, carpeta, abrir=subprocess.Popen):
        self.binario = binario
        self.carpeta = carpeta
        self._abrir = abrir
        self._proceso = None

    def iniciar(self):
        if self._proceso is not None:
            return
        if not os.path.isfile(self.binario):
            raise ErrorEscuchar(
                "No encuentro el programa que escucha la tecla ({}). "
                "Corre ./instalar.sh para prepararlo.".format(self.binario)
            )
        if not os.access(self.binario, os.X_OK):
            raise ErrorEscuchar(
                "El programa de la tecla ({}) no se puede ejecutar. "
                "Corre ./instalar.sh otra vez.".format(self.binario)
            )
        try:
            os.makedirs(self.carpeta, exist_ok=True)
        except OSError:
            raise ErrorEscuchar(
                "No pude crear la carpeta para guardar el audio: {}".format(self.carpeta)
            )
        try:
            self._proceso = self._abrir(
                [self.binario, "--carpeta", self.carpeta],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                universal_newlines=True,
                bufsize=1,
            )
        except OSError as error:
            raise ErrorEscuchar(
                "No pude arrancar el programa de la tecla: {}".format(error)
            )

    def eventos(self):
        """Generador de tuplas ``(tipo, dato)`` hasta que ``tecla`` termina."""
        if self._proceso is None:
            raise ErrorEscuchar("Primero hay que llamar a iniciar().")
        salida = self._proceso.stdout
        while True:
            linea = salida.readline()
            if not linea:
                break
            evento = leer_evento(linea)
            if evento is not None:
                yield evento

    def detener(self):
        proceso = self._proceso
        self._proceso = None
        if proceso is None:
            return
        try:
            if proceso.stdin:
                proceso.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            proceso.terminate()
        except OSError:
            pass
        try:
            proceso.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                proceso.kill()
                proceso.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                pass
        try:
            if proceso.stdout:
                proceso.stdout.close()
        except (OSError, ValueError):
            pass


# ---------------------------------------------------------------------------
# Transcripción
# ---------------------------------------------------------------------------

def buscar_whisper():
    """Ruta a ``whisper-cli`` o ``None`` si no está instalado."""
    ruta = shutil.which("whisper-cli")
    if ruta:
        return ruta
    for candidata in _RUTAS_WHISPER:
        if os.path.isfile(candidata) and os.access(candidata, os.X_OK):
            return candidata
    return None


# Marcas que whisper pone cuando no hay voz: [BLANK_AUDIO], [Música], (música),
# (risas), *suspiro*, etc.
_MARCAS = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*")
# Por si se cuela una marca de tiempo aunque se pidió -nt.
_TIEMPOS = re.compile(r"\[\d{2}:\d{2}[:.\d]*\s*-->\s*\d{2}:\d{2}[:.\d]*\]")
_ESPACIOS = re.compile(r"\s+")


# Frases que whisper inventa cuando el audio está en silencio (vienen de los
# subtítulos con los que se entrenó). Se comparan ya normalizadas: sin
# mayúsculas, acentos ni puntuación.
_ALUCINACIONES = (
    "Subtitulado por la comunidad de Amara.org",
    "Subtítulos por la comunidad de Amara.org",
    "Subtítulos realizados por la comunidad de Amara.org",
    "Amara.org",
    "Gracias por ver",
    "Gracias por ver el video",
    "Gracias por ver el vídeo",
    "¡Gracias!",
    "Gracias.",
    "Suscríbete",
    "Suscríbete al canal",
    "Thanks for watching",
    "Thank you for watching",
    "Thank you.",
    "Subtitles by the Amara.org community",
    "Música",
    "...",
)

# Crédito de Amara.org pegado al final de una frase real, con o sin punto
# antes: «Abre Safari. Subtitulado por la comunidad de Amara.org».
_CREDITO_AMARA = re.compile(
    r"(?:^|(?<=[\s.,;:!?]))(?:subt[ií]tul\w*|subtitles)\b[^.!?]*?"
    r"amara\s*\.\s*org(?:\s+community)?[\s.!?]*$",
    re.IGNORECASE,
)
_ORACIONES = re.compile(r"(?<=[.!?…])\s+")


def _normalizar(texto):
    """Minúsculas, sin acentos y sin puntuación, para comparar frases."""
    texto = unicodedata.normalize("NFD", (texto or "").lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^\w]+", " ", texto)
    return _ESPACIOS.sub(" ", texto).strip()


_ALUCINACIONES_NORMALIZADAS = frozenset(_normalizar(f) for f in _ALUCINACIONES)


def _es_alucinacion(frase):
    """True si la frase está vacía, es solo puntuación o es una alucinación."""
    normal = _normalizar(frase)
    return not normal or normal in _ALUCINACIONES_NORMALIZADAS


def _quitar_alucinaciones(texto):
    """Quita el crédito de Amara.org del final y descarta texto inventado.

    Devuelve ``""`` si todo lo que queda es una alucinación conocida de
    whisper (o solo puntuación). Una frase real como «Abre Notas» se queda.
    """
    texto = _CREDITO_AMARA.sub("", texto).strip()
    oraciones = [o for o in _ORACIONES.split(texto) if o.strip()]
    # Un «Amara.org» suelto al final también es crédito, no voz.
    while oraciones and "amara org" in _normalizar(oraciones[-1]):
        oraciones.pop()
    if all(_es_alucinacion(o) for o in oraciones):
        return ""
    texto = " ".join(oraciones).strip()
    return texto.rstrip(" ,;:-").strip()


def limpiar_texto(texto):
    """Quita marcas tipo ``[BLANK_AUDIO]`` / ``(música)`` y espacios de sobra.

    También descarta lo que whisper inventa en silencio («Subtitulado por la
    comunidad de Amara.org», «Gracias por ver», …) y devuelve ``""`` en ese caso.
    """
    texto = _TIEMPOS.sub(" ", texto or "")
    texto = _MARCAS.sub(" ", texto)
    texto = _ESPACIOS.sub(" ", texto).strip()
    texto = re.sub(r"\s+([,.;:!?])", r"\1", texto)
    return _quitar_alucinaciones(texto)


PISTA_VOCABULARIO = "Abre Safari. Recuérdame grabar mañana. Notas, Recordatorios, Spotify."


def _ultimas_lineas(texto, cuantas=3):
    lineas = [l.strip() for l in (texto or "").splitlines() if l.strip()]
    return " | ".join(lineas[-cuantas:])


def transcribir(ruta_wav, modelo, idioma="es", correr=subprocess.run, whisper=None):
    """Transcribe ``ruta_wav`` con whisper.cpp y devuelve el texto limpio.

    Devuelve ``""`` si no se oyó nada. Lanza ``ErrorEscuchar`` con un mensaje
    claro si falta algo o whisper falla.
    """
    if not ruta_wav or not os.path.isfile(ruta_wav):
        raise ErrorEscuchar("No encontré la grabación: {}".format(ruta_wav))
    if os.path.getsize(ruta_wav) < _BYTES_MINIMOS_AUDIO:
        raise ErrorEscuchar(
            "La grabación quedó demasiado corta. Mantén la tecla Option derecha "
            "mientras hablas."
        )
    if not modelo or not os.path.isfile(modelo):
        raise ErrorEscuchar(
            "No encuentro el modelo de voz ({}). Corre ./instalar.sh para "
            "descargarlo.".format(modelo)
        )
    if whisper is None:
        whisper = buscar_whisper()
    if not whisper:
        raise ErrorEscuchar(
            "No encuentro whisper-cli. Instálalo con: brew install whisper-cpp"
        )

    # La pista de vocabulario ayuda a Whisper con nombres de apps («Safari», no «safaria»).
    comando = [whisper, "-m", modelo, "-f", ruta_wav, "-l", idioma, "-nt", "-np",
               "--prompt", PISTA_VOCABULARIO]
    try:
        resultado = correr(
            comando,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            timeout=120,
        )
    except FileNotFoundError:
        raise ErrorEscuchar(
            "No encuentro whisper-cli. Instálalo con: brew install whisper-cpp"
        )
    except subprocess.TimeoutExpired:
        raise ErrorEscuchar(
            "La transcripción tardó demasiado (más de 2 minutos). Intenta con "
            "una frase más corta."
        )
    except OSError as error:
        raise ErrorEscuchar("No pude correr whisper-cli: {}".format(error))

    if resultado.returncode != 0:
        detalle = _ultimas_lineas(resultado.stderr) or "sin detalles"
        raise ErrorEscuchar(
            "whisper-cli no pudo transcribir el audio ({}).".format(detalle)
        )
    return limpiar_texto(resultado.stdout)
